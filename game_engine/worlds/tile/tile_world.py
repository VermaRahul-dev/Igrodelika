from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Iterable

from game_engine.registry import EntityRegistry
from game_engine.selection import SelectionManager
from game_engine.world import World
from game_engine.worlds.tile.tile_navigation_mixin import TileNavigationMixin
from game_engine.worlds.tile.tile_selection_mixin import TileSelectionMixin
from game_engine.worlds.tile.tile_map import TileMap
from dataclasses import dataclass
from game_engine.protocols import WorldEvent

if TYPE_CHECKING:
    from game_engine.worlds.tile.pathfinding.world_adapter import WorldPathfinder

@dataclass(frozen=True, kw_only=True)
class MapChangedEvent(WorldEvent):
    """Событие смены активной карты или её размеров (виджет сам перестроит камеру и кэш)."""
    map_name: str = ''

class TileWorld(TileNavigationMixin, TileSelectionMixin, World):
    """2D grid-based simulation world supporting multiple maps, fog, pathfinding, and AI teams."""

    def __init__(
        self,
        tile_map: TileMap | None = None,
        *,
        team_count: int = 2,
        selection_enabled: bool = True,
        pathfinder: WorldPathfinder | None = None,
        hazard_updater: Callable[[Any, float, TileWorld], None] | None = None,
        auto_initialize: bool = True,
    ) -> None:
        """Initialize a TileWorld with an optional pre-built map or declarative lifecycle."""
        super().__init__(team_count=team_count)

        self.maps: dict[str, TileMap] = {}
        self.active_map_name: str = 'default'

        self.map_ready: bool = False
        self.spawn_ready: bool = False

        self.selection_enabled: bool = bool(selection_enabled)
        self.selection: SelectionManager | None = (
            SelectionManager() if self.selection_enabled else None
        )

        self.entities = EntityRegistry()
        self.pathfinder = pathfinder
        self.hazard_updater = hazard_updater
        self.last_fog_diffs: dict[int | str, set[tuple[int, int]]] = {}
        self._last_fog_signatures: dict[int | str, tuple[Any, ...]] = {}

        # Обратная совместимость: если карту передали сразу в конструктор
        if tile_map is not None:
            self.register_map('default', tile_map, set_active=True)
            self.map_ready = True
            self.spawn_ready = True
        elif auto_initialize:
            self.initialize_world()

    # ------------------------------------------------------------------ #
    #  Multi-Map Management & Lifecycle (build_map, first_build_map, first_spawn)
    # ------------------------------------------------------------------ #

    @property
    def map(self) -> TileMap:
        """Active TileMap instance (preserves backward compatibility with ``world.map``)."""
        if self.active_map_name not in self.maps:
            raise RuntimeError(
                f'Active map {self.active_map_name!r} is not built yet. '
                'Call initialize_world() or pass tile_map to TileWorld().'
            )
        return self.maps[self.active_map_name]

    @map.setter
    def map(self, value: TileMap) -> None:
        """Allow direct assignment ``world.map = ...`` for legacy demos."""
        self.register_map(self.active_map_name, value, set_active=True)
        self.map_ready = True

    def register_map(self, name: str, tile_map: TileMap, *, set_active: bool = False) -> TileMap:
        """Attach an existing ``TileMap`` under ``name``."""
        self.maps[name] = tile_map
        if set_active or len(self.maps) == 1:
            self.active_map_name = name
        return tile_map

    def build_map(
        self,
        name: str,
        rows: int,
        cols: int,
        *,
        set_active: bool = False,
        **map_kwargs: Any,
    ) -> TileMap:
        """Create, register, and return a new ``TileMap`` by ``name``."""
        tmap = TileMap(rows, cols, **map_kwargs)
        return self.register_map(name, tmap, set_active=set_active)

    def get_map(self, name: str | None = None) -> TileMap:
        """Retrieve a registered map by name, or the currently active map if ``None``."""
        target = name or self.active_map_name
        if target not in self.maps:
            raise KeyError(f'TileMap {target!r} not found in world.maps')
        return self.maps[target]

    def set_active_map(self, name: str) -> TileMap:
        """Switch active map by name and invalidate fog cache."""
        if name not in self.maps:
            raise KeyError(f'Cannot switch to unknown map {name!r}')
        self.active_map_name = name
        self._last_fog_signatures.clear()
        self.last_fog_diffs.clear()
        self.emit(MapChangedEvent(map_name=name))
        self.flush_events()
        return self.maps[name]

    def resize_map(
        self,
        rows: int,
        cols: int,
        *,
        map_name: str | None = None,
        respawn: bool = True,
    ) -> TileMap:
        """Пересоздать указанную (или активную) карту с новым размером, сохранив все слои и tileset."""
        target_name = map_name or self.active_map_name
        old_map = self.get_map(target_name)

        # 1. Клонируем карту с сохранением слоёв, правил и ассетов
        new_map = old_map.clone_with_size(rows, cols)
        is_active = (target_name == self.active_map_name)
        self.register_map(target_name, new_map, set_active=is_active)

        # 2. Если ресайзили активную карту — сбрасываем кэш тумана войны
        if is_active:
            self._last_fog_signatures.clear()
            self.last_fog_diffs.clear()

        # 3. Опционально перезапускаем спавн сущностей (если карта сбрасывается целиком)
        if respawn:
            self.spawn_ready = False
            for ent in list(self.entities):
                self.despawn(ent.entity_id)
            if self.selection is not None:
                self.selection.clear()
            self.first_spawn()
            self.spawn_ready = True

        self.emit(MapChangedEvent(map_name=target_name))
        self.flush_events()
        return new_map

    def initialize_world(self, *, rebuild: bool = False) -> None:
        """Run ``first_build_map()`` and ``first_spawn()`` respecting readiness flags."""
        if rebuild:
            self.map_ready = False
            self.spawn_ready = False
            self.entities.clear()
            self._last_fog_signatures.clear()
            self.last_fog_diffs.clear()
            if self.selection is not None:
                self.selection.clear()

        if not self.map_ready:
            self.first_build_map()
            if self.maps:
                self.map_ready = True

        if self.map_ready and not self.spawn_ready:
            self.first_spawn()
            self.spawn_ready = True

    def first_build_map(self) -> None:
        """Override in subclasses to construct initial map(s) via ``self.build_map(...)``."""

    def first_spawn(self) -> None:
        """Override in subclasses to populate initial entities via ``self.spawn(...)``."""

    # ------------------------------------------------------------------ #
    #  Entity Lifecycle & Simulation Step
    # ------------------------------------------------------------------ #

    def spawn(self, entity: Any) -> Any:
        """Register an entity in the world and return it."""
        self.entities.add(entity)
        return entity

    def despawn(self, entity_id: str) -> None:
        """Remove an entity from selection (if enabled) and unregister it from the world."""
        if self.selection is not None:
            self.selection.remove(entity_id)
        self.entities.remove(entity_id)

    def tick(self, dt: float) -> None:
        """Advance world simulation only after map and initial spawn are ready."""
        if not (self.map_ready and self.spawn_ready):
            return
        super().tick(dt)

    def _update_team_fog(self) -> None:
        """Recompute per-team Fog of War only when unit cells or vision radii change."""
        if not self.maps or not getattr(self.map, 'fog_enabled', False):
            return

        tmap = self.map
        sources_by_team: dict[int | str, list[tuple[int, int, int]]] = {
            tid: list() for tid in tmap.fog_layers.keys()
        }
        sig_by_team: dict[int | str, list[tuple[str, int, int, int]]] = {
            tid: list() for tid in tmap.fog_layers.keys()
        }

        for entity in self.entities:
            if getattr(entity, 'destroyed', False) or getattr(entity, 'is_effect', False):
                continue
            radius = int(getattr(entity, 'vision_radius', 0))
            if not (radius > 0):
                continue
            team_key = getattr(entity, 'team_id', 0) or getattr(entity, 'team', 0)
            if not team_key or team_key == 'neutral':
                continue
            r, c = entity.cell
            sources_by_team.setdefault(team_key, list()).append((r, c, radius))
            sig_by_team.setdefault(team_key, list()).append((entity.entity_id, r, c, radius))

        next_sigs: dict[int | str, tuple[Any, ...]] = {}
        diffs: dict[int | str, set[tuple[int, int]]] = {}

        for team_key, sources in sources_by_team.items():
            cur_sig = tuple(sorted(sig_by_team.get(team_key, list())))
            next_sigs[team_key] = cur_sig
            if self._last_fog_signatures.get(team_key) == cur_sig:
                continue
            changed, _ = tmap.update_fog(sources, team=team_key)
            diffs[team_key] = changed

        self._last_fog_signatures = next_sigs
        self.last_fog_diffs = diffs

    def update(self, dt: float) -> None:
        """Advance hazards, update entities, sync spatial index, prune dead, and update fog."""
        if self.hazard_updater is not None:
            self.hazard_updater(self.map, dt, self)

        for entity in list(self.entities):
            if not getattr(entity, 'destroyed', False):
                updater = getattr(entity, 'update', None)
                if callable(updater):
                    updater(dt, self)

        self.entities.sync_spatial_index()

        dead_ids = [
            entity.entity_id
            for entity in self.entities
            if getattr(entity, 'destroyed', False)
        ]
        for eid in dead_ids:
            self.despawn(eid)

        self._update_team_fog()


    def on_reset(self) -> None:
        """Override in subclasses to reset custom world accumulators or state."""

    def reset_world(self, *, clear_layers: Iterable[str] = ()) -> None:
        """Reset entities, optional visual layers, fog cache, and re-run first_spawn()."""
        for ent in list(self.entities):
            self.despawn(ent.entity_id)

        if self.selection is not None:
            self.selection.clear()

        self._last_fog_signatures.clear()
        self.last_fog_diffs.clear()

        for layer_name in clear_layers:
            if self.maps and layer_name in self.map.visual_layers:
                self.map.clear_layer(layer_name)

        self.on_reset()
        self.spawn_ready = False
        self.first_spawn()
        self.spawn_ready = True


    def load_world_bundle(
        self,
        spec: dict[str, Any],
        *,
        clear_existing: bool = True,
        set_active: bool = True,
    ) -> Any:
        """Развернуть загруженный через AssetManager словарь `.world` в TileMap и сущности."""
        from game_engine.worlds.tile.tile_object import TileGameObject

        wcfg = spec.get('world', spec)
        map_id = str(wcfg.get('id') or wcfg.get('name') or 'world_map')
        rows = int(wcfg.get('rows', 10))
        cols = int(wcfg.get('cols', 10))
        fog_enabled = bool(wcfg.get('fog_enabled', False))
        hazards_enabled = bool(wcfg.get('hazards_enabled', False))
        default_move_cost = wcfg.get('default_move_cost', 1.0)

        tmap = self.build_map(
            map_id,
            rows=rows,
            cols=cols,
            fog_enabled=fog_enabled,
            hazards_enabled=hazards_enabled,
            default_move_cost=default_move_cost,
            set_active=set_active,
        )

        if clear_existing:
            self.clear_objects()

        tilesets_map = wcfg.get('tilesets')
        if not isinstance(tilesets_map, dict):
            tilesets_map = {}

        # Если передан одиночный тайлсет без привязки к слоям — запоминаем как дефолтный
        fallback_ts = next(iter(tilesets_map.values()), None) if len(tilesets_map) == 1 else None

        layers_cfg = wcfg.get('layers')
        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                lname = str(layer_name)
                z_idx = int(lcfg.get('z_index', 0))
                default_val = lcfg.get('default', 0)
                visible = bool(lcfg.get('visible', True))
                blocks_move = bool(lcfg.get('blocks_move', False))
                blocks_vision = bool(lcfg.get('blocks_vision', False))
                move_costs = lcfg.get('move_costs')

                if hasattr(tmap, 'add_visual_layer'):
                    tmap.add_visual_layer(
                        lname,
                        z_index=z_idx,
                        default=default_val,
                        visible=visible,
                        blocks_move=blocks_move,
                        blocks_vision=blocks_vision,
                        move_costs=move_costs,
                    )
                else:
                    tmap.add_layer(
                        lname,
                        z_index=z_idx,
                        default=default_val,
                        visible=visible,
                        blocks_move=blocks_move,
                        blocks_vision=blocks_vision,
                        move_costs=move_costs,
                    )

                # Подключаем тайлы слоя из указанного в слое тайлсета или единственного доступного
                ts_ref = lcfg.get('tileset')
                ts_spec = tilesets_map.get(str(ts_ref)) if ts_ref is not None else fallback_ts
                if isinstance(ts_spec, dict) and hasattr(tmap, 'set_layer_tileset'):
                    layer_tiles = ts_spec.get('layers', {}).get(lname)
                    if isinstance(layer_tiles, dict):
                        tmap.set_layer_tileset(
                            lname,
                            {int(tid): val for tid, val in layer_tiles.items()},
                        )

                # Заполняем 2D-матрицу клеток (grid / data)
                grid = lcfg.get('grid') if 'grid' in lcfg else lcfg.get('data')
                if isinstance(grid, list):
                    for r, row_vals in enumerate(grid):
                        if r >= rows or not isinstance(row_vals, (list, tuple)):
                            continue
                        for c, val in enumerate(row_vals):
                            if c >= cols:
                                continue
                            if hasattr(tmap, 'set_tile'):
                                tmap.set_tile(lname, r, c, val)
                            else:
                                tmap.set_cell(lname, r, c, val)

        # Спавн стартовых объектов мира
        objects_cfg = wcfg.get('objects')
        if isinstance(objects_cfg, list):
            for idx, ocfg in enumerate(objects_cfg):
                if not isinstance(ocfg, dict):
                    continue
                eid = str(ocfg.get('id') or ocfg.get('entity_id') or f'obj_{idx}')
                kind = str(ocfg.get('kind') or 'entity')
                team = str(ocfg.get('team') or 'neutral')
                row = float(ocfg.get('row', 0))
                col = float(ocfg.get('col', 0))

                obj = TileGameObject(
                    entity_id=eid,
                    kind=kind,
                    team=team,
                    row=row,
                    col=col,
                    layer=str(ocfg.get('layer', '')),
                    blocks_cell=bool(ocfg.get('blocks_cell', False)),
                    vision_radius=int(ocfg.get('vision_radius', 0)),
                    scale=float(ocfg.get('scale', 1.0)),
                    assets=dict(ocfg.get('assets')) if isinstance(ocfg.get('assets'), dict) else {},
                    initial_state=str(ocfg.get('initial_state') or ocfg.get('state') or 'idle'),
                )
                self.spawn(obj)

        return tmap

