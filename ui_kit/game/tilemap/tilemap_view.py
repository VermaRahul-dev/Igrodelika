from __future__ import annotations

from typing import Any

from kivy.properties import (
    BooleanProperty, ListProperty, NumericProperty, ObjectProperty, OptionProperty,
)

from game_kit.worlds.tile.map.tile_map import TileMap
from backend.kivy.kivy_graphic2d import KivyGraphic2D
from graphic_kit.g2d.renderers.render_utils import compute_visible_cell_rect
from graphic_kit.g2d.renderers.tilemap_renderer import TileMapRenderer
from ui_kit.game.tilemap.base_map_view import BaseMapView


class TileMapView(BaseMapView):
    """Single-widget 2D tile map viewport delegating rendering to TileMapRenderer."""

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
        self._subscribed_world: Any = None
        super().__init__(**kwargs)

        self._g2d = KivyGraphic2D(self.canvas)
        self._renderer = TileMapRenderer(self._g2d, attach_to_root=True)
        self._sync_renderer_config()

        self.bind(
            tile_map=self._on_map_geometry_changed,
            cell_size=self._on_map_geometry_changed,
            spacing=self._on_map_geometry_changed,
            elevation_step_px=self._on_map_geometry_changed,
            roof_z_threshold=self._on_map_geometry_changed,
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
            selection_ring_color=lambda *_: self._invalidate_entities(),
            fog_unexplored_color=lambda *_: self._invalidate_fog(),
            fog_explored_color=lambda *_: self._invalidate_fog(),
        )

        if self.world is not None:
            self._on_world_changed()

    def _sync_renderer_config(self) -> None:
        r = self._renderer
        r.projection = str(self.projection)
        r.cell_size = float(self.cell_size)
        r.spacing = float(self.spacing)
        r.elevation_step_px = float(self.elevation_step_px)
        r.roof_z_threshold = int(self.roof_z_threshold)
        r.viewer_team = self.viewer_team
        r.show_route = list(self.show_route)
        r.show_grid = bool(self.show_grid)
        r.grid_color = tuple(self.grid_color)  # type: ignore[assignment]
        r.selection_ring_color = tuple(self.selection_ring_color)  # type: ignore[assignment]
        r.fog_unexplored_color = tuple(self.fog_unexplored_color)  # type: ignore[assignment]
        r.fog_explored_color = tuple(self.fog_explored_color)  # type: ignore[assignment]

    # ------------------------------------------------------------------ #
    #  Dirty flags
    # ------------------------------------------------------------------ #

    def request_redraw(self) -> None:
        self._renderer.invalidate_all()
        self._dirty_render = True

    def request_terrain_redraw(self) -> None:
        self._renderer.invalidate_terrain()
        self._dirty_render = True

    def request_entities_redraw(self) -> None:
        self._renderer.invalidate_entities()
        self._dirty_render = True

    def request_fog_redraw(self) -> None:
        self._renderer.invalidate_fog()
        self._dirty_render = True

    def _invalidate_overlay(self) -> None:
        self._renderer.show_route = list(self.show_route)
        self._renderer.invalidate_overlay()
        self._dirty_render = True

    def _invalidate_grid(self) -> None:
        self._renderer.show_grid = bool(self.show_grid)
        self._renderer.grid_color = tuple(self.grid_color)  # type: ignore[assignment]
        self._renderer.invalidate_grid()
        self._dirty_render = True

    def _invalidate_entities(self) -> None:
        self._renderer.selection_ring_color = tuple(self.selection_ring_color)  # type: ignore[assignment]
        self._renderer.invalidate_entities()
        self._dirty_render = True

    def _invalidate_fog(self) -> None:
        self._renderer.fog_unexplored_color = tuple(self.fog_unexplored_color)  # type: ignore[assignment]
        self._renderer.fog_explored_color = tuple(self.fog_explored_color)  # type: ignore[assignment]
        self._renderer.invalidate_fog()
        self._dirty_render = True

    def _invalidate_geometry(self) -> None:
        tmap = self.active_map
        built = self._renderer.built_terrain_bounds
        if tmap is None or built is None:
            self.request_redraw()
            return

        corners = [
            self.screen_to_world(self.x, self.y),
            self.screen_to_world(self.right, self.y),
            self.screen_to_world(self.x, self.top),
            self.screen_to_world(self.right, self.top),
        ]
        cur_bounds = compute_visible_cell_rect(
            corners, cull_margin=0, total_rows=tmap.rows, total_cols=tmap.cols
        )
        if cur_bounds is None:
            return

        b_min_r, b_min_c, b_max_r, b_max_c = built
        c_min_r, c_min_c, c_max_r, c_max_c = cur_bounds
        if (
            (b_min_r - c_min_r) > 0
            or (b_min_c - c_min_c) > 0
            or (c_max_r - b_max_r) > 0
            or (c_max_c - b_max_c) > 0
        ):
            self.request_redraw()

    # ------------------------------------------------------------------ #
    #  Map / viewport changes
    # ------------------------------------------------------------------ #

    @property
    def active_map(self) -> TileMap | None:
        if self.world is not None and getattr(self.world, 'maps', None):
            return self.world.map
        return self.tile_map

    def _on_world_changed(self, *_args: Any) -> None:
        from game_kit.world.protocols import WorldEvent

        if self._subscribed_world is not None and hasattr(self._subscribed_world, 'off'):
            self._subscribed_world.off(WorldEvent, self._on_world_event)

        if self.world is not None and hasattr(self.world, 'on'):
            self.world.on(WorldEvent, self._on_world_event)
            self._subscribed_world = self.world
        else:
            self._subscribed_world = None

        self._renderer.reset_caches()
        self._fit_camera_if_needed()
        self.request_redraw()

    def _on_world_event(self, ev: Any) -> None:
        from game_kit.world.protocols import (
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
            self._renderer.entity_renderer.remove(ev.entity_id)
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
            self._on_map_geometry_changed()
    def _on_map_geometry_changed(self, *_args: Any) -> None:
        self._sync_renderer_config()
        self._renderer.reset_caches()
        self._fit_camera_if_needed()
        self.request_redraw()

    def _on_viewport_resized(self, *_args: Any) -> None:
        self._renderer.reset_caches()
        self._fit_camera_if_needed()
        self.request_redraw()

    def _on_viewer_team_changed(self, *_args: Any) -> None:
        self._renderer.viewer_team = self.viewer_team
        if self.world is not None and hasattr(self.world, '_update_team_fog'):
            self.world._update_team_fog()
        self._renderer.reset_caches()
        self.request_redraw()

    # ------------------------------------------------------------------ #
    #  Style API
    # ------------------------------------------------------------------ #

    def set_layer_styles(
        self,
        layer_name: str,
        styles: dict[int, Any],
        *,
        clear_existing: bool = True,
    ) -> None:
        self._renderer.set_layer_styles(
            self.active_map, layer_name, styles, clear_existing=clear_existing
        )
        self._dirty_render = True

    def set_hazard_colors(self, colors: dict[int, tuple[float, float, float]]) -> None:
        self._renderer.set_hazard_colors(colors)
        self._dirty_render = True

    # ------------------------------------------------------------------ #
    #  Coordinate transforms
    # ------------------------------------------------------------------ #

    def _step_px(self) -> float:
        return self._renderer.step_px()

    def world_to_canvas_px(self, row: float, col: float, elevation: int = 0) -> tuple[float, float]:
        return self._renderer.world_to_canvas_px(self.active_map, row, col, elevation=elevation)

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
        if not self.auto_fit or self.width <= 0 or self.height <= 0:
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
    #  Animation stepping & Render delegation
    # ------------------------------------------------------------------ #

    def step_visual_animations(self, dt: float) -> None:
        changed = self._renderer.step_animations(
            dt,
            self.active_map,
            self.world,
            viewport_size=(float(self.width or 1.0), float(self.height or 1.0)),
        )
        if changed:
            self._dirty_render = True

    def _compute_visible_bounds(self, tmap: TileMap) -> tuple[int, int, int, int] | None:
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
        return compute_visible_cell_rect(
            corners,
            cull_margin=int(self.cull_margin),
            total_rows=tmap.rows,
            total_cols=tmap.cols,
        )

    def render_map(self) -> None:
        tmap = self.active_map
        bounds = self._compute_visible_bounds(tmap) if tmap is not None else None
        self._renderer.render(
            tmap,
            self.world,
            bounds,
            viewport_size=(float(self.width or 1.0), float(self.height or 1.0)),
        )

    # ------------------------------------------------------------------ #
    #  Sound playback
    # ------------------------------------------------------------------ #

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
