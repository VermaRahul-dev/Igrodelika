from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Iterable
import math
import numpy as np
from math_kit import Collider2D, collide_circle_aabb, collide_polygons_sat

from game_engine.protocols import WorldEvent
from game_engine.world import World
from game_engine.worlds.tile.tile_map import TileMap
from game_engine.worlds.tile.tile_navigation_mixin import TileNavigationMixin
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_selection_mixin import TileSelectionMixin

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
        pathfinder: WorldPathfinder | None = None,
        hazard_updater: Callable[[Any, float, TileWorld], None] | None = None,
        **world_kwargs: Any,
    ) -> None:
        """Initialize a TileWorld with an optional pre-built map or declarative lifecycle."""
        super().__init__(**world_kwargs)

        self.maps: dict[str, TileMap] = {}
        self.active_map_name: str = 'default'

        self.pathfinder = pathfinder
        self.hazard_updater = hazard_updater
        self.last_fog_diffs: dict[int | str, set[tuple[int, int]]] = {}
        self._last_fog_signatures: dict[int | str, tuple[Any, ...]] = {}

        if tile_map is not None:
            self.register_map('default', tile_map, set_active=True)


    # ------------------------------------------------------------------ #
    #  Declarative Lifecycle (_build_environment, _create_entity_from_spec, clear)
    # ------------------------------------------------------------------ #

    def _build_environment(self, cfg: dict[str, Any]) -> None:
        """Build one or multiple TileMaps, visual layers, and tilesets from ``cfg``."""
        if not cfg:
            return

        maps_bucket = cfg.get('maps')
        if isinstance(maps_bucket, dict) and maps_bucket:
            first_map_id: str | None = None
            collected_objects: list[Any] = list(cfg.get('objects') or [])

            for m_key, m_cfg in maps_bucket.items():
                if not isinstance(m_cfg, dict):
                    continue
                mid = str(m_key)
                if first_map_id is None:
                    first_map_id = mid
                self._build_single_map(mid, m_cfg)

                for obj in m_cfg.get('objects') or ():
                    if isinstance(obj, dict):
                        obj_copy = dict(obj)
                        obj_copy.setdefault('map', mid)
                        collected_objects.append(obj_copy)

            if collected_objects:
                cfg['objects'] = collected_objects

            target_active = str(cfg.get('active_map') or first_map_id or 'default')
            if target_active in self.maps:
                self.set_active_map(target_active)
            return

        map_id = str(cfg.get('id') or cfg.get('name') or 'default')
        self._build_single_map(map_id, cfg)
        self.set_active_map(map_id)

    def _build_single_map(self, map_id: str, cfg: dict[str, Any]) -> TileMap:
        """Build and populate a single TileMap instance from a normalized map spec."""
        rows = int(cfg.get('rows', 10))
        cols = int(cfg.get('cols', 10))
        fog_enabled = bool(cfg.get('fog_enabled', False))
        hazards_enabled = bool(cfg.get('hazards_enabled', False))
        default_move_cost = cfg.get('default_move_cost', 1.0)

        tmap = self.build_map(
            map_id,
            rows=rows,
            cols=cols,
            fog_enabled=fog_enabled,
            hazards_enabled=hazards_enabled,
            default_move_cost=default_move_cost,
            set_active=False,
        )

        # Сохраняем словарь тайлсетов бандла на карте
        tilesets_map = cfg.get('tilesets')
        if isinstance(tilesets_map, dict):
            tmap.tilesets = dict(tilesets_map)

        default_ts_name = cfg.get('default_tileset')
        if default_ts_name is None and len(tmap.tilesets) == 1:
            default_ts_name = next(iter(tmap.tilesets.keys()))

        # Регистрируем визуальные слои и заполняем начальные матрицы данных
        layers_cfg = cfg.get('layers')
        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                lname = str(layer_name)
                tmap.add_visual_layer(
                    lname,
                    z_index=int(lcfg.get('z_index', 0)),
                    default=lcfg.get('default', 0),
                    visible=bool(lcfg.get('visible', True)),
                    blocks_move=bool(lcfg.get('blocks_move', False)),
                    blocks_vision=bool(lcfg.get('blocks_vision', False)),
                    move_costs=lcfg.get('move_costs'),
                    domain=str(lcfg.get('domain', 'ground')),
                )

                grid = lcfg.get('grid') if 'grid' in lcfg else lcfg.get('data')
                if isinstance(grid, list):
                    for r, row_vals in enumerate(grid):
                        if r >= rows or not isinstance(row_vals, (list, tuple)):
                            continue
                        for c, val in enumerate(row_vals):
                            if c >= cols:
                                continue
                            tmap.set_tile(lname, r, c, val)

        # Применяем основной тайлсет ко всем слоям карты
        if default_ts_name is not None and str(default_ts_name) in tmap.tilesets:
            tmap.set_tileset(str(default_ts_name))

        # Точечно переопределяем тайлсеты для слоёв с явным полем 'tileset'
        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                ts_ref = lcfg.get('tileset')
                if ts_ref is not None and str(ts_ref) in tmap.tilesets:
                    ts_spec = tmap.tilesets[str(ts_ref)]
                    layer_tiles = ts_spec.get('layers', {}).get(str(layer_name))
                    if isinstance(layer_tiles, dict):
                        tmap.set_layer_tileset(
                            str(layer_name),
                            {int(tid): val for tid, val in layer_tiles.items()},
                        )

        return tmap


    

    def _create_entity_from_spec(self, spec: dict[str, Any], index: int) -> TileGameObject:
        """Instantiate a ``TileGameObject`` from a manifest object entry and apply world defaults."""
        cfg = dict(spec)
        if 'id' not in cfg and 'entity_id' not in cfg:
            cfg['entity_id'] = f'obj_{index}'
        if 'team' not in cfg:
            cfg['team'] = 'neutral'
        if 'map_name' not in cfg and 'map' not in cfg:
            cfg['map_name'] = self.active_map_name

        # Support legacy 'asset' shorthand and 3-component 'tint'
        if 'assets' not in cfg and isinstance(cfg.get('asset'), str):
            cfg['assets'] = {'idle': cfg['asset'].strip('\'"')}
        if 'tint_color' not in cfg and 'tint' in cfg:
            raw_tint = cfg['tint']
            if isinstance(raw_tint, (list, tuple)) and len(raw_tint) == 3:
                cfg['tint_color'] = (*raw_tint, 1.0)
            else:
                cfg['tint_color'] = raw_tint

        tile_size = getattr(self.maps.get(self.active_map_name), 'tile_size', 1.0)
        obj = TileGameObject.from_spec(cfg, tile_size=tile_size)

        if obj.team and hasattr(self.teams, 'get_team_id'):
            obj.team_id = self.teams.get_team_id(obj.team)

        return obj


    def clear(
        self,
        *,
        maps: bool = True,
        entities: bool = True,
        clear_layers: Iterable[str] = (),
        queues: bool = True,
        reset_time: bool = True,
    ) -> None:
        """Reset world state, fog cache, maps, or selected visual layers."""
        super().clear(entities=entities, queues=queues, reset_time=reset_time)

        self._last_fog_signatures.clear()
        self.last_fog_diffs.clear()

        if maps:
            self.maps.clear()
            self.active_map_name = 'default'

        elif self.active_map_name in self.maps:
            active_map = self.maps[self.active_map_name]
            for layer_name in clear_layers:
                if layer_name in active_map.visual_layers:
                    active_map.clear_layer(layer_name)

    # ------------------------------------------------------------------ #
    #  Multi-Map Management
    # ------------------------------------------------------------------ #

    @property
    def map(self) -> TileMap:
        """Active TileMap instance (preserves backward compatibility with ``world.map``)."""
        if self.active_map_name not in self.maps:
            raise RuntimeError(
                f'Active map {self.active_map_name!r} is not built yet. '
                'Call build() or pass tile_map to TileWorld().'
            )
        return self.maps[self.active_map_name]

    @map.setter
    def map(self, value: TileMap) -> None:
        """Allow direct assignment ``world.map = ...``."""
        self.register_map(self.active_map_name, value, set_active=True)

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
        self.emit_event(MapChangedEvent(map_name=name))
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

        new_map = old_map.clone_with_size(rows, cols)
        is_active = target_name == self.active_map_name
        self.register_map(target_name, new_map, set_active=is_active)

        if is_active:
            self._last_fog_signatures.clear()
            self.last_fog_diffs.clear()

        if respawn:
            self.clear_entities()
            self.spawn(self.metadata.get('objects'))

        self.emit_event(MapChangedEvent(map_name=target_name))
        self.flush_events()
        return new_map

    # ------------------------------------------------------------------ #
    #  Simulation Step & Fog of War
    # ------------------------------------------------------------------ #

    def _update_team_fog(self) -> None:
        """Recompute per-team Fog of War only when unit cells or vision radii change."""
        if not self.maps or not getattr(self.map, 'fog_enabled', False):
            return

        tmap = self.map
        sources_by_team: dict[int | str, list[tuple[int, int, int]]] = {
            tid: [] for tid in tmap.fog_layers.keys()
        }
        sig_by_team: dict[int | str, list[tuple[str, int, int, int]]] = {
            tid: [] for tid in tmap.fog_layers.keys()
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
            sources_by_team.setdefault(team_key, []).append((r, c, radius))
            sig_by_team.setdefault(team_key, []).append((entity.entity_id, r, c, radius))

        next_sigs: dict[int | str, tuple[Any, ...]] = {}
        diffs: dict[int | str, set[tuple[int, int]]] = {}

        for team_key, sources in sources_by_team.items():
            cur_sig = tuple(sorted(sig_by_team.get(team_key, [])))
            next_sigs[team_key] = cur_sig
            if self._last_fog_signatures.get(team_key) == cur_sig:
                continue
            changed, _ = tmap.update_fog(sources, team=team_key)
            diffs[team_key] = changed

        self._last_fog_signatures = next_sigs
        self.last_fog_diffs = diffs

    def update_world(self, dt: float) -> None:
        """Advance hazards, update entities, sync spatial index, and update fog."""
        if not self.maps:
            return

        if self.hazard_updater is not None:
            self.hazard_updater(self.map, dt, self)

        for entity in list(self.entities):
            if not getattr(entity, 'destroyed', False):
                updater = getattr(entity, 'update', None)
                if callable(updater):
                    updater(dt, self)

        self.entities.sync_spatial_index()
        self._update_team_fog()

    def _resolve_environment_collisions(self) -> None:
        """Collide dynamic 2D bodies against impassable cells of their TileMap."""
        if not self.maps:
            return

        for entity in self.entities:
            if getattr(entity, 'destroyed', False):
                continue
            rb = getattr(entity, 'rigid_body', None)
            col = getattr(entity, 'collider', None)
            if rb is None or not isinstance(col, Collider2D):
                continue

            map_key = getattr(entity, 'map_name', '') or self.active_map_name
            tmap = self.maps.get(map_key)
            if tmap is None:
                continue

            ts = getattr(entity, 'tile_size', 1.0) or 1.0
            half_ts = 0.5 * ts
            cx, cy = col.world_center(entity.transform)
            radius = col.bounding_radius(entity.transform)

            c_min = max(0, int(math.floor((cx - radius) / ts)))
            c_max = min(tmap.cols - 1, int(math.floor((cx + radius) / ts)))
            r_min = max(0, int(math.floor((cy - radius) / ts)))
            r_max = min(tmap.rows - 1, int(math.floor((cy + radius) / ts)))

            domain = getattr(entity, 'movement_domain', 'ground')
            restitution = float(entity.props.get('restitution', 0.0)) if hasattr(entity, 'props') else 0.0

            for r in range(r_min, r_max + 1):
                for c in range(c_min, c_max + 1):
                    if tmap.is_passable(r, c, domain=domain):
                        continue

                    tile_cx = c * ts
                    tile_cy = r * ts
                    min_x, min_y = tile_cx - half_ts, tile_cy - half_ts
                    max_x, max_y = tile_cx + half_ts, tile_cy + half_ts

                    if col.shape == 'circle':
                        hit, nx, ny, pen = collide_circle_aabb(cx, cy, radius, min_x, min_y, max_x, max_y)
                    else:
                        tile_poly = np.array(
                            [[min_x, min_y], [max_x, min_y], [max_x, max_y], [min_x, max_y]],
                            dtype=np.float32,
                        )
                        hit = collide_polygons_sat(col.get_world_polygon(entity.transform), tile_poly)
                        if hit:
                            dx, dy = cx - tile_cx, cy - tile_cy
                            dist = math.hypot(dx, dy)
                            if dist > 1e-6:
                                nx, ny = dx / dist, dy / dist
                            else:
                                nx, ny = 0.0, 1.0
                            pen = max(0.0, (radius + half_ts) - dist)
                        else:
                            nx, ny, pen = 0.0, 0.0, 0.0

                    if not hit:
                        continue

                    if not col.is_trigger and pen > 0.0:
                        entity.transform.tx += nx * pen
                        entity.transform.ty += ny * pen
                        cx += nx * pen
                        cy += ny * pen
                        rb.reflect_velocity(nx, ny, restitution=restitution)

                    self._dispatch_collision(
                        entity,
                        None,
                        (nx, ny, 0.0),
                        pen,
                        bool(col.is_trigger),
                        cell=(r, c),
                    )

    #-------------------------------------------------------------------------

 