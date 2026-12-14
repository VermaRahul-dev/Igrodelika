from __future__ import annotations
import numpy as np
from typing import Any

from kivy.graphics import (
    Color, InstructionGroup, Line, Mesh, PopMatrix, PushMatrix,
    Rectangle, Rotate, RenderContext
)
from kivy.properties import (
    BooleanProperty, ListProperty, NumericProperty, ObjectProperty,
    OptionProperty, ColorProperty
)

from game_kit.hazards import HAZARD_ACID, HAZARD_FIRE, HAZARD_NONE, HAZARD_POISON, HAZARD_SMOKE
from game_kit.worlds.tile.tile_map import TileMap
from game_kit.worlds.tile.layer.layer_rule import extract_visual_spec
from ui_kit.game.tilemap.base_map_view import BaseMapView
from ui_kit.game.tilemap.visual_compiler import CanvasLayerPlayer, compile_visual_stack
from asset_kit.manager.asset_manager import AssetManager


DEFAULT_HAZARD_COLORS: dict[int, tuple[float, float, float]] = {
    HAZARD_POISON: (0.20, 0.85, 0.25),
    HAZARD_FIRE:   (1.00, 0.35, 0.08),
    HAZARD_SMOKE:  (0.55, 0.58, 0.62),
    HAZARD_ACID:   (0.75, 0.92, 0.12),
}

MESH_MIN_CELLS = 16


class TileMapView(BaseMapView):
    """Single-widget 2D tile map renderer supporting ortho/iso projections, culling, and VFX."""

    tile_map = ObjectProperty(None, allownone=True)
    projection = OptionProperty('ortho', options=('ortho', 'iso'))

    cell_size = NumericProperty(40.0)
    spacing = NumericProperty(0.0)
    elevation_step_px = NumericProperty(14.0)
    roof_z_threshold = NumericProperty(10)
    cull_margin = NumericProperty(4)

    auto_fit = BooleanProperty(False)
    viewer_team = ObjectProperty(1, allownone=True)

    show_route = ListProperty([])
    show_grid = BooleanProperty(False)
    grid_color = ListProperty((0.0, 0.0, 0.0, 0.25))

    selection_ring_color = ListProperty((0.25, 0.85, 0.35, 0.85))
    fog_unexplored_color = ListProperty((0.04, 0.05, 0.07, 1.0))
    fog_explored_color = ListProperty((0.04, 0.05, 0.07, 0.52))

    def __init__(self, **kwargs: Any) -> None:
        self._tile_players_cache: dict[tuple[str, int], tuple[int, list[CanvasLayerPlayer]]] = {}
        self._fallback_styles: dict[str, dict[int, list[CanvasLayerPlayer]]] = {}
        self._entity_players: dict[str, tuple[Any, list[CanvasLayerPlayer]]] = {}
        self._hazard_colors: dict[int, tuple[float, float, float]] = dict(DEFAULT_HAZARD_COLORS)
        self._sound_pools: dict[str, Any] = {}
        self._looped_entity_sounds: dict[str, Any] = {}
        self._terrain_dirty = True
        self._grid_dirty = True
        self._entities_dirty = True
        self._roof_dirty = True
        self._fog_dirty = True
        self._overlay_dirty = True
        self._built_terrain_bounds: Any = None
        self._layer_shader_ctxs: dict[str, tuple[RenderContext, InstructionGroup]] = {}
        self._layer_shader_time: float = 0.0
        self._last_visual_version: int = -1
        self._subscribed_world: Any = None
        super().__init__(**kwargs)

        self._terrain_group = InstructionGroup()
        self._grid_group = InstructionGroup()
        self._entities_group = InstructionGroup()
        self._roof_group = InstructionGroup()
        self._fog_group = InstructionGroup()
        self._overlay_group = InstructionGroup()

        self.canvas.add(self._terrain_group)
        self.canvas.add(self._grid_group)
        self.canvas.add(self._entities_group)
        self.canvas.add(self._roof_group)
        self.canvas.add(self._fog_group)
        self.canvas.add(self._overlay_group)

        self.bind(
            tile_map=self._on_map_geometry_changed,
            cell_size=self._on_map_geometry_changed,
            spacing=self._on_map_geometry_changed,
            projection=self._on_map_geometry_changed,
            size=self._on_viewport_resized,
            auto_fit=self._on_viewport_resized,
            viewer_team=self._on_viewer_team_changed,
            show_route=lambda *_: self._invalidate_overlay(),
            camera_x=lambda *_: self._invalidate_geometry(),
            camera_y=lambda *_: self._invalidate_geometry(),
            zoom=lambda *_: self._invalidate_geometry(),
            show_grid=lambda *_: self._invalidate_grid(),
            grid_color=lambda *_: self._invalidate_grid(),
        )

        if self.world is not None:
            self._on_world_changed()

    # ------------------------------------------------------------------ #
    #  Dirty flags
    # ------------------------------------------------------------------ #

    def request_redraw(self) -> None:
        self._terrain_dirty = True
        self._entities_dirty = True
        self._roof_dirty = True
        self._fog_dirty = True
        self._overlay_dirty = True
        self._dirty_render = True

    def request_terrain_redraw(self) -> None:
        self._terrain_dirty = True
        self._roof_dirty = True
        self._dirty_render = True

    def request_entities_redraw(self) -> None:
        self._entities_dirty = True
        self._dirty_render = True

    def request_fog_redraw(self) -> None:
        self._fog_dirty = True
        self._dirty_render = True

    def _invalidate_overlay(self) -> None:
        self._overlay_dirty = True
        self._dirty_render = True

    def _invalidate_grid(self) -> None:
        self._grid_dirty = True
        self.request_redraw()

    def _invalidate_geometry(self) -> None:
        tmap = self.active_map
        built = self._built_terrain_bounds
        if tmap is None or built is None:
            self.request_redraw()
            return

        corners = [
            self.screen_to_world(self.x, self.y),
            self.screen_to_world(self.right, self.y),
            self.screen_to_world(self.x, self.top),
            self.screen_to_world(self.right, self.top),
        ]
        rows_vals = [r for r, _ in corners]
        cols_vals = [c for _, c in corners]
        cur_bounds = tmap.clamp_rect(
            int(min(rows_vals)), int(min(cols_vals)),
            int(max(rows_vals)), int(max(cols_vals)),
        )
        if cur_bounds is None:
            return

        b_min_r, b_min_c, b_max_r, b_max_c = built
        c_min_r, c_min_c, c_max_r, c_max_c = cur_bounds
        out_of_buf = (
            (b_min_r - c_min_r) > 0
            or (b_min_c - c_min_c) > 0
            or (c_max_r - b_max_r) > 0
            or (c_max_c - b_max_c) > 0
        )
        if out_of_buf:
            self._terrain_dirty = True
            self._entities_dirty = True
            self._roof_dirty = True
            self._fog_dirty = True
            self._dirty_render = True
            self._grid_dirty = True

    # ------------------------------------------------------------------ #
    #  Map / viewport changes
    # ------------------------------------------------------------------ #

    @property
    def active_map(self) -> TileMap | None:
        if self.world is not None and getattr(self.world, 'maps', None):
            return self.world.map
        return self.tile_map

    def _on_world_changed(self, *_args: Any) -> None:
        from game_kit.protocols import WorldEvent

        if self._subscribed_world is not None and hasattr(self._subscribed_world, 'off'):
            self._subscribed_world.off(WorldEvent, self._on_world_event)

        if self.world is not None and hasattr(self.world, 'on'):
            self.world.on(WorldEvent, self._on_world_event)
            self._subscribed_world = self.world
        else:
            self._subscribed_world = None

        self._tile_players_cache.clear()
        self._entity_players.clear()
        self._built_terrain_bounds = None
        self._last_visual_version = -1
        self._fit_camera_if_needed()
        self.request_redraw()

    def _on_world_event(self, ev: Any) -> None:
        from game_kit.protocols import (
            EntityDespawnedEvent,
            EntitySpawnedEvent,
            FogUpdatedEvent,
            SelectionChangedEvent,
            TileChangedEvent,
        )
        from game_kit.worlds.tile.tile_world import MapChangedEvent

        if isinstance(ev, EntitySpawnedEvent):
            self.request_entities_redraw()
            if self.world is not None:
                ent = self.world.entities.get(ev.entity_id)
                if ent is not None:
                    self._play_entity_sound(ent)
        elif isinstance(ev, EntityDespawnedEvent):
            self._entity_players.pop(ev.entity_id, None)
            self.request_entities_redraw()
        elif isinstance(ev, FogUpdatedEvent):
            if ev.team == self.viewer_team:
                self.request_fog_redraw()
                self.request_terrain_redraw()
                self.request_entities_redraw()
        elif isinstance(ev, SelectionChangedEvent):
            self.request_entities_redraw()
        elif isinstance(ev, TileChangedEvent):
            self.request_terrain_redraw()
        elif isinstance(ev, MapChangedEvent):
            self._last_visual_version = -1
            self._on_map_geometry_changed()

    def _on_map_geometry_changed(self, *_args: Any) -> None:
        self._tile_players_cache.clear()
        self._built_terrain_bounds = None
        self._grid_dirty = True
        self._fit_camera_if_needed()
        self.request_redraw()

    def _on_viewport_resized(self, *_args: Any) -> None:
        self._tile_players_cache.clear()
        self._built_terrain_bounds = None
        self._fit_camera_if_needed()
        self.request_redraw()

    def _on_viewer_team_changed(self, *_args: Any) -> None:
        if self.world is not None and hasattr(self.world, '_update_team_fog'):
            self.world._update_team_fog()
        self._built_terrain_bounds = None
        self.request_redraw()

    # ------------------------------------------------------------------ #
    #  Style API
    # ------------------------------------------------------------------ #

    def _resolve_tile_stack(
        self,
        tmap: TileMap,
        layer_name: str,
        tid: int,
    ) -> list[CanvasLayerPlayer] | None:
        tileset = tmap.get_layer_tileset(layer_name) if hasattr(tmap, 'get_layer_tileset') else {}
        if tid not in tileset:
            fb_map = self._fallback_styles.get(layer_name)
            return fb_map.get(tid) if fb_map else None

        ver = tmap.get_tileset_version(layer_name) if hasattr(tmap, 'get_tileset_version') else 0
        cache_key = (layer_name, tid)
        cached = self._tile_players_cache.get(cache_key)
        if cached is not None and cached[0] == ver:
            return cached[1]

        visual_spec = extract_visual_spec(tileset[tid])
        if visual_spec is None or (tid == 0 and visual_spec == ''):
            return None

        pref_px = max(8, int(round(self.cell_size)))
        stack = compile_visual_stack(visual_spec, preferred_size=pref_px, auto_play=True)
        self._tile_players_cache[cache_key] = (ver, stack)
        return stack

    def set_layer_styles(
        self,
        layer_name: str,
        styles: dict[int, Any],
        *,
        clear_existing: bool = True,
    ) -> None:
        tmap = self.active_map
        if tmap is not None and hasattr(tmap, 'set_layer_tileset') and layer_name in tmap.visual_layers:
            tmap.set_layer_tileset(layer_name, styles, clear_existing=clear_existing)
            self.request_terrain_redraw()
            return

        target = {} if clear_existing else self._fallback_styles.setdefault(layer_name, {})
        pref_px = max(8, int(round(self.cell_size)))
        for tile_id, spec in styles.items():
            tid = int(tile_id)
            if spec is None or (tid == 0 and spec == ''):
                target.pop(tid, None)
                continue
            vis = extract_visual_spec(spec)
            if vis is not None:
                target[tid] = compile_visual_stack(vis, preferred_size=pref_px, auto_play=True)
        self._fallback_styles[layer_name] = target
        self.request_terrain_redraw()

    def set_hazard_colors(self, colors: dict[int, tuple[float, float, float]]) -> None:
        self._hazard_colors.update(colors)
        self.request_terrain_redraw()

    # ------------------------------------------------------------------ #
    #  Coordinate transforms
    # ------------------------------------------------------------------ #

    def _step_px(self) -> float:
        return float(self.cell_size) + float(self.spacing)

    def world_to_canvas_px(self, row: float, col: float, elevation: int = 0) -> tuple[float, float]:
        tmap = self.active_map
        rows = tmap.rows if tmap is not None else 1
        step = self._step_px()

        if self.projection == 'iso':
            half_w = step * 0.5
            half_h = step * 0.25
            wx = (col - row) * half_w
            wy = ((rows - 1 - row) - col) * half_h + elevation * float(self.elevation_step_px)
            return (wx, wy)

        wx = col * step
        wy = (rows - 1 - row) * step + elevation * float(self.elevation_step_px)
        return (wx, wy)

    def canvas_px_to_world(self, wx: float, wy: float) -> tuple[float, float]:
        tmap = self.active_map
        rows = tmap.rows if tmap is not None else 1
        step = max(1e-5, self._step_px())

        if self.projection == 'iso':
            half_w = step * 0.5
            half_h = step * 0.25
            u = wx / half_w
            v = wy / half_h
            col = 0.5 * (u - v + (rows - 1))
            row = col - u
            return (row, col)

        col = wx / step
        row = rows - (wy / step)
        return (row, col)

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        wx, wy = self.screen_to_canvas_space(sx, sy)
        return self.canvas_px_to_world(wx, wy)

    def world_to_screen(self, row: float, col: float) -> tuple[float, float]:
        wx, wy = self.world_to_canvas_px(row, col)
        return self.canvas_to_screen_space(wx, wy)

    def _fit_camera_if_needed(self) -> None:
        if not self.auto_fit or self.width == 0 or self.height == 0:
            return
        if self.width * -1 > 0 or self.height * -1 > 0:
            return
        tmap = self.active_map
        if tmap is None:
            return

        step = self._step_px()
        if self.projection == 'iso':
            map_w = (tmap.rows + tmap.cols) * (step * 0.5)
            map_h = (tmap.rows + tmap.cols) * (step * 0.25)
            min_wx = -tmap.rows * (step * 0.5)
            min_wy = -tmap.cols * (step * 0.25)
        else:
            map_w = tmap.cols * step
            map_h = tmap.rows * step
            min_wx = 0.0
            min_wy = 0.0

        if not (map_w > 0 and map_h > 0):
            return

        fit_zoom = min(self.width / map_w, self.height / map_h)
        self.zoom = max(float(self.min_zoom), min(float(self.max_zoom), fit_zoom))
        self.camera_x = min_wx - (self.width / self.zoom - map_w) * 0.5
        self.camera_y = min_wy - (self.height / self.zoom - map_h) * 0.5

    # ------------------------------------------------------------------ #
    #  Animation stepping & Culling
    # ------------------------------------------------------------------ #

    def step_visual_animations(self, dt: float) -> None:
        any_entities = False
        any_terrain = False
        any_fog = False

        tmap = self.active_map
        if tmap is not None:
            cur_ver = getattr(tmap, 'visual_version', 0)
            if cur_ver != self._last_visual_version:
                self._last_visual_version = cur_ver
                any_terrain = True

        if (
            self.world is not None
            and self.viewer_team is not None
            and getattr(self.world, 'last_fog_diffs', None)
        ):
            if self.world.last_fog_diffs.get(self.viewer_team):
                any_fog = True
                any_terrain = True
                any_entities = True

        for _, stack in self._tile_players_cache.values():
            for player in stack:
                if player.is_animated and player.playing:
                    changed, _ = player.step(dt)
                    if changed:
                        any_terrain = True

        for style_map in self._fallback_styles.values():
            for stack in style_map.values():
                for player in stack:
                    if player.is_animated and player.playing:
                        changed, _ = player.step(dt)
                        if changed:
                            any_terrain = True

        if self.world is not None and hasattr(self.world, 'entities'):
            for entity in list(self.world.entities):
                if getattr(entity, 'destroyed', False):
                    self._entity_players.pop(entity.entity_id, None)
                    any_entities = True
                    continue

                if getattr(entity, '_dirty_mask', 0):
                    any_entities = True

                entry = self._entity_players.get(entity.entity_id)
                if entry is None:
                    any_entities = True
                    continue

                _, stack = entry
                if not getattr(entity, 'playing', True):
                    continue

                all_finished = True
                for player in stack:
                    if player.is_animated:
                        changed, _ = player.step(dt)
                        if changed:
                            any_entities = True
                        if player.playing:
                            all_finished = False
                    else:
                        all_finished = False

                if all_finished and stack and getattr(entity, 'auto_remove', False):
                    try:
                        entity.destroyed = True
                    except AttributeError:
                        if self.world is not None and hasattr(self.world, 'remove_entity'):
                            self.world.remove_entity(entity.entity_id)
                    self._entity_players.pop(entity.entity_id, None)
                    any_entities = True

        if self._layer_shader_ctxs:
            self._layer_shader_time += dt
            res = (float(self.width or 1), float(self.height or 1))
            for ctx, _ in self._layer_shader_ctxs.values():
                ctx['u_time'] = self._layer_shader_time
                ctx['u_resolution'] = res
                ctx.ask_update()

        if any_fog:
            self.request_fog_redraw()
        if any_terrain:
            self.request_terrain_redraw()
        if any_entities:
            self.request_entities_redraw()

    def _compute_visible_bounds(self, tmap: TileMap) -> Any:
        corners = [
            self.screen_to_world(self.x, self.y),
            self.screen_to_world(self.right, self.y),
            self.screen_to_world(self.x, self.top),
            self.screen_to_world(self.right, self.top),
        ]
        if self.projection == 'iso':
            corners.extend([
                self.screen_to_world(self.center_x, self.y),
                self.screen_to_world(self.center_x, self.top),
                self.screen_to_world(self.x, self.center_y),
                self.screen_to_world(self.right, self.center_y),
            ])

        rows_vals = [r for r, _ in corners]
        cols_vals = [c for _, c in corners]

        margin = int(self.cull_margin)
        r_min = int(min(rows_vals)) - margin
        r_max = int(max(rows_vals)) + margin
        c_min = int(min(cols_vals)) - margin
        c_max = int(max(cols_vals)) + margin
        return tmap.clamp_rect(r_min, c_min, r_max, c_max)

    # ------------------------------------------------------------------ #
    #  Render pipeline
    # ------------------------------------------------------------------ #

    def render_map(self) -> None:
        tmap = self.active_map
        if tmap is None:
            self._terrain_group.clear()
            self._grid_group.clear()
            self._entities_group.clear()
            self._roof_group.clear()
            self._fog_group.clear()
            self._overlay_group.clear()
            self._last_grid_bounds = None
            return

        bounds = self._compute_visible_bounds(tmap)
        if bounds is None:
            self._terrain_group.clear()
            self._grid_group.clear()
            self._entities_group.clear()
            self._roof_group.clear()
            self._fog_group.clear()
            self._overlay_group.clear()
            self._last_grid_bounds = None
            return
        min_r, min_c, max_r, max_c = bounds

        need_slices = self._terrain_dirty or self._roof_dirty
        if need_slices:
            _, vis_slices = tmap.get_visible_visual_slices(min_r, min_c, max_r, max_c)
            height_layer = tmap.data_layers.get('height')
            height_slice = (
                height_layer[min_r : max_r + 1, min_c : max_c + 1]
                if height_layer is not None
                else None
            )
        else:
            vis_slices = list()
            height_slice = None

        fog_slice = None
        if tmap.fog_enabled and self.viewer_team is not None:
            fog_grid = tmap.fog_layers.get(self.viewer_team)
            if fog_grid is not None:
                fog_slice = fog_grid[min_r : max_r + 1, min_c : max_c + 1]

        sub_entities: list[Any] = list()
        surface_entities: list[Any] = list()
        air_entities: list[Any] = list()
        if self.world is not None and hasattr(self.world, 'entities'):
            for ent in self.world.entities.query_rect(min_r, min_c, max_r, max_c):
                domain = getattr(ent, 'movement_domain', 'ground')
                if domain == 'submarine' or getattr(ent, 'submerged', False):
                    sub_entities.append(ent)
                elif domain == 'air':
                    air_entities.append(ent)
                else:
                    surface_entities.append(ent)

        if self._terrain_dirty:
            self._rebuild_terrain(
                tmap, vis_slices, height_slice, fog_slice,
                min_r, min_c, max_r, max_c,
            )
            self._terrain_dirty = False

        if self._grid_dirty or getattr(self, '_last_grid_bounds', None) != bounds:
            self._rebuild_grid(tmap, min_r, min_c, max_r, max_c)
            self._last_grid_bounds = bounds
            self._grid_dirty = False

        if self._entities_dirty:
            self._rebuild_entities(tmap, sub_entities, surface_entities, air_entities)
            self._entities_dirty = False

        if self._roof_dirty:
            self._rebuild_roof(tmap, vis_slices, height_slice, fog_slice, min_r, min_c)
            self._roof_dirty = False

        if self._fog_dirty:
            self._rebuild_fog(tmap, fog_slice, min_r, min_c)
            self._fog_dirty = False

        if self._overlay_dirty:
            self._rebuild_overlay(tmap, surface_entities, air_entities)
            self._overlay_dirty = False

    # ------------------------------------------------------------------ #
    #  Terrain, Roof & Fog builders
    # ------------------------------------------------------------------ #

    def _rebuild_terrain(
        self,
        tmap: TileMap,
        vis_slices: Any,
        height_slice: Any | None,
        fog_slice: Any | None,
        min_r: int,
        min_c: int,
        max_r: int,
        max_c: int,
    ) -> None:
        self._built_terrain_bounds = (min_r, min_c, max_r, max_c)
        self._terrain_group.clear()
        ground = InstructionGroup()
        mid = InstructionGroup()

        roof_z = int(self.roof_z_threshold)
        for name, grid_slice in vis_slices:
            vlayer = tmap.visual_layers.get(name)
            z = vlayer.z_index if vlayer is not None else 0
            if z >= roof_z:
                continue
            target = ground if z in (0, 1) else mid
            shader_name = vlayer.shader if vlayer else None

            if shader_name:
                self._paint_tile_layer_shaded(
                    target, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice, shader_name,
                )
            else:
                layer_ctx, _ = self._get_layer_target(target, name, None)
                self._paint_tile_layer(
                    layer_ctx, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice,
                )

        self._terrain_group.add(ground)
        self._terrain_group.add(mid)
        self._paint_hazards(self._terrain_group, tmap, min_r, min_c, max_r, max_c, height_slice)

    def _rebuild_roof(
        self,
        tmap: TileMap,
        vis_slices: Any,
        height_slice: Any | None,
        fog_slice: Any | None,
        min_r: int,
        min_c: int,
    ) -> None:
        self._roof_group.clear()
        roof_z = int(self.roof_z_threshold)
        for name, grid_slice in vis_slices:
            vlayer = tmap.visual_layers.get(name)
            z = vlayer.z_index if vlayer is not None else 0
            if z < roof_z:
                continue
            shader_name = vlayer.shader if vlayer else None
            if shader_name:
                self._paint_tile_layer_shaded(
                    self._roof_group, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice, shader_name,
                )
            else:
                layer_ctx, _ = self._get_layer_target(self._roof_group, name, None)
                self._paint_tile_layer(
                    layer_ctx, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice,
                )

    def _get_layer_target(
        self,
        fallback: InstructionGroup,
        layer_name: str,
        shader_name: str | None,
        rgba: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[InstructionGroup, RenderContext | None]:
        key = str(shader_name or '').strip()
        if not key:
            return fallback, None

        cache_key = f'{layer_name}:{key}:{rgba}'
        entry = self._layer_shader_ctxs.get(cache_key)
        if entry is None:
            try:
                asset = AssetManager.default().load_shader(key)
            except Exception as exc:
                print(f'[TileMapView] Не удалось загрузить шейдер слоя {key!r}: {exc}')
                return fallback, None

            try:
                ctx = RenderContext(
                    use_parent_projection=True,
                    use_parent_modelview=True,
                    vs=asset.vertex_source,
                    fs=asset.fragment_source,
                )
            except Exception as exc:
                print(f'[TileMapView] Ошибка компиляции шейдера слоя {key!r}: {exc}')
                return fallback, None

            for u_name, u_val in asset.uniforms.items():
                ctx[u_name] = u_val
            ctx['u_time'] = self._layer_shader_time
            ctx['u_resolution'] = (float(self.width or 1), float(self.height or 1))
            ctx['color'] = rgba

            inner = InstructionGroup()
            ctx.add(inner)
            entry = (ctx, inner)
            self._layer_shader_ctxs[cache_key] = entry

        ctx, inner = entry
        inner.clear()
        fallback.add(ctx)
        return inner, ctx

    def _build_ortho_quad_mesh(
        self,
        dr: np.ndarray,
        dc: np.ndarray,
        min_r: int,
        min_c: int,
        total_rows: int,
        height_slice: Any | None = None,
        uvs: tuple[float, ...] = (0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0),
    ) -> tuple[list[float], list[int]]:
        """Generate quad mesh vertices (4 floats: x,y,u,v) and triangle indices."""
        cnt = len(dr)
        cell = float(self.cell_size)
        stride = self._step_px()
        pad = 0.25 if float(self.spacing) <= 0.0 else 0.0

        left = (min_c + dc).astype(np.float32) * stride - pad
        bot = (total_rows - 1 - (min_r + dr)).astype(np.float32) * stride - pad
        if height_slice is not None:
            bot = bot + height_slice[dr, dc].astype(np.float32) * float(self.elevation_step_px)

        right = left + cell + 2.0 * pad
        top = bot + cell + 2.0 * pad

        buf = np.empty((cnt, 4, 4), dtype=np.float32)
        buf[:, 0, 0], buf[:, 0, 1] = left, bot
        buf[:, 1, 0], buf[:, 1, 1] = right, bot
        buf[:, 2, 0], buf[:, 2, 1] = right, top
        buf[:, 3, 0], buf[:, 3, 1] = left, top
        buf[:, :, 2:4] = np.asarray(uvs, dtype=np.float32).reshape(4, 2)

        offsets = (np.arange(cnt, dtype=np.int32) * 4)[:, None]
        tri = np.asarray((0, 1, 2, 0, 2, 3), dtype=np.int32)[None, :]
        return buf.ravel().tolist(), (offsets + tri).ravel().tolist()

    def _rebuild_fog(
        self,
        tmap: TileMap,
        fog_slice: Any | None,
        min_r: int,
        min_c: int,
    ) -> None:
        self._fog_group.clear()
        if fog_slice is None:
            return

        csize = float(self.cell_size)
        total_rows = tmap.rows

        states_info = (
            (TileMap.FOG_UNEXPLORED, tuple(self.fog_unexplored_color)),
            (TileMap.FOG_EXPLORED, tuple(self.fog_explored_color)),
        )

        for state, rgba in states_info:
            dr, dc = np.nonzero(fog_slice == state)
            if len(dr) == 0:
                continue

            self._fog_group.add(Color(*rgba))

            if self.projection == 'ortho':
                vertices, indices = self._build_ortho_quad_mesh(
                    dr, dc, min_r, min_c, total_rows
                )
                self._fog_group.add(
                    Mesh(vertices=vertices, indices=indices, mode='triangles')
                )
            else:
                for r_off, c_off in zip(dr.tolist(), dc.tolist()):
                    px, py = self.world_to_canvas_px(min_r + r_off, min_c + c_off, elevation=0)
                    self._fog_group.add(Rectangle(pos=(px, py), size=(csize, csize)))

    def _paint_tile_layer(
        self,
        target: InstructionGroup,
        layer_name: str,
        grid_slice: Any,
        min_r: int,
        min_c: int,
        height_slice: Any | None,
        fog_slice: Any | None = None,
    ) -> None:
        """Обычный (не-шейдерный) слой: рисуем через Color + Mesh / _draw_player_stack."""
        tmap = self.active_map
        if tmap is None:
            return

        has_tileset = (
            (hasattr(tmap, 'get_layer_tileset') and bool(tmap.get_layer_tileset(layer_name)))
            or (layer_name in self._fallback_styles)
        )
        if not has_tileset:
            return

        total_rows = tmap.rows
        csize = float(self.cell_size)
        batchable = self.projection == 'ortho'

        visible_mask = None
        if fog_slice is not None and float(self.fog_unexplored_color[3]) >= 0.99:
            visible_mask = fog_slice != TileMap.FOG_UNEXPLORED

        unique_tids = np.unique(grid_slice)

        for raw_tid in unique_tids.tolist():
            tid = int(raw_tid)
            stack = self._resolve_tile_stack(tmap, layer_name, tid)
            if not stack:
                continue

            mask = grid_slice == tid
            if visible_mask is not None:
                mask = mask & visible_mask

            dr, dc = np.nonzero(mask)
            count = len(dr)
            if count == 0:
                continue

            p0 = stack[0]
            has_visual = p0.is_solid_color or p0.static_texture is not None
            is_static = (
                batchable
                and len(stack) == 1
                and not p0.is_animated
                and has_visual
                and p0.offset == (0.0, 0.0)
                and abs(p0.scale - 1.0) == 0.0
                and p0.visible
            )

            if is_static and count >= MESH_MIN_CELLS:
                tex = None if p0.is_solid_color else p0.current_texture()
                if not p0.is_solid_color and tex is None:
                    continue
                uvs = tuple(tex.tex_coords) if tex is not None else (
                    0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0
                )
                vertices, indices = self._build_ortho_quad_mesh(
                    dr, dc, min_r, min_c, total_rows,
                    height_slice=height_slice, uvs=uvs,
                )
                target.add(Color(*p0.base_rgba))
                if tex is not None:
                    target.add(Mesh(vertices=vertices, indices=indices,
                                    texture=tex, mode='triangles'))
                else:
                    target.add(Mesh(vertices=vertices, indices=indices,
                                    mode='triangles'))
            else:
                for r_off, c_off in zip(dr.tolist(), dc.tolist()):
                    r = min_r + r_off
                    c = min_c + c_off
                    elev = int(height_slice[r_off, c_off]) if height_slice is not None else 0
                    px, py = self.world_to_canvas_px(r, c, elevation=elev)
                    self._draw_player_stack(target, stack, px, py, csize, csize)

    def _paint_tile_layer_shaded(
        self,
        target: InstructionGroup,
        layer_name: str,
        grid_slice: Any,
        min_r: int,
        min_c: int,
        height_slice: Any | None,
        fog_slice: Any | None,
        shader_name: str,
    ) -> None:
        """Шейдерный слой: группируем по (tid, rgba), для каждой группы —
        свой RenderContext (свой uniform color), рисуем Mesh/Rectangle в его inner."""
        tmap = self.active_map
        if tmap is None:
            return

        has_tileset = (
            (hasattr(tmap, 'get_layer_tileset') and bool(tmap.get_layer_tileset(layer_name)))
            or (layer_name in self._fallback_styles)
        )
        if not has_tileset:
            return

        total_rows = tmap.rows
        csize = float(self.cell_size)

        visible_mask = None
        if fog_slice is not None and float(self.fog_unexplored_color[3]) >= 0.99:
            visible_mask = fog_slice != TileMap.FOG_UNEXPLORED

        unique_tids = np.unique(grid_slice)

        # Группируем ячейки по (tid, rgba)
        groups: dict[
            tuple[int, tuple[float, float, float, float]],
            tuple[np.ndarray, np.ndarray],
        ] = {}

        for raw_tid in unique_tids.tolist():
            tid = int(raw_tid)
            stack = self._resolve_tile_stack(tmap, layer_name, tid)
            if not stack:
                continue

            mask = grid_slice == tid
            if visible_mask is not None:
                mask = mask & visible_mask

            dr, dc = np.nonzero(mask)
            if len(dr) == 0:
                continue

            p0 = stack[0]
            rgba = tuple(float(x) for x in p0.base_rgba)
            key = (tid, rgba)
            if key in groups:
                prev_dr, prev_dc = groups[key]
                groups[key] = (
                    np.concatenate([prev_dr, dr]),
                    np.concatenate([prev_dc, dc]),
                )
            else:
                groups[key] = (dr, dc)

        # Для каждой группы — свой RenderContext с color = rgba
        for (tid, rgba), (dr, dc) in groups.items():
            stack = self._resolve_tile_stack(tmap, layer_name, tid)
            if not stack:
                continue

            p0 = stack[0]
            count = len(dr)

            layer_ctx, shader_ctx = self._get_layer_target(
                target, layer_name, shader_name, rgba=rgba
            )
            if shader_ctx is not None:
                shader_ctx['color'] = rgba

            # Батчевый путь для solid-color или текстуры без анимации
            if (
                self.projection == 'ortho'
                and len(stack) == 1
                and not p0.is_animated
                and (p0.is_solid_color or p0.static_texture is not None)
                and p0.offset == (0.0, 0.0)
                and abs(p0.scale - 1.0) == 0.0
                and p0.visible
                and count >= MESH_MIN_CELLS
            ):
                tex = None if p0.is_solid_color else p0.current_texture()
                if not p0.is_solid_color and tex is None:
                    continue
                uvs = tuple(tex.tex_coords) if tex is not None else (
                    0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0
                )
                verts, idxs = self._build_ortho_quad_mesh(
                    dr, dc, min_r, min_c, total_rows,
                    height_slice=height_slice, uvs=uvs,
                )
                if tex is not None:
                    layer_ctx.add(Mesh(vertices=verts, indices=idxs,
                                       texture=tex, mode='triangles'))
                else:
                    layer_ctx.add(Mesh(vertices=verts, indices=idxs,
                                       mode='triangles'))
            else:
                for r_off, c_off in zip(dr.tolist(), dc.tolist()):
                    r = min_r + r_off
                    c = min_c + c_off
                    elev = int(height_slice[r_off, c_off]) if height_slice is not None else 0
                    px, py = self.world_to_canvas_px(r, c, elevation=elev)
                    tex = p0.current_texture()
                    if p0.is_solid_color or tex is not None:
                        layer_ctx.add(Rectangle(
                            texture=tex, pos=(px, py), size=(csize, csize)
                        ))

    def _draw_player_stack(
        self,
        target: InstructionGroup,
        stack: list[CanvasLayerPlayer],
        px: float,
        py: float,
        w: float,
        h: float,
        *,
        tint: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        flip_x: bool = False,
        flip_y: bool = False,
        angle: float = 0.0,
    ) -> None:
        tr, tg, tb, ta = tint
        has_rot = abs(angle) > 1e-4
        if has_rot:
            target.add(PushMatrix())
            target.add(Rotate(angle=angle, origin=(px + w * 0.5, py + h * 0.5)))

        for player in stack:
            if not player.visible:
                continue
            tex = player.current_texture()
            if not player.is_solid_color and tex is None:
                continue

            sw = w * player.scale
            sh = h * player.scale
            ox, oy = player.offset
            rx = px + (w - sw) * 0.5 + ox
            ry = py + (h - sh) * 0.5 + oy

            if flip_x:
                rx += sw
                sw = -sw
            if flip_y:
                ry += sh
                sh = -sh

            pr, pg, pb, pa = player.base_rgba
            target.add(Color(pr * tr, pg * tg, pb * tb, pa * ta))

            rect = Rectangle(texture=tex, pos=(rx, ry), size=(sw, sh))
            if tex is not None and player.is_uv_animated:
                rect.tex_coords = player.current_tex_coords(tex)
            target.add(rect)

        if has_rot:
            target.add(PopMatrix())

    def _paint_hazards(
        self,
        target: InstructionGroup,
        tmap: TileMap,
        min_r: int, min_c: int, max_r: int, max_c: int,
        height_slice: Any | None,
    ) -> None:
        if not tmap.hazards_enabled:
            return
        h_type = tmap.data_layers['hazard_type'][min_r : max_r + 1, min_c : max_c + 1]
        h_pow = tmap.data_layers['hazard_power'][min_r : max_r + 1, min_c : max_c + 1]

        csize = float(self.cell_size)
        h_rows, h_cols = h_type.shape
        for dr in range(h_rows):
            r = min_r + dr
            for dc in range(h_cols):
                hid = int(h_type[dr, dc])
                if hid == HAZARD_NONE:
                    continue
                power = int(h_pow[dr, dc])
                if not (power > 0):
                    continue
                hr, hg, hb = self._hazard_colors.get(hid, (0.8, 0.2, 0.8))
                alpha = 0.15 + 0.75 * (float(power) / 255.0)
                c = min_c + dc
                elev = int(height_slice[dr, dc]) if height_slice is not None else 0
                px, py = self.world_to_canvas_px(r, c, elevation=elev)
                target.add(Color(hr, hg, hb, alpha))
                target.add(Rectangle(pos=(px, py), size=(csize, csize)))

    # ------------------------------------------------------------------ #
    #  Entities & Overlay builders
    # ------------------------------------------------------------------ #

    def _rebuild_entities(
        self,
        tmap: TileMap,
        sub_entities: list[Any],
        surface_entities: list[Any],
        air_entities: list[Any],
    ) -> None:
        self._entities_group.clear()
        self._paint_entities(self._entities_group, sub_entities, tmap)
        self._paint_entities(self._entities_group, surface_entities, tmap)
        self._paint_entities(self._entities_group, air_entities, tmap)

    def _resolve_entity_stack(self, entity: Any) -> list[CanvasLayerPlayer]:
        visual_sig = entity.current_visual
        cached = self._entity_players.get(entity.entity_id)
        if cached is not None:
            old_sig, stack = cached
            if old_sig == visual_sig:
                return stack

        pref_px = max(8, int(round(self.cell_size)))
        new_stack = compile_visual_stack(
            visual_sig,
            preferred_size=pref_px,
            auto_play=entity.playing,
        )
        cache_sig = dict(visual_sig) if isinstance(visual_sig, dict) else visual_sig
        self._entity_players[entity.entity_id] = (cache_sig, new_stack)
        return new_stack

    def _paint_entities(
        self,
        target: InstructionGroup,
        entities: list[Any],
        tmap: TileMap,
    ) -> None:
        if not entities:
            return

        csize = float(self.cell_size)
        step = self._step_px()
        selected_ids = (
            self.world.selection.selected_ids
            if self.world is not None and getattr(self.world, 'selection', None) is not None
            else frozenset()
        )

        sorted_entities = sorted(
            entities,
            key=lambda e: (getattr(e, 'z_layer', 1), getattr(e, 'depth_row', e.row)),
        )

        for entity in sorted_entities:
            if not getattr(entity, 'visible', True) or getattr(entity, 'destroyed', False):
                continue

            er, ec = entity.cell
            is_own = getattr(entity, 'team_id', 0) == self.viewer_team
            if self.viewer_team is not None and tmap.fog_enabled and not is_own:
                fog_val = tmap.get_fog(er, ec, team=self.viewer_team)
                if fog_val == TileMap.FOG_UNEXPLORED:
                    continue
                if fog_val != TileMap.FOG_VISIBLE and not getattr(entity, 'visible_in_fog', False):
                    continue

            if getattr(entity, 'submerged', False) and not is_own:
                continue

            elev = tmap.get_elevation(er, ec) if tmap.in_bounds(er, ec) else 0
            px, py = self.world_to_canvas_px(entity.row, entity.col, elevation=elev)

            fp_r, fp_c = getattr(entity, 'footprint', (1, 1))
            if self.projection == 'ortho' and fp_r > 1:
                py -= (fp_r - 1) * step

            ew = csize * fp_c * getattr(entity, 'scale_x', 1.0)
            eh = csize * fp_r * getattr(entity, 'scale_y', 1.0)
            ex = px + (csize * fp_c - ew) * 0.5
            ey = py + (csize * fp_r - eh) * 0.5

            if entity.entity_id in selected_ids:
                target.add(Color(*self.selection_ring_color))
                target.add(Rectangle(pos=(ex, ey), size=(ew, eh)))

            stack = self._resolve_entity_stack(entity)
            tr, tg, tb, ta = getattr(entity, 'tint_color', (1.0, 1.0, 1.0, 1.0))
            if getattr(entity, 'submerged', False):
                tint = (tr * 0.55, tg * 0.75, tb * 1.0, ta * 0.65)
            else:
                tint = (tr, tg, tb, ta)

            angle = float(getattr(entity, 'angle', 0.0))
            flip_x = bool(getattr(entity, 'flip_x', False))
            flip_y = bool(getattr(entity, 'flip_y', False))

            if abs(angle) > 1e-3:
                target.add(PushMatrix())
                target.add(Rotate(angle=angle, origin=(ex + ew * 0.5, ey + eh * 0.5)))
                self._draw_player_stack(
                    target, stack, ex, ey, ew, eh,
                    tint=tint, flip_x=flip_x, flip_y=flip_y,
                )
                target.add(PopMatrix())
            else:
                self._draw_player_stack(
                    target, stack, ex, ey, ew, eh,
                    tint=tint, flip_x=flip_x, flip_y=flip_y,
                )

            entity._dirty_mask = 0

    def _rebuild_overlay(
        self,
        tmap: TileMap,
        surface_entities: list[Any],
        air_entities: list[Any],
    ) -> None:
        self._overlay_group.clear()

        if self.show_route:
            pts: list[float] = list()
            for row, col in self.show_route:
                wx, wy = self.world_to_canvas_px(float(row) + 0.5, float(col) + 0.5)
                pts.extend([wx, wy])
            if len(pts) >= 4:
                self._overlay_group.add(Color(1, 1, 1, 0.85))
                self._overlay_group.add(Line(points=pts, width=1.5))

    def _rebuild_grid(
        self,
        tmap: TileMap,
        min_r: int,
        min_c: int,
        max_r: int,
        max_c: int,
    ) -> None:
        self._grid_group.clear()
        if not self.show_grid:
            return

        csize = float(self.cell_size)
        spacing = float(self.spacing)
        step = csize + spacing

        lines: list[tuple[float, float, float, float]] = list()

        if self.projection == 'ortho':
            total_rows = tmap.rows
            x0 = min_c * step
            x1 = max_c * step + csize
            y_top = (total_rows - 1 - min_r) * step + csize
            y_bot = (total_rows - 1 - max_r) * step

            y_coords: list[float] = list()
            for r in range(min_r, max_r + 1):
                y_cell_bot = (total_rows - 1 - r) * step
                y_cell_top = y_cell_bot + csize
                if not y_coords or abs(y_coords[-1] - y_cell_top) > 1e-4:
                    y_coords.append(y_cell_top)
                y_coords.append(y_cell_bot)

            for y in y_coords:
                lines.append((x0, y, x1, y))

            x_coords: list[float] = list()
            for c in range(min_c, max_c + 1):
                x_left = c * step
                x_right = x_left + csize
                if not x_coords or abs(x_coords[-1] - x_left) > 1e-4:
                    x_coords.append(x_left)
                x_coords.append(x_right)

            for x in x_coords:
                lines.append((x, y_bot, x, y_top))
        else:
            hw = csize * 0.5
            hh = csize * 0.25
            for r in range(min_r, max_r + 1):
                for c in range(min_c, max_c + 1):
                    px, py = self.world_to_canvas_px(r, c, elevation=0)
                    cx, cy = px + hw, py + hh
                    pts = (
                        (cx, cy + hh),
                        (cx + hw, cy),
                        (cx, cy - hh),
                        (cx - hw, cy),
                    )
                    for i in range(4):
                        x_a, y_a = pts[i]
                        x_b, y_b = pts[(i + 1) % 4]
                        lines.append((x_a, y_a, x_b, y_b))

        if not lines:
            return

        self._grid_group.add(Color(*self.grid_color))

        max_lines_per_mesh = 30000
        for start in range(0, len(lines), max_lines_per_mesh):
            chunk = lines[start : start + max_lines_per_mesh]
            vertices: list[float] = list()
            indices: list[int] = list()
            v_idx = 0
            for x_a, y_a, x_b, y_b in chunk:
                vertices.extend((x_a, y_a, 0.0, 0.0, x_b, y_b, 0.0, 0.0))
                indices.extend((v_idx, v_idx + 1))
                v_idx += 2
            self._grid_group.add(Mesh(vertices=vertices, indices=indices, mode='lines'))

    def _play_entity_sound(self, entity: Any, state: str | None = None) -> None:
        sounds = entity.sounds
        if not sounds:
            return

        st = (state or entity.state).lower()
        snd_spec = sounds.get(st)
        if snd_spec is None:
            snd_spec = sounds.get('default')
        if not snd_spec:
            return

        if isinstance(snd_spec, dict):
            snd_name = str(snd_spec.get('sound') or snd_spec.get('name') or '').strip()
            loop = bool(snd_spec.get('loop', False))
            volume = snd_spec.get('volume')
        else:
            snd_name = str(snd_spec).strip()
            loop = False
            volume = None

        if not snd_name:
            return

        from asset_kit.manager.asset_manager import AssetManager

        pool = AssetManager.default().load_sound_pool(snd_name, channels=4)
        if pool is not None:
            vol = float(volume) if volume is not None else None
            pool.play(volume=vol, loop=loop)