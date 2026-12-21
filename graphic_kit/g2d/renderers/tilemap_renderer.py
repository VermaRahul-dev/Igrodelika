from __future__ import annotations

from typing import Any
import numpy as np

from asset_kit.manager.asset_manager import AssetManager
from game_kit.world.hazards import HAZARD_ACID, HAZARD_FIRE, HAZARD_NONE, HAZARD_POISON, HAZARD_SMOKE
from game_kit.worlds.tile.layer.layer_rule import extract_visual_spec
from game_kit.worlds.tile.map.tile_map import TileMap
from graphic_kit.g2d.graphic2d import Graphic2D, GroupHandle, ShaderHandle
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g2d.renderers.entity_renderer import EntityRenderer
from graphic_kit.g2d.renderers.render_utils import (
    DEFAULT_QUAD_UVS,
    build_lines_mesh,
    build_ortho_quad_mesh,
    resolve_tex_coords,
)
from graphic_kit.g2d.renderers.visual_compiler import CanvasLayerPlayer, compile_visual_stack

DEFAULT_HAZARD_COLORS: dict[int, tuple[float, float, float]] = {
    HAZARD_POISON: (0.20, 0.85, 0.25),
    HAZARD_FIRE:   (1.00, 0.35, 0.08),
    HAZARD_SMOKE:  (0.55, 0.58, 0.62),
    HAZARD_ACID:   (0.75, 0.92, 0.12),
}

MESH_MIN_CELLS = 16


class TileMapRenderer:
    """Backend-agnostic 2D tilemap renderer built on top of ``Graphic2D``."""

    def __init__(
        self,
        g2d: Graphic2D,
        *,
        entity_renderer: EntityRenderer | None = None,
        attach_to_root: bool = True,
    ) -> None:
        self.g2d = g2d
        self.entity_renderer = entity_renderer if entity_renderer is not None else EntityRenderer()

        # Configuration parameters (synced from view or configured directly)
        self.projection: str = 'ortho'
        self.cell_size: float = 40.0
        self.spacing: float = 0.0
        self.elevation_step_px: float = 14.0
        self.roof_z_threshold: int = 10
        self.viewer_team: Any = 1

        self.show_route: list[tuple[float, float]] = []
        self.show_grid: bool = False
        self.grid_color: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.25)
        self.fog_unexplored_color: tuple[float, float, float, float] = (0.04, 0.05, 0.07, 1.0)
        self.fog_explored_color: tuple[float, float, float, float] = (0.04, 0.05, 0.07, 0.52)

        # Layer groups
        self.root_group: GroupHandle = g2d.create_group()
        self.terrain_group: GroupHandle = g2d.create_group()
        self.grid_group: GroupHandle = g2d.create_group()
        self.entities_group: GroupHandle = g2d.create_group()
        self.roof_group: GroupHandle = g2d.create_group()
        self.fog_group: GroupHandle = g2d.create_group()
        self.overlay_group: GroupHandle = g2d.create_group()

        for child in (
            self.terrain_group,
            self.grid_group,
            self.entities_group,
            self.roof_group,
            self.fog_group,
            self.overlay_group,
        ):
            g2d.add_to_parent(self.root_group, child)

        if attach_to_root:
            g2d.attach_root(self.root_group)

        # Internal caches
        self._tile_players_cache: dict[tuple[str, int], tuple[int, list[CanvasLayerPlayer]]] = {}
        self._fallback_styles: dict[str, dict[int, list[CanvasLayerPlayer]]] = {}
        self._hazard_colors: dict[int, tuple[float, float, float]] = dict(DEFAULT_HAZARD_COLORS)
        self._layer_shaders: dict[str, ShaderHandle] = {}
        self._layer_shader_time: float = 0.0

        # Mesh / immediate-mode caches (also used when supports_retained_groups=False)
        self._cached_grid_meshes: list[Mesh] = []
        self._cached_fog_meshes: list[tuple[tuple[float, float, float, float], Mesh]] = []
        self._built_terrain_bounds: tuple[int, int, int, int] | None = None
        self._last_grid_bounds: tuple[int, int, int, int] | None = None
        self._last_visual_version: int = -1

        # Dirty flags
        self.terrain_dirty: bool = True
        self.grid_dirty: bool = True
        self.entities_dirty: bool = True
        self.roof_dirty: bool = True
        self.fog_dirty: bool = True
        self.overlay_dirty: bool = True

    @property
    def selection_ring_color(self) -> tuple[float, float, float, float]:
        return self.entity_renderer.selection_ring_color

    @selection_ring_color.setter
    def selection_ring_color(self, rgba: tuple[float, float, float, float]) -> None:
        self.entity_renderer.selection_ring_color = tuple(rgba)  # type: ignore[assignment]

    @property
    def built_terrain_bounds(self) -> tuple[int, int, int, int] | None:
        return self._built_terrain_bounds

    # ------------------------------------------------------------------ #
    #  Invalidation API
    # ------------------------------------------------------------------ #

    def invalidate_all(self) -> None:
        self.terrain_dirty = True
        self.grid_dirty = True
        self.entities_dirty = True
        self.roof_dirty = True
        self.fog_dirty = True
        self.overlay_dirty = True

    def invalidate_terrain(self) -> None:
        self.terrain_dirty = True
        self.roof_dirty = True

    def invalidate_entities(self) -> None:
        self.entities_dirty = True

    def invalidate_fog(self) -> None:
        self.fog_dirty = True

    def invalidate_overlay(self) -> None:
        self.overlay_dirty = True

    def invalidate_grid(self) -> None:
        self.grid_dirty = True
        self._cached_grid_meshes.clear()

    def reset_caches(self) -> None:
        self._tile_players_cache.clear()
        self.entity_renderer.clear()
        self.entity_renderer.preferred_size = max(8, int(round(self.cell_size)))
        self._built_terrain_bounds = None
        self._last_grid_bounds = None
        self._last_visual_version = -1
        self._cached_grid_meshes.clear()
        self._cached_fog_meshes.clear()
        self.invalidate_all()

    # ------------------------------------------------------------------ #
    #  Style & Hazard configuration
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
        tmap: TileMap | None,
        layer_name: str,
        styles: dict[int, Any],
        *,
        clear_existing: bool = True,
    ) -> None:
        if tmap is not None and hasattr(tmap, 'set_layer_tileset') and layer_name in tmap.visual_layers:
            tmap.set_layer_tileset(layer_name, styles, clear_existing=clear_existing)
            self.invalidate_terrain()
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
        self.invalidate_terrain()

    def set_hazard_colors(self, colors: dict[int, tuple[float, float, float]]) -> None:
        self._hazard_colors.update(colors)
        self.invalidate_terrain()

    # ------------------------------------------------------------------ #
    #  Coordinates
    # ------------------------------------------------------------------ #

    def step_px(self) -> float:
        return float(self.cell_size) + float(self.spacing)

    def world_to_canvas_px(
        self,
        tmap: TileMap | None,
        row: float,
        col: float,
        elevation: int = 0,
    ) -> tuple[float, float]:
        rows = tmap.rows if tmap is not None else 1
        step = self.step_px()

        if self.projection == 'iso':
            half_w = step * 0.5
            half_h = step * 0.25
            wx = (col - row) * half_w
            wy = ((rows - 1 - row) - col) * half_h + elevation * float(self.elevation_step_px)
            return (wx, wy)

        wx = col * step
        wy = (rows - 1 - row) * step + elevation * float(self.elevation_step_px)
        return (wx, wy)

    # ------------------------------------------------------------------ #
    #  Animation stepping
    # ------------------------------------------------------------------ #

    def step_animations(
        self,
        dt: float,
        tmap: TileMap | None,
        world: Any = None,
        *,
        viewport_size: tuple[float, float] = (1.0, 1.0),
    ) -> bool:
        """Advance tile/entity animations and layer shader uniforms. Returns True if anything changed."""
        any_terrain = False
        any_fog = False
        any_entities = False

        if tmap is not None:
            cur_ver = getattr(tmap, 'visual_version', 0)
            if cur_ver != self._last_visual_version:
                self._last_visual_version = cur_ver
                any_terrain = True

        if (
            world is not None
            and self.viewer_team is not None
            and getattr(world, 'last_fog_diffs', None)
        ):
            if world.last_fog_diffs.get(self.viewer_team):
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

        entities = getattr(world, 'entities', None) if world is not None else None

        def _auto_remove_cb(ent: Any) -> None:
            try:
                ent.destroyed = True
            except AttributeError:
                if world is not None and hasattr(world, 'remove_entity'):
                    world.remove_entity(ent.entity_id)

        if self.entity_renderer.step(dt, entities, on_auto_remove=_auto_remove_cb):
            any_entities = True

        if self._layer_shaders:
            self._layer_shader_time += dt
            res = (float(viewport_size[0] or 1.0), float(viewport_size[1] or 1.0))
            for sh in self._layer_shaders.values():
                self.g2d.set_uniform(sh, 'u_time', self._layer_shader_time)
                self.g2d.set_uniform(sh, 'u_resolution', res)
                self.g2d.request_shader_update(sh)

        if any_fog:
            self.invalidate_fog()
        if any_terrain:
            self.invalidate_terrain()
        if any_entities:
            self.invalidate_entities()

        return any_fog or any_terrain or any_entities

    # ------------------------------------------------------------------ #
    #  Main render pipeline
    # ------------------------------------------------------------------ #

    def clear_all(self) -> None:
        self.g2d.clear_group(self.terrain_group)
        self.g2d.clear_group(self.grid_group)
        self.g2d.clear_group(self.entities_group)
        self.g2d.clear_group(self.roof_group)
        self.g2d.clear_group(self.fog_group)
        self.g2d.clear_group(self.overlay_group)
        self._last_grid_bounds = None

    def render(
        self,
        tmap: TileMap | None,
        world: Any,
        bounds: tuple[int, int, int, int] | None,
        *,
        viewport_size: tuple[float, float] = (1.0, 1.0),
    ) -> None:
        if tmap is None or bounds is None:
            self.clear_all()
            return

        retained = self.g2d.supports_retained_groups
        if not retained:
            self.g2d.clear_group(self.terrain_group)
            self.g2d.clear_group(self.grid_group)
            self.g2d.clear_group(self.entities_group)
            self.g2d.clear_group(self.roof_group)
            self.g2d.clear_group(self.fog_group)
            self.g2d.clear_group(self.overlay_group)

        min_r, min_c, max_r, max_c = bounds

        need_slices = self.terrain_dirty or self.roof_dirty or not retained
        if need_slices:
            _, vis_slices = tmap.get_visible_visual_slices(min_r, min_c, max_r, max_c)
            height_layer = tmap.data_layers.get('height')
            height_slice = (
                height_layer[min_r : max_r + 1, min_c : max_c + 1]
                if height_layer is not None
                else None
            )
        else:
            vis_slices = []
            height_slice = None

        fog_slice = None
        if tmap.fog_enabled and self.viewer_team is not None:
            fog_grid = tmap.fog_layers.get(self.viewer_team)
            if fog_grid is not None:
                fog_slice = fog_grid[min_r : max_r + 1, min_c : max_c + 1]

        sub_entities: list[Any] = []
        surface_entities: list[Any] = []
        air_entities: list[Any] = []
        if world is not None and hasattr(world, 'entities'):
            for ent in world.entities.query_rect(min_r, min_c, max_r, max_c):
                domain = getattr(ent, 'movement_domain', 'ground')
                if domain == 'submarine' or getattr(ent, 'submerged', False):
                    sub_entities.append(ent)
                elif domain == 'air':
                    air_entities.append(ent)
                else:
                    surface_entities.append(ent)

        if self.terrain_dirty or not retained:
            self._rebuild_terrain(
                tmap, vis_slices, height_slice, fog_slice,
                min_r, min_c, max_r, max_c,
                viewport_size=viewport_size,
            )
            self.terrain_dirty = False

        grid_bounds_changed = self._last_grid_bounds != bounds
        if self.grid_dirty or grid_bounds_changed or not retained:
            self._rebuild_grid(
                tmap, min_r, min_c, max_r, max_c,
                recompute=self.grid_dirty or grid_bounds_changed or not self._cached_grid_meshes,
            )
            self._last_grid_bounds = bounds
            self.grid_dirty = False

        if self.entities_dirty or not retained:
            self._rebuild_entities(tmap, world, sub_entities, surface_entities, air_entities)
            self.entities_dirty = False

        if self.roof_dirty or not retained:
            self._rebuild_roof(
                tmap, vis_slices, height_slice, fog_slice, min_r, min_c,
                viewport_size=viewport_size,
            )
            self.roof_dirty = False

        if self.fog_dirty or not retained:
            self._rebuild_fog(
                tmap, fog_slice, min_r, min_c,
                recompute=self.fog_dirty or not self._cached_fog_meshes,
            )
            self.fog_dirty = False

        if self.overlay_dirty or not retained:
            self._rebuild_overlay(tmap)
            self.overlay_dirty = False

    # ------------------------------------------------------------------ #
    #  Terrain, Roof, Fog, Grid, Entities & Overlay builders
    # ------------------------------------------------------------------ #

    def _get_layer_target(
        self,
        fallback: GroupHandle,
        layer_name: str,
        shader_name: str | None,
        *,
        rgba: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        viewport_size: tuple[float, float] = (1.0, 1.0),
    ) -> tuple[GroupHandle, ShaderHandle | None]:
        key = str(shader_name or '').strip()
        if not key:
            return fallback, None

        cache_key = f'{layer_name}:{key}:{rgba}'
        sh = self._layer_shaders.get(cache_key)
        if sh is None:
            try:
                asset = AssetManager.default().load_shader(key)
            except Exception as exc:
                print(f'[TileMapRenderer] Не удалось загрузить шейдер слоя {key!r}: {exc}')
                return fallback, None

            sh = self.g2d.create_shader(asset)
            if sh is None:
                return fallback, None

            self.g2d.set_uniform(sh, 'u_time', self._layer_shader_time)
            self.g2d.set_uniform(
                sh, 'u_resolution', (float(viewport_size[0] or 1.0), float(viewport_size[1] or 1.0))
            )
            self.g2d.set_uniform(sh, 'color', rgba)
            self._layer_shaders[cache_key] = sh

        inner = self.g2d.begin_shader(fallback, sh)
        return inner, sh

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
        *,
        viewport_size: tuple[float, float] = (1.0, 1.0),
    ) -> None:
        self._built_terrain_bounds = (min_r, min_c, max_r, max_c)
        self.g2d.clear_group(self.terrain_group)
        ground = self.g2d.create_group()
        mid = self.g2d.create_group()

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
                    tmap, target, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice, shader_name,
                    viewport_size=viewport_size,
                )
            else:
                self._paint_tile_layer(
                    tmap, target, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice,
                )

        self.g2d.add_to_parent(self.terrain_group, ground)
        self.g2d.add_to_parent(self.terrain_group, mid)
        self._paint_hazards(self.terrain_group, tmap, min_r, min_c, max_r, max_c, height_slice)

    def _rebuild_roof(
        self,
        tmap: TileMap,
        vis_slices: Any,
        height_slice: Any | None,
        fog_slice: Any | None,
        min_r: int,
        min_c: int,
        *,
        viewport_size: tuple[float, float] = (1.0, 1.0),
    ) -> None:
        self.g2d.clear_group(self.roof_group)
        roof_z = int(self.roof_z_threshold)
        for name, grid_slice in vis_slices:
            vlayer = tmap.visual_layers.get(name)
            z = vlayer.z_index if vlayer is not None else 0
            if z < roof_z:
                continue
            shader_name = vlayer.shader if vlayer else None
            if shader_name:
                self._paint_tile_layer_shaded(
                    tmap, self.roof_group, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice, shader_name,
                    viewport_size=viewport_size,
                )
            else:
                self._paint_tile_layer(
                    tmap, self.roof_group, name, grid_slice, min_r, min_c,
                    height_slice, fog_slice,
                )

    def _paint_tile_layer(
        self,
        tmap: TileMap,
        target: GroupHandle,
        layer_name: str,
        grid_slice: Any,
        min_r: int,
        min_c: int,
        height_slice: Any | None,
        fog_slice: Any | None = None,
    ) -> None:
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

        for raw_tid in np.unique(grid_slice).tolist():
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
                uvs = resolve_tex_coords(tex)
                mesh = build_ortho_quad_mesh(
                    dr, dc, min_r, min_c, total_rows,
                    cell_size=csize,
                    spacing=self.spacing,
                    elevation_step_px=self.elevation_step_px,
                    height_slice=height_slice,
                    uvs=uvs,
                )
                self.g2d.set_color(target, p0.base_rgba)
                self.g2d.draw_mesh(target, mesh, texture=tex, mode='triangles')
            else:
                for r_off, c_off in zip(dr.tolist(), dc.tolist()):
                    r = min_r + r_off
                    c = min_c + c_off
                    elev = int(height_slice[r_off, c_off]) if height_slice is not None else 0
                    px, py = self.world_to_canvas_px(tmap, r, c, elevation=elev)
                    EntityRenderer.draw_player_stack(self.g2d, target, stack, px, py, csize, csize)

    def _paint_tile_layer_shaded(
        self,
        tmap: TileMap,
        target: GroupHandle,
        layer_name: str,
        grid_slice: Any,
        min_r: int,
        min_c: int,
        height_slice: Any | None,
        fog_slice: Any | None,
        shader_name: str,
        *,
        viewport_size: tuple[float, float] = (1.0, 1.0),
    ) -> None:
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

        groups: dict[
            tuple[int, tuple[float, float, float, float]],
            tuple[np.ndarray, np.ndarray],
        ] = {}

        for raw_tid in np.unique(grid_slice).tolist():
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
            key = (tid, rgba)  # type: ignore[assignment]
            if key in groups:
                prev_dr, prev_dc = groups[key]
                groups[key] = (np.concatenate([prev_dr, dr]), np.concatenate([prev_dc, dc]))
            else:
                groups[key] = (dr, dc)

        for (tid, rgba), (dr, dc) in groups.items():
            stack = self._resolve_tile_stack(tmap, layer_name, tid)
            if not stack:
                continue

            p0 = stack[0]
            count = len(dr)

            layer_ctx, shader_ctx = self._get_layer_target(
                target, layer_name, shader_name,
                rgba=rgba,
                viewport_size=viewport_size,
            )
            if shader_ctx is not None:
                self.g2d.set_uniform(shader_ctx, 'color', rgba)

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
                uvs = resolve_tex_coords(tex)
                mesh = build_ortho_quad_mesh(
                    dr, dc, min_r, min_c, total_rows,
                    cell_size=csize,
                    spacing=self.spacing,
                    elevation_step_px=self.elevation_step_px,
                    height_slice=height_slice,
                    uvs=uvs,
                )
                self.g2d.draw_mesh(layer_ctx, mesh, texture=tex, mode='triangles')
            else:
                for r_off, c_off in zip(dr.tolist(), dc.tolist()):
                    r = min_r + r_off
                    c = min_c + c_off
                    elev = int(height_slice[r_off, c_off]) if height_slice is not None else 0
                    px, py = self.world_to_canvas_px(tmap, r, c, elevation=elev)
                    tex = p0.current_texture()
                    if p0.is_solid_color or tex is not None:
                        self.g2d.draw_rect(layer_ctx, px, py, csize, csize, texture=tex)

    def _paint_hazards(
        self,
        target: GroupHandle,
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
                if power <= 0:
                    continue
                hr, hg, hb = self._hazard_colors.get(hid, (0.8, 0.2, 0.8))
                alpha = 0.15 + 0.75 * (float(power) / 255.0)
                c = min_c + dc
                elev = int(height_slice[dr, dc]) if height_slice is not None else 0
                px, py = self.world_to_canvas_px(tmap, r, c, elevation=elev)
                self.g2d.set_color(target, (hr, hg, hb, alpha))
                self.g2d.draw_rect(target, px, py, csize, csize)

    def _rebuild_fog(
        self,
        tmap: TileMap,
        fog_slice: Any | None,
        min_r: int,
        min_c: int,
        *,
        recompute: bool = True,
    ) -> None:
        self.g2d.clear_group(self.fog_group)
        if fog_slice is None:
            self._cached_fog_meshes.clear()
            return

        csize = float(self.cell_size)
        total_rows = tmap.rows

        if self.projection == 'ortho':
            if recompute:
                self._cached_fog_meshes.clear()
                states_info = (
                    (TileMap.FOG_UNEXPLORED, tuple(self.fog_unexplored_color)),
                    (TileMap.FOG_EXPLORED, tuple(self.fog_explored_color)),
                )
                for state, rgba in states_info:
                    dr, dc = np.nonzero(fog_slice == state)
                    if len(dr) == 0:
                        continue
                    mesh = build_ortho_quad_mesh(
                        dr, dc, min_r, min_c, total_rows,
                        cell_size=csize,
                        spacing=self.spacing,
                        uvs=DEFAULT_QUAD_UVS,
                    )
                    self._cached_fog_meshes.append((rgba, mesh))  # type: ignore[arg-type]

            for rgba, mesh in self._cached_fog_meshes:
                self.g2d.set_color(self.fog_group, rgba)
                self.g2d.draw_mesh(self.fog_group, mesh, mode='triangles')
        else:
            self._cached_fog_meshes.clear()
            states_info = (
                (TileMap.FOG_UNEXPLORED, tuple(self.fog_unexplored_color)),
                (TileMap.FOG_EXPLORED, tuple(self.fog_explored_color)),
            )
            for state, rgba in states_info:
                dr, dc = np.nonzero(fog_slice == state)
                if len(dr) == 0:
                    continue
                self.g2d.set_color(self.fog_group, rgba)  # type: ignore[arg-type]
                for r_off, c_off in zip(dr.tolist(), dc.tolist()):
                    px, py = self.world_to_canvas_px(tmap, min_r + r_off, min_c + c_off, elevation=0)
                    self.g2d.draw_rect(self.fog_group, px, py, csize, csize)


    def _rebuild_entities(
        self,
        tmap: TileMap,
        world: Any,
        sub_entities: list[Any],
        surface_entities: list[Any],
        air_entities: list[Any],
    ) -> None:
        self.g2d.clear_group(self.entities_group)
        selected_ids = (
            world.selection.selected_ids
            if world is not None and getattr(world, 'selection', None) is not None
            else frozenset()
        )
        step = self.step_px()

        def _w2px(r: float, c: float, elev: int) -> tuple[float, float]:
            return self.world_to_canvas_px(tmap, r, c, elevation=elev)

        def _elev(er: int, ec: int) -> int:
            return tmap.get_elevation(er, ec) if tmap.in_bounds(er, ec) else 0

        def _fog(er: int, ec: int) -> int:
            return tmap.get_fog(er, ec, team=self.viewer_team)

        for bucket in (sub_entities, surface_entities, air_entities):
            self.entity_renderer.render(
                self.g2d,
                self.entities_group,
                bucket,
                cell_size=self.cell_size,
                step_px=step,
                projection=self.projection,
                world_to_canvas_px=_w2px,
                get_elevation=_elev,
                fog_enabled=tmap.fog_enabled,
                viewer_team=self.viewer_team,
                get_fog=_fog,
                fog_unexplored_val=TileMap.FOG_UNEXPLORED,
                fog_visible_val=TileMap.FOG_VISIBLE,
                selected_ids=selected_ids,
            )

    def _rebuild_overlay(self, tmap: TileMap) -> None:
        self.g2d.clear_group(self.overlay_group)
        if self.show_route:
            pts: list[float] = []
            for row, col in self.show_route:
                wx, wy = self.world_to_canvas_px(tmap, float(row) + 0.5, float(col) + 0.5)
                pts.extend([wx, wy])
            if len(pts) >= 4:
                self.g2d.set_color(self.overlay_group, (1.0, 1.0, 1.0, 0.85))
                self.g2d.draw_line(self.overlay_group, pts, width=1.5)

    def _rebuild_grid(
        self,
        tmap: TileMap,
        min_r: int,
        min_c: int,
        max_r: int,
        max_c: int,
        *,
        recompute: bool = True,
    ) -> None:
        self.g2d.clear_group(self.grid_group)
        if not self.show_grid:
            self._cached_grid_meshes.clear()
            return

        if recompute:
            self._cached_grid_meshes.clear()
            csize = float(self.cell_size)
            step = self.step_px()
            lines: list[tuple[float, float, float, float]] = []

            if self.projection == 'ortho':
                total_rows = tmap.rows
                x0 = min_c * step
                x1 = max_c * step + csize
                y_top = (total_rows - 1 - min_r) * step + csize
                y_bot = (total_rows - 1 - max_r) * step

                y_coords: list[float] = []
                for r in range(min_r, max_r + 1):
                    y_cell_bot = (total_rows - 1 - r) * step
                    y_cell_top = y_cell_bot + csize
                    if not y_coords or abs(y_coords[-1] - y_cell_top) > 1e-4:
                        y_coords.append(y_cell_top)
                    y_coords.append(y_cell_bot)

                for y in y_coords:
                    lines.append((x0, y, x1, y))

                x_coords: list[float] = []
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
                        px, py = self.world_to_canvas_px(tmap, r, c, elevation=0)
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

            max_lines_per_mesh = 30000
            for start in range(0, len(lines), max_lines_per_mesh):
                chunk = lines[start : start + max_lines_per_mesh]
                self._cached_grid_meshes.append(build_lines_mesh(chunk))

        if not self._cached_grid_meshes:
            return

        self.g2d.set_color(self.grid_group, tuple(self.grid_color))  # type: ignore[arg-type]
        for mesh in self._cached_grid_meshes:
            self.g2d.draw_mesh(self.grid_group, mesh, mode='lines')
