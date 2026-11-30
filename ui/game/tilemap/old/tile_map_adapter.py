"""
TileMapAdapter — Ready-to-use reactive UI adapter bridging `TileMap`
and `TileGameObject` registry with `StyledGameMap` + `SquadNavigationMixin`.
"""
from __future__ import annotations

from typing import Iterable

from game_engine.worlds import TileGameObject, TileMap
from game_engine.worlds.tile_game_object import DIRTY_ANIM, DIRTY_POS, DIRTY_TRANSFORM, DIRTY_VISUAL

from .squad_navigation_mixin import SquadNavigationMixin
from .styled_game_map_adapter import StyledGameMapAdapter
from ...ui_sprite import StyledSprite, UISprite


class TileMapAdapter(SquadNavigationMixin, StyledGameMapAdapter):
    """Out-of-the-box adapter connecting `TileMap` + `TileGameObject` to `StyledGameMap`."""

    DEFAULT_FOG_TINTS: dict[int, tuple[float, float, float, float]] = {
        TileMap.FOG_UNEXPLORED: (0.0, 0.0, 0.0, 1.0),
        TileMap.FOG_EXPLORED:   (0.45, 0.45, 0.52, 1.0),
        TileMap.FOG_VISIBLE:    (1.0, 1.0, 1.0, 1.0),
    }

    DEFAULT_UNEXPLORED_COLOR: tuple[float, float, float, float] = (0.06, 0.08, 0.10, 1.0)
    DEFAULT_ROUTE_COLOR: tuple[float, float, float, float] = (0.10, 0.42, 0.85, 0.55)
    DEFAULT_VISITED_COLOR: tuple[float, float, float, float] = (0.45, 0.35, 0.75, 0.35)

    def __init__(
        self,
        tile_map: TileMap,
        active_team: str = 'player',
        fog_enabled: bool = True,
        fog_tints: dict[int, tuple[float, float, float, float]] | None = None,
        unexplored_visual: tuple | str = DEFAULT_UNEXPLORED_COLOR,
        route_visual: tuple | str = DEFAULT_ROUTE_COLOR,
        visited_visual: tuple | str = DEFAULT_VISITED_COLOR,
        hide_enemies_in_fog: bool = True,
        path_algo: str = 'astar',
        path_diagonal: bool = True,
        allow_unexplored: bool = True,
        show_visited: bool = False,
        auto_replan: bool = True,
        squad_speed_mode: str = 'individual',
    ):
        super().__init__()
        self._tile_map = tile_map
        self._rows = tile_map.rows
        self._cols = tile_map.cols
        self._active_team = str(active_team)
        self._fog_enabled = bool(fog_enabled)
        self._fog_tints = dict(self.DEFAULT_FOG_TINTS)
        if fog_tints:
            self._fog_tints.update(fog_tints)

        self.unexplored_visual = unexplored_visual
        self.route_visual = route_visual
        self.visited_visual = visited_visual
        self.hide_enemies_in_fog = bool(hide_enemies_in_fog)

        self._layer_order: list[str] = [
            name for name, spec in getattr(tile_map, '_layers', {}).items()
            if getattr(spec, 'kind', 'tile') == 'tile'
        ]
        self._layer_visuals: dict[str, dict] = {}

        self._init_squad_nav(
            path_algo=path_algo,
            path_diagonal=path_diagonal,
            allow_unexplored=allow_unexplored,
            show_visited=show_visited,
            auto_replan=auto_replan,
            squad_speed_mode=squad_speed_mode,
        )

    @classmethod
    def create(
        cls,
        rows: int,
        cols: int,
        *,
        use_numpy: bool = True,
        active_team: str = 'player',
        fog_enabled: bool = True,
        **kwargs,
    ) -> TileMapAdapter:
        """Create a new `TileMap` and ready-to-use `TileMapAdapter` in one call."""
        tmap = TileMap(rows=rows, cols=cols, use_numpy=use_numpy)
        return cls(tile_map=tmap, active_team=active_team, fog_enabled=fog_enabled, **kwargs)

    # ------------------------------------------------------------------ #
    #  Declarative Layer Setup & Data Access
    # ------------------------------------------------------------------ #

    def add_layer(
        self,
        name: str,
        default=0,
        *,
        kind: str = 'tile',
        z_index: int = 0,
        visible: bool = True,
        move_costs: dict | None = None,
        blocks_move: bool = False,
        blocks_vision: bool = False,
        auto_clean: bool = False,
        colors: dict | None = None,
        textures: dict | None = None,
    ) -> None:
        layer_kind = str(kind).strip().lower()
        self._tile_map.add_layer(
            name,
            kind=layer_kind,
            default=default,
            z_index=z_index,
            visible=visible,
            move_costs=move_costs,
            blocks_move=blocks_move,
            blocks_vision=blocks_vision,
            auto_clean=auto_clean,
        )

        if layer_kind == 'tile':
            if name not in self._layer_order:
                self._layer_order.append(name)
            self._layer_order.sort(key=lambda k: self._tile_map._layers[k].z_index)

            mapping: dict = {}
            if colors:
                mapping.update(colors)
            if textures:
                mapping.update(textures)
            self._layer_visuals[name] = mapping

    def add_object(self, obj: TileGameObject, layer: str = '') -> TileGameObject:
        self._tile_map.add_object(obj, layer=layer)
        self.notify_data_changed()
        return obj
    def set_layer_visuals(self, name: str, mapping: dict) -> None:
        spec = self._tile_map._layers.get(name)
        if spec is None or getattr(spec, 'kind', 'tile') == 'tile':
            if name not in self._layer_order:
                self._layer_order.append(name)
        self._layer_visuals[name] = dict(mapping)
        self.notify_data_changed()

    @property
    def tile_map(self) -> TileMap:
        return self._tile_map

    @tile_map.setter
    def tile_map(self, value: TileMap) -> None:
        self._tile_map = value
        self._rows = value.rows
        self._cols = value.cols
        self._layer_order = [
            name for name, spec in getattr(value, '_layers', {}).items()
            if getattr(spec, 'kind', 'tile') == 'tile'
        ]
        self._selected_ids.clear()
        self._unit_goals.clear()
        self._saved_speeds.clear()
        self._route_cells.clear()
        self._visited_cells.clear()
        self.notify_data_changed()

    @property
    def active_team(self) -> str:
        return self._active_team

    @active_team.setter
    def active_team(self, value: str) -> None:
        v = str(value)
        if v != self._active_team:
            self._active_team = v
            self.notify_data_changed()

    @property
    def fog_enabled(self) -> bool:
        return self._fog_enabled

    @fog_enabled.setter
    def fog_enabled(self, value: bool) -> None:
        v = bool(value)
        if v != self._fog_enabled:
            self._fog_enabled = v
            self.notify_data_changed()

    def get_grid_size(self) -> tuple[int, int]:
        return (self._rows, self._cols)

    def get_cell(self, layer: str, row: int, col: int):
        return self._tile_map.get_cell(layer, row, col)

    def set_cell(self, layer: str, row: int, col: int, value, *, refresh_fog: bool = False) -> bool:
        changed = self._tile_map.set_cell(layer, row, col, value)
        if changed:
            if refresh_fog:
                self._tile_map.tick(0.0)
                self.notify_data_changed()
            else:
                self.notify_cell_changed(row, col)
            if self.auto_replan:
                self.replan_selected()
        return changed

    def get_fog_state(self, row: int, col: int) -> int:
        if not self._fog_enabled:
            return TileMap.FOG_VISIBLE
        return self._tile_map.get_fog(row, col, team=self._active_team)

    # ------------------------------------------------------------------ #
    #  Cell Rendering (Out-of-the-box Layered UISprite)
    # ------------------------------------------------------------------ #

    def get_cell_type(self, row: int, col: int) -> str:
        return 'tile'

    def create_cell(self, cell_type: str) -> UISprite:
        return UISprite(fit_mode='fill')

    def bind_cell(self, view: UISprite, row: int, col: int, cell_size: float) -> None:
        fog_state = self.get_fog_state(row, col)
        if fog_state == TileMap.FOG_UNEXPLORED:
            view.tint_color = (1.0, 1.0, 1.0, 1.0)
            view.asset = [self.unexplored_visual] if self.unexplored_visual else None
            return

        view.tint_color = self._fog_tints.get(fog_state, (1.0, 1.0, 1.0, 1.0))

        stack: list = []
        for layer_name in self._layer_order:
            spec = self._tile_map._layers.get(layer_name)
            if spec is not None and not spec.visible:
                continue
            mapping = self._layer_visuals.get(layer_name)
            if not mapping:
                continue
            val = self._tile_map.get_cell(layer_name, row, col)
            vis = mapping.get(val)
            if vis is not None:
                stack.append(vis)

        coord = (row, col)
        if coord in self._visited_cells and self.visited_visual is not None:
            stack.append(self.visited_visual)
        if coord in self._route_cells and self.route_visual is not None:
            stack.append(self.route_visual)

        view.asset = stack

    # ------------------------------------------------------------------ #
    #  GameObject Overlay Layer (Interactive StyledSprite)
    # ------------------------------------------------------------------ #

    def objects_at(self, row: int, col: int, *, visible_only: bool = True) -> list[TileGameObject]:
        res: list[TileGameObject] = []
        for obj in self._tile_map.objects.values():
            if not obj.visible or obj.cell != (row, col):
                continue
            if visible_only and self.hide_enemies_in_fog and self._fog_enabled:
                if obj.team != self._active_team and self.get_fog_state(row, col) != TileMap.FOG_VISIBLE:
                    continue
            res.append(obj)
        return res

    def get_visible_objects(self, r0: int, r1: int, c0: int, c1: int) -> Iterable[TileGameObject]:
        for obj in self._tile_map.objects.values():
            if not obj.visible:
                continue
            r, c = obj.cell
            if r < r0 or r > r1 or c < c0 or c > c1:
                continue
            if self.hide_enemies_in_fog and self._fog_enabled and obj.team != self._active_team:
                if self.get_fog_state(r, c) != TileMap.FOG_VISIBLE:
                    continue
            yield obj

    def get_object_pool_key(self, obj: TileGameObject) -> str:
        return obj.kind

    def create_object_view(self, pool_key: str) -> StyledSprite:
        return StyledSprite(
            style='',
            auto_size=False,
            track_hover=False,
            allow_ripple=False,
            border_radius='6dp',
            selected_border_color=(1.0, 0.85, 0.20, 1.0),
            selected_color=(1.0, 0.85, 0.20, 0.18),
        )

    def bind_object_view(self, view: StyledSprite, obj: TileGameObject) -> None:
        can_select = bool(getattr(obj, 'selectable', True))
        view.opacity = 1.0
        view.track_hover = can_select
        view.selected = can_select and self.is_selected(obj)
        view.border_width = '2dp' if view.selected else '0dp'
        view.tint_color = obj.tint_color
        view.asset = obj.current_asset
        view.playing = obj.playing

        prev_cb = getattr(view, '_on_anim_done_cb', None)
        if prev_cb is not None:
            view.unbind(on_animation_complete=prev_cb)
            view._on_anim_done_cb = None

        if self._tile_map.is_auto_clean_object(obj) and not view.has_active_animation:
            obj.playing = False
        else:
            cb = lambda _v, target=obj: setattr(target, 'playing', False)
            view._on_anim_done_cb = cb
            view.bind(on_animation_complete=cb)

    def unbind_object_view(self, view: StyledSprite, obj: TileGameObject | None) -> None:
        prev_cb = getattr(view, '_on_anim_done_cb', None)
        if prev_cb is not None:
            view.unbind(on_animation_complete=prev_cb)
            view._on_anim_done_cb = None

        view.selected = False
        view.border_width = '0dp'
        view.track_hover = False
        view.clear_animation()
        view.asset = None
        view.flip_x = False
        view.angle = 0.0

    def sync_object_view(
        self,
        view: StyledSprite,
        obj: TileGameObject,
        cell_size: float,
        to_world_pos,
    ) -> None:
        mask = obj._dirty_mask
        if not mask:
            return

        sx = float(getattr(obj, 'scale_x', getattr(obj, 'scale', 1.0)))
        sy = float(getattr(obj, 'scale_y', sx))

        if mask & DIRTY_POS:
            view.size = (cell_size * sx, cell_size * sy)
            view.pos = to_world_pos(obj.row, obj.col, sx, sy)

        if mask & DIRTY_TRANSFORM:
            view.flip_x = obj.flip_x
            view.flip_y = getattr(obj, 'flip_y', False)
            view.angle = obj.angle

        if mask & (DIRTY_VISUAL | DIRTY_ANIM):
            can_select = bool(getattr(obj, 'selectable', True))
            is_sel = can_select and self.is_selected(obj)
            if view.selected != is_sel:
                view.selected = is_sel
                view.border_width = '2dp' if is_sel else '0dp'
                redraw = getattr(view, '_redraw', None)
                if callable(redraw):
                    redraw()
            view.tint_color = obj.tint_color
            view.asset = obj.current_asset
            view.playing = obj.playing

        obj._dirty_mask = 0

    def tick(self, dt: float) -> None:
        removed = self._tile_map.clean()
        if removed:
            self.notify_data_changed()

        raw_changed = self._tile_map.tick(dt)
        if raw_changed:
            source = (
                raw_changed.get(self._active_team)
                if isinstance(raw_changed, dict)
                else raw_changed
            )
            if source:
                cells: set[tuple[int, int]] = set()
                for item in source:
                    if isinstance(item, (set, list)):
                        cells.update(item)
                    elif isinstance(item, tuple) and len(item) == 2 and isinstance(next(iter(item)), int):
                        cells.add(item)
                    elif isinstance(item, tuple):
                        cells.update(item)
                if cells:
                    self.notify_cells_changed(cells)

        self._check_blocked_active_routes()
        self._sync_selected_route()
