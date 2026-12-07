"""
TileGameObject & TilePhysicsGameObject — UI-agnostic world entities for 2D grid & tile maps.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Iterable
import numpy as np

# Bitmask flags for batching visual property updates per frame
DIRTY_POS       = 1   # row, col, scale_x, scale_y, footprint
DIRTY_TRANSFORM = 2   # angle, flip_x, flip_y
DIRTY_ANIM      = 4   # playing state changes
DIRTY_VISUAL    = 8   # state / current_asset, tint_color, visible, z_layer, props
DIRTY_ALL       = DIRTY_POS | DIRTY_TRANSFORM | DIRTY_ANIM | DIRTY_VISUAL

# Default behavioral presets by entity_type:
#   (selectable, group_selectable, blocks_cell, z_layer)
_ENTITY_TYPE_DEFAULTS: dict[str, tuple[bool, bool, bool, int]] = {
    'unit':       (True,  True,  False, 1),
    'building':   (True,  False, True,  1),
    'resource':   (True,  False, True,  1),
    'item':       (True,  False, False, 0),
    'decoration': (False, False, True,  1),
    'effect':     (False, False, False, 2),
}


@dataclass(slots=True)
class _EntityTimer:
    """Internal dt-driven timer bound to a single TileGameObject."""

    callback: Callable[[TileGameObject, Any], None]
    interval: float
    remaining: float
    repeat: bool = False
    cancelled: bool = False


class _TrackedProps(dict):
    """Dictionary of custom gameplay stats that automatically marks its owner dirty on mutation."""

    __slots__ = ('_owner',)

    def __init__(self, owner: TileGameObject, initial: dict[str, Any] | None = None):
        self._owner = owner
        super().__init__(initial or {})

    def _touch(self):
        self._owner._dirty_mask |= DIRTY_VISUAL

    def __setitem__(self, key: str, value: Any):
        if key not in self or self[key] != value:
            super().__setitem__(key, value)
            self._touch()

    def __delitem__(self, key: str):
        super().__delitem__(key)
        self._touch()

    def update(self, *args, **kwargs):
        super().update(*args, **kwargs)
        self._touch()

    def pop(self, *args) -> Any:
        res = super().pop(*args)
        self._touch()
        return res

    def clear(self):
        if self:
            super().clear()
            self._touch()


class TileGameObject:
    """Lightweight, UI-agnostic entity living on a `TileMap` / `TileWorld` grid."""

    __slots__ = (
        'entity_id',
        'kind',
        'entity_type',
        'layer',
         'map_name',
        'team',
        'team_id',
        'movement_domain',
        'submerged',
        'tags',
        'immune_tags',
        'lifetime',
        'destroyed',
        '_row',
        '_col',
        'footprint',
        'speed',
        '_scale_x',
        '_scale_y',
        'props',
        'assets',
        'overlay_layers',
        '_state',
        '_active_asset',
        '_playing',
        '_angle',
        '_flip_x',
        '_flip_y',
        '_tint_color',
        '_visible',
        '_z_layer',
        'facing_mode',
        'anim_prefix',
        'idle_prefix',
        'use_terrain_cost',
        'vision_radius',
        'blocks_cell',
        'selectable',
        'group_selectable',
        'show_route',
        'commander_id',
        'minion_ids',
        'minion_role',
        'follow_distance',
        '_last_cell',
        '_last_dir',
        '_path',
        '_goal_cell',
        '_on_arrive',
        'on_cell_enter',
        'on_replan',
        'auto_replan',
        'path_algo',
        'path_diagonal',
        'allow_unexplored',
        'use_fog_for_path',
        'pass_through_allies',
        'lookahead',
        '_dirty_mask',
        '_view',
        'solid_cells',
        'auto_remove',
        '_timers',
        'bound_type',
        'bound_value'
    )

    def __init__(
        self,
        entity_id: str = '',
        kind: str = 'unit',
        row: float = 0.0,
        col: float = 0.0,
        team: str = 'neutral',
        team_id: int = 0,
        entity_type: str = 'unit',
        is_effect: bool = False,
        movement_domain: str = 'ground',
        submerged: bool | None = None,
        tags: Iterable[str] | None = None,
        immune_tags: Iterable[str] | None = None,
        lifetime: float | None = None,
        footprint: tuple[int, int] = (1, 1),
        speed: float = 4.0,
        scale: float = 0.85,
        props: dict[str, Any] | None = None,
        assets: dict[str, Any] | Iterable[str] | None = None,
        layer: str | None = None,
        map_name: str = '',
        overlay_layers: Iterable[Any] | None = None,
        initial_state: str = '',
        facing_mode: str = 'none',
        anim_prefix: str = 'walk',
        idle_prefix: str = 'idle',
        use_terrain_cost: bool = True,
        vision_radius: int = 0,
        blocks_cell: bool | None = None,
        tint_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        visible: bool = True,
        z_layer: int | None = None,
        selectable: bool | None = None,
        group_selectable: bool | None = None,
        show_route: bool = True,
        commander_id: str | None = None,
        minion_ids: Iterable[str] | None = None,
        minion_role: str = 'escort',
        follow_distance: float = 1.5,
        auto_replan: bool = True,
        path_algo: str = 'astar',
        path_diagonal: bool = True,
        allow_unexplored: bool = True,
        use_fog_for_path: bool = True,
        pass_through_allies: bool = False,
        lookahead: int = 2,
        solid_cells: Iterable[tuple[int, int]] | None = None,
        auto_remove: bool | None = None,          
        bound_type: str = 'rect',
        bound_value: Any = None,
    ):

        
        self.bound_type: str = str(bound_type).strip().lower()
        self.bound_value: Any = bound_value

        self.entity_id = str(entity_id)
        self.kind = str(kind)
        self.team = str(team)
        self.team_id = int(team_id)
        self.layer: str = str(layer) if layer is not None else ''
        self.map_name: str = str(map_name or '')
        
        resolved_type = 'effect' if is_effect else str(entity_type).strip().lower()
        self.entity_type = resolved_type
        def_sel, def_grp, def_blk, def_z = _ENTITY_TYPE_DEFAULTS.get(
            resolved_type, (True, True, False, 1)
        )

        self.movement_domain: str = str(movement_domain)
        self.submerged: bool = (
            (self.movement_domain == 'submarine') if submerged is None else bool(submerged)
        )
        self.tags: set[str] = set(tags) if tags else set()
        self.immune_tags: set[str] = set(immune_tags) if immune_tags else set()
        self.lifetime: float | None = float(lifetime) if lifetime is not None else None
        self.destroyed: bool = False

        self.auto_remove: bool = (resolved_type == 'effect') if auto_remove is None else bool(auto_remove)
        self.selectable = def_sel if selectable is None else bool(selectable)
        self.group_selectable = def_grp if group_selectable is None else bool(group_selectable)
        self.blocks_cell = def_blk if blocks_cell is None else bool(blocks_cell)
        self._z_layer: int = def_z if z_layer is None else int(z_layer)

        fp_r, fp_c = footprint
        self.footprint: tuple[int, int] = (max(1, int(fp_r)), max(1, int(fp_c)))
        '''size of object in cells'''

        self._dirty_mask: int = DIRTY_ALL
        self._view: Any = None

        self._row = float(row)
        self._col = float(col)
        self.speed = float(speed)
        self._scale_x = float(scale)
        self._scale_y = float(scale)
        self.show_route = bool(show_route)

        self.commander_id: str | None = str(commander_id) if commander_id else None
        self.minion_ids: list[str] = [str(mid) for mid in minion_ids] if minion_ids else list()
        self.minion_role: str = str(minion_role)
        self.follow_distance: float = float(follow_distance)

        self.auto_replan = bool(auto_replan)
        self.path_algo = str(path_algo)
        self.path_diagonal = bool(path_diagonal)
        self.allow_unexplored = bool(allow_unexplored)
        self.use_fog_for_path = bool(use_fog_for_path)
        self.pass_through_allies = bool(pass_through_allies)
        self.lookahead = max(1, int(lookahead))
        self.auto_remove = auto_remove

        self.props: _TrackedProps = _TrackedProps(self, props)

        if isinstance(assets, dict):
            self.assets: dict[str, Any] = dict(assets)
        elif assets is not None:
            self.assets = {str(name): str(name) for name in assets}
        else:
            self.assets = {}

        self.overlay_layers: list[Any] = list(overlay_layers) if overlay_layers else list()
        self._state: str = ''
        self._active_asset: Any = ''
        self._playing: bool = True

        self._angle: float = 0.0
        self._flip_x: bool = False
        self._flip_y: bool = False
        self._tint_color: tuple[float, float, float, float] = tuple(tint_color)  # type: ignore[assignment]
        self._visible: bool = bool(visible)

        self.facing_mode = facing_mode
        self.anim_prefix = anim_prefix
        self.idle_prefix = idle_prefix

        self.use_terrain_cost = bool(use_terrain_cost)
        self.vision_radius = int(vision_radius)

        self._last_cell: tuple[int, int] = (round(self._row), round(self._col))
        self._last_dir: str = 'down'
        self._path: list[tuple[float, float]] = list()
        self._goal_cell: tuple[int, int] | None = None
        self._on_arrive: Callable[[TileGameObject], None] | None = None
        self.on_cell_enter: Callable[[TileGameObject, int, int], None] | None = None
        self.on_replan: Callable[[TileGameObject, Any], None] | None = None
        self._timers: list[_EntityTimer] = list()

        self.solid_cells = (
            tuple((int(dr), int(dc)) for dr, dc in solid_cells)
            if solid_cells is not None
            else None
        )

        start_state = initial_state or (next(iter(self.assets)) if self.assets else '')
        if start_state:
            self.state = start_state
        elif self.overlay_layers:
            self._sync_active_asset()

    @property
    def is_blocking(self) -> bool:
        """Alias for ``blocks_cell`` expected by ``EntityRegistry``."""
        return self.blocks_cell

    @property
    def is_effect(self) -> bool:
        return self.entity_type == 'effect'

    @property
    def is_building(self) -> bool:
        return self.entity_type == 'building'

    @property
    def z_layer(self) -> int:
        return self._z_layer

    @z_layer.setter
    def z_layer(self, val: int):
        v = int(val)
        if self._z_layer != v:
            self._z_layer = v
            self._dirty_mask |= DIRTY_VISUAL

    @property
    def occupied_cells(self) -> list[tuple[int, int]]:
        """Integer `(row, col)` cells that physically block movement/placement."""
        r0, c0 = self.cell
        if self.solid_cells is not None:
            return [(r0 + dr, c0 + dc) for dr, dc in self.solid_cells]
        fp_r, fp_c = self.footprint
        return [(r0 + dr, c0 + dc) for dr in range(fp_r) for dc in range(fp_c)]

    @property
    def depth_row(self) -> float:
        """Y-sort depth coordinate (uses solid trunk row if set, else bottom of footprint)."""
        if self.solid_cells:
            max_dr = max(dr for dr, _ in self.solid_cells)
            return self._row + max_dr
        return self._row + (self.footprint[0] - 1)

    # ------------------------------------------------------------------ #
    #  Internal dt-driven Timers
    # ------------------------------------------------------------------ #

    def schedule_once(
        self,
        delay: float,
        callback: Callable[[TileGameObject, Any], None],
    ) -> None:
        """Invoke ``callback(self, context)`` once after ``delay`` simulation seconds."""
        safe_delay = max(0.0, float(delay))
        self._timers.append(
            _EntityTimer(
                callback=callback,
                interval=safe_delay,
                remaining=safe_delay,
                repeat=False,
            )
        )

    def schedule_interval(
        self,
        interval: float,
        callback: Callable[[TileGameObject, Any], None],
    ) -> None:
        """Invoke ``callback(self, context)`` repeatedly every ``interval`` seconds."""
        safe_interval = max(1e-4, float(interval))
        self._timers.append(
            _EntityTimer(
                callback=callback,
                interval=safe_interval,
                remaining=safe_interval,
                repeat=True,
            )
        )

    def _tick_timers(self, dt: float, context: Any) -> None:
        if not self._timers:
            return
        for timer in list(self._timers):
            if timer.cancelled:
                continue
            timer.remaining -= dt
            if timer.remaining <= 0.0:
                timer.callback(self, context)
                if timer.repeat and not timer.cancelled and not self.destroyed:
                    timer.remaining += timer.interval
                else:
                    timer.cancelled = True
        self._timers = [t for t in self._timers if not t.cancelled]

    # ------------------------------------------------------------------ #
    #  State, Assets & Overlay Layers
    # ------------------------------------------------------------------ #

    def _resolve_active_asset(self) -> Any:
        base = self.assets.get(self._state, '') if self.assets else self._state
        if not self.overlay_layers:
            return base
        if isinstance(base, (list, tuple)):
            return [*base, *self.overlay_layers]
        return [base, *self.overlay_layers] if base else list(self.overlay_layers)

    def _sync_active_asset(self) -> None:
        new_asset = self._resolve_active_asset()
        if new_asset != self._active_asset:
            self._active_asset = new_asset
            self._dirty_mask |= DIRTY_VISUAL

    @property
    def state(self) -> str:
        return self._state

    @state.setter
    def state(self, val: str):
        if self._state == val:
            return
        self._state = val
        self._sync_active_asset()

    @property
    def current_asset(self) -> Any:
        """Asset key (str) or layer stack (list) resolved for `state` + `overlay_layers`."""
        return self._active_asset

    def set_asset(self, state: str, asset_spec: Any) -> None:
        """Register or update the asset key or layer stack for `state` at runtime."""
        self.assets[state] = asset_spec
        if self._state == state:
            self._sync_active_asset()

    def set_overlays(self, layers: Iterable[Any]) -> None:
        """Replace dynamic overlay layers (buffs, equipment, status FX)."""
        self.overlay_layers = list(layers)
        self._sync_active_asset()

    def add_overlay(self, layer_spec: Any) -> None:
        """Append a visual layer on top of the current state asset."""
        self.overlay_layers.append(layer_spec)
        self._sync_active_asset()

    def remove_overlay(self, layer_spec: Any) -> None:
        """Remove a previously added overlay layer."""
        if layer_spec in self.overlay_layers:
            self.overlay_layers.remove(layer_spec)
            self._sync_active_asset()

    # ------------------------------------------------------------------ #
    #  Position, Scale & Visual Properties
    # ------------------------------------------------------------------ #

    @property
    def row(self) -> float:
        return self._row

    @row.setter
    def row(self, val: float):
        val_f = float(val)
        if self._row != val_f:
            self._row = val_f
            self._dirty_mask |= DIRTY_POS

    @property
    def col(self) -> float:
        return self._col

    @col.setter
    def col(self, val: float):
        val_f = float(val)
        if self._col != val_f:
            self._col = val_f
            self._dirty_mask |= DIRTY_POS

    @property
    def scale(self) -> float:
        return self._scale_x

    @scale.setter
    def scale(self, val: float):
        v = float(val)
        if self._scale_x != v or self._scale_y != v:
            self._scale_x = self._scale_y = v
            self._dirty_mask |= DIRTY_POS

    @property
    def scale_x(self) -> float:
        return self._scale_x

    @scale_x.setter
    def scale_x(self, val: float):
        v = float(val)
        if self._scale_x != v:
            self._scale_x = v
            self._dirty_mask |= DIRTY_POS

    @property
    def scale_y(self) -> float:
        return self._scale_y

    @scale_y.setter
    def scale_y(self, val: float):
        v = float(val)
        if self._scale_y != v:
            self._scale_y = v
            self._dirty_mask |= DIRTY_POS

    @property
    def angle(self) -> float:
        return self._angle

    @angle.setter
    def angle(self, val: float):
        val_f = float(val)
        if self._angle != val_f:
            self._angle = val_f
            self._dirty_mask |= DIRTY_TRANSFORM

    @property
    def flip_x(self) -> bool:
        return self._flip_x

    @flip_x.setter
    def flip_x(self, val: bool):
        val_b = bool(val)
        if self._flip_x != val_b:
            self._flip_x = val_b
            self._dirty_mask |= DIRTY_TRANSFORM

    @property
    def flip_y(self) -> bool:
        return self._flip_y

    @flip_y.setter
    def flip_y(self, val: bool):
        val_b = bool(val)
        if self._flip_y != val_b:
            self._flip_y = val_b
            self._dirty_mask |= DIRTY_TRANSFORM

    @property
    def playing(self) -> bool:
        return self._playing

    @playing.setter
    def playing(self, val: bool):
        val_b = bool(val)
        if self._playing != val_b:
            self._playing = val_b
            self._dirty_mask |= DIRTY_ANIM

    @property
    def tint_color(self) -> tuple[float, float, float, float]:
        return self._tint_color

    @tint_color.setter
    def tint_color(self, val: tuple[float, float, float, float]):
        val_t = tuple(val)
        if self._tint_color != val_t:
            self._tint_color = val_t  # type: ignore[assignment]
            self._dirty_mask |= DIRTY_VISUAL

    @property
    def visible(self) -> bool:
        return self._visible

    @visible.setter
    def visible(self, val: bool):
        val_b = bool(val)
        if self._visible != val_b:
            self._visible = val_b
            self._dirty_mask |= DIRTY_VISUAL

    # ------------------------------------------------------------------ #
    #  Grid State & Smooth Path Movement
    # ------------------------------------------------------------------ #

    @property
    def cell(self) -> tuple[int, int]:
        """Current integer `(row, col)` anchor cell occupied by the entity."""
        return (round(self._row), round(self._col))

    @property
    def center_xy(self) -> tuple[float, float]:
        """Центр объекта в координатах сетки (x = col, y = row)."""
        fp_r, fp_c = self.footprint
        return (self._col + 0.5 * fp_c, self._row + 0.5 * fp_r)

    @property
    def bounding_radius(self) -> float:
        """Описывающий радиус для Broadphase и типа 'circle' (в клетках)."""
        if self.bound_type == 'circle' and isinstance(self.bound_value, (int, float)):
            return float(self.bound_value) * max(self._scale_x, self._scale_y)
        fp_r, fp_c = self.footprint
        hw = 0.5 * fp_c * self._scale_x
        hh = 0.5 * fp_r * self._scale_y
        if self.bound_type == 'rect' and isinstance(self.bound_value, (tuple, list)) and len(self.bound_value) == 2:
            hw = float(self.bound_value[0]) * self._scale_x
            hh = float(self.bound_value[1]) * self._scale_y
        return math.hypot(hw, hh)

    def get_world_polygon(self) -> np.ndarray:
        """Возвращает (N, 2) вершины коллайдера (x=col, y=row) с учётом позиции, масштаба и angle."""
        cx, cy = self.center_xy
        if self.bound_type == 'polygon' and self.bound_value is not None:
            pts = np.asarray(self.bound_value, dtype=np.float64) * np.array([self._scale_x, self._scale_y])
        else:
            fp_r, fp_c = self.footprint
            hw = 0.5 * fp_c * self._scale_x
            hh = 0.5 * fp_r * self._scale_y
            if self.bound_type == 'rect' and isinstance(self.bound_value, (tuple, list)) and len(self.bound_value) == 2:
                hw = float(self.bound_value[0]) * self._scale_x
                hh = float(self.bound_value[1]) * self._scale_y
            pts = np.array([[-hw, -hh], [hw, -hh], [hw, hh], [-hw, hh]], dtype=np.float64)

        if abs(self._angle) > 1e-4:
            rad = math.radians(self._angle)
            cos_a, sin_a = math.cos(rad), math.sin(rad)
            rot = np.array([[cos_a, -sin_a], [sin_a, cos_a]])
            pts = pts @ rot.T

        return pts + np.array([cx, cy])

    @property
    def is_moving(self) -> bool:
        """True while the entity still has remaining waypoints in its path."""
        return bool(self._path)

    @staticmethod
    def _unpack_context(context: Any) -> tuple[Any, Any]:
        """Support passing either ``TileWorld`` (has ``.map`` & ``.entities``) or raw ``TileMap``."""
        if context is None:
            return None, None
        tile_map = getattr(context, 'map', context)
        world = context if hasattr(context, 'entities') else None
        return world, tile_map

    def teleport(self, row: float, col: float, context: Any = None):
        """Instantly place the entity at `(row, col)` and clear its active path."""
        _, tile_map = self._unpack_context(context)
        self._path.clear()
        self._goal_cell = None
        self._on_arrive = None
        old_cell = self._last_cell
        self._row = float(row)
        self._col = float(col)
        self._dirty_mask |= DIRTY_POS

        new_cell = self.cell
        if new_cell != old_cell:
            self._last_cell = new_cell
            if tile_map is not None and hasattr(tile_map, '_on_object_cell_changed'):
                tile_map._on_object_cell_changed(self, old_cell, new_cell)

    def move_along(
        self,
        path: Iterable[tuple[float, float]],
        on_arrive: Callable[[TileGameObject], None] | None = None,
        goal_cell: tuple[int, int] | None = None,
    ):
        """Start smooth movement along a list of `(row, col)` grid waypoints."""
        self._path = [(float(r), float(c)) for r, c in path]
        self._on_arrive = on_arrive
        if goal_cell is not None:
            gr, gc = goal_cell
            self._goal_cell = (int(gr), int(gc))
        elif self._path:
            lr, lc = self._path[-1]
            self._goal_cell = (int(round(lr)), int(round(lc)))
        else:
            self._goal_cell = None
        if self._path and self._active_asset:
            self.playing = True

    def stop(self):
        """Halt movement immediately and clear remaining waypoints."""
        self._path.clear()
        self._goal_cell = None
        self._on_arrive = None
        self._update_heading(0.0, 0.0, moving=False)

    def _is_path_blocked(self, world: Any, tile_map: Any) -> bool:
        if not self._path or tile_map is None:
            return False

        for pr, pc in self._path:
            rr, cc = round(pr), round(pc)
            if hasattr(tile_map, 'get_move_cost'):
                cost = tile_map.get_move_cost(rr, cc, domain=self.movement_domain)
                if math.isinf(cost) or cost <= 0.0:
                    return True
            elif hasattr(tile_map, 'is_passable'):
                if not tile_map.is_passable(rr, cc, ignore_objects=True):
                    return True

        for pr, pc in self._path[:self.lookahead]:
            cell = (int(round(pr)), int(round(pc)))
            if cell == self.cell:
                continue

            if world is not None:
                neighbors = world.entities.at_cell(*cell)
            elif hasattr(tile_map, 'get_objects_at'):
                neighbors = tile_map.get_objects_at(*cell)
            else:
                neighbors = ()

            for other in neighbors:
                if other is self or not getattr(other, 'blocks_cell', False):
                    continue
                if getattr(other, 'movement_domain', 'ground') != self.movement_domain:
                    continue
                if self.pass_through_allies and other.team == self.team:
                    continue
                if other.is_moving:
                    continue
                return True

        return False

    def replan(self, context: Any) -> bool:
        """Recompute route to `_goal_cell` on `TileWorld` or `TileMap`."""
        world, tile_map = self._unpack_context(context)
        if self._goal_cell is None or (world is None and tile_map is None):
            return False
        if self.cell == self._goal_cell:
            self._path.clear()
            self._goal_cell = None
            return False

        if world is not None and getattr(world, 'pathfinder', None) is not None:
            res = world.query_path(
                self.cell,
                self._goal_cell,
                ignore_entity_id=self.entity_id,
            )
        else:
            find_fn = getattr(tile_map, 'find_path', None)
            if not callable(find_fn):
                return False
            res = find_fn(
                self.cell,
                self._goal_cell,
                algo=self.path_algo,
                diagonal=self.path_diagonal,
                team=self.team if self.use_fog_for_path else None,
                allow_unexplored=self.allow_unexplored,
            )

        if callable(self.on_replan):
            self.on_replan(self, res)

        if res.found:
            self._path = [(float(r), float(c)) for r, c in res.path]
            return True

        cb = self._on_arrive
        self.stop()
        if callable(cb):
            cb(self)
        return False

    def update(self, dt: float, world: Any = None) -> None:
        """Standard simulation entry point called by ``TileWorld.update(dt)``."""
        if self.destroyed:
            return

        dt_f = float(dt)
        if self.lifetime is not None:
            self.lifetime -= dt_f
            if self.lifetime <= 0.0:
                self.destroyed = True
                return

        self._tick_timers(dt_f, world)
        if self.destroyed:
            return

        self.step(dt_f, world)

    def step(self, dt: float, context: Any = None) -> bool:
        """Advance simulation by `dt` seconds. Returns True if position changed."""
        world, tile_map = self._unpack_context(context)
        if not self._path:
            return False

        if self.auto_replan and (world is not None or tile_map is not None):
            if self._is_path_blocked(world, tile_map):
                if not self.replan(context):
                    return False

        effective_speed = self.speed
        if self.use_terrain_cost and tile_map is not None:
            cr, cc = self.cell
            if tile_map.in_bounds(cr, cc):
                cost = tile_map.get_move_cost(cr, cc, domain=self.movement_domain)
                if cost > 0 and not math.isinf(cost):
                    effective_speed = self.speed / cost

        target_r, target_c = self._path[0]
        dr = target_r - self._row
        dc = target_c - self._col
        dist = math.hypot(dr, dc)
        max_step = effective_speed * float(dt)

        self._update_heading(dr, dc, moving=True)

        if dist <= max_step or dist < 1e-5:
            self._row = target_r
            self._col = target_c
            self._path.pop(0)
        else:
            ratio = max_step / dist
            self._row += dr * ratio
            self._col += dc * ratio

        self._dirty_mask |= DIRTY_POS

        new_cell = self.cell
        if new_cell != self._last_cell:
            old_cell = self._last_cell
            self._last_cell = new_cell
            if tile_map is not None and hasattr(tile_map, '_on_object_cell_changed'):
                tile_map._on_object_cell_changed(self, old_cell, new_cell)
            if callable(self.on_cell_enter):
                self.on_cell_enter(self, *new_cell)

        if not self._path:
            self._update_heading(0.0, 0.0, moving=False)
            if callable(self._on_arrive):
                cb = self._on_arrive
                self._on_arrive = None
                cb(self)

        return True

    def _update_heading(self, dr: float, dc: float, moving: bool):
        if self.facing_mode == 'none':
            return
        if moving and abs(dr) < 1e-5 and abs(dc) < 1e-5:
            return

        if self.facing_mode == 'flip_x':
            if moving and abs(dc) > 1e-5:
                self.flip_x = dc < 0
            return

        if self.facing_mode in ('rotate', 'flip_tilt') and moving:
            deg = math.degrees(math.atan2(-dr, dc))
            if self.facing_mode == 'flip_tilt':
                if dc < -1e-5:
                    self.flip_x = True
                elif dc > 1e-5:
                    self.flip_x = False
                if self.flip_x:
                    mirrored = (180.0 - deg) if deg >= 0 else (-180.0 - deg)
                    self.angle = -mirrored
                else:
                    self.angle = deg
            else:
                self.angle = deg
            return

        if self.facing_mode == 'directional_clips' and self.assets:
            if moving:
                deg = math.degrees(math.atan2(-dr, dc))
                if -22.5 <= deg < 22.5:           d8 = 'right'
                elif 22.5 <= deg < 67.5:          d8 = 'up_right'
                elif 67.5 <= deg < 112.5:         d8 = 'up'
                elif 112.5 <= deg < 157.5:        d8 = 'up_left'
                elif deg >= 157.5 or deg < -157.5: d8 = 'left'
                elif -157.5 <= deg < -112.5:      d8 = 'down_left'
                elif -112.5 <= deg < -67.5:       d8 = 'down'
                else:                             d8 = 'down_right'
                self._last_dir = d8
            else:
                d8 = self._last_dir

            prefix = self.anim_prefix if moving else self.idle_prefix
            cands = [f'{prefix}_{d8}']
            if '_' in d8:
                v, h = d8.split('_', 1)
                cands.extend([f'{prefix}_{h}', f'{prefix}_{v}'])

            for key in cands:
                if key in self.assets:
                    self.flip_x = False
                    self.state = key
                    self.playing = True
                    return

            if 'left' in d8:
                for key in cands:
                    alt = key.replace('left', 'right')
                    if alt in self.assets:
                        self.flip_x = True
                        self.state = alt
                        self.playing = True
                        return

            base_right = f'{prefix}_right'
            if moving and base_right in self.assets:
                self.state = base_right
                self.playing = True
                return

            if not moving:
                self.playing = False


class TilePhysicsGameObject(TileGameObject):
    """Kinematic / RigidBody extension of `TileGameObject` for real-time Canvas/OpenGL games."""

    __slots__ = ('vx', 'vy', 'ax', 'ay', 'mass', 'drag')

    def __init__(self, *args, mass: float = 1.0, drag: float = 0.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.vx: float = 0.0
        self.vy: float = 0.0
        self.ax: float = 0.0
        self.ay: float = 0.0
        self.mass: float = max(1e-5, float(mass))
        self.drag: float = float(drag)

    def apply_impulse(self, ix: float, iy: float):
        """Instantly alter velocity by impulse vector `(ix, iy)`."""
        self.vx += ix / self.mass
        self.vy += iy / self.mass

    def step(self, dt: float, context: Any = None) -> bool:
        _, tile_map = self._unpack_context(context)
        dt_f = float(dt)
        self.vx += self.ax * dt_f
        self.vy += self.ay * dt_f

        if self.drag > 0.0:
            factor = max(0.0, 1.0 - self.drag * dt_f)
            self.vx *= factor
            self.vy *= factor

        if abs(self.vx) > 1e-5 or abs(self.vy) > 1e-5:
            old_cell = self._last_cell
            self._col += self.vx * dt_f
            self._row += self.vy * dt_f
            self._dirty_mask |= DIRTY_POS

            new_cell = self.cell
            if new_cell != old_cell:
                self._last_cell = new_cell
                if tile_map is not None and hasattr(tile_map, '_on_object_cell_changed'):
                    tile_map._on_object_cell_changed(self, old_cell, new_cell)
                if callable(self.on_cell_enter):
                    self.on_cell_enter(self, *new_cell)
            return True

        return super().step(dt_f, context)


__all__ = [
    'DIRTY_POS',
    'DIRTY_TRANSFORM',
    'DIRTY_ANIM',
    'DIRTY_VISUAL',
    'DIRTY_ALL',
    'TileGameObject',
    'TilePhysicsGameObject',
]
