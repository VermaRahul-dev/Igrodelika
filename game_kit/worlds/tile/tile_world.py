from __future__ import annotations

from dataclasses import dataclass
import math
from typing import TYPE_CHECKING, Any, Callable, Iterable

import numpy as np

from game_kit.world import World
from game_kit.world.protocols import WorldEvent
from game_kit.worlds.tile.map.tile_map import TileMap
from game_kit.worlds.tile.map.tile_navigation_mixin import TileNavigationMixin
from game_kit.worlds.tile.tile_selection_mixin import TileSelectionMixin
from math_kit import Collider2D, collide_circle_aabb, collide_polygons_sat

if TYPE_CHECKING:
    from game_kit.worlds.tile.pathfinding.world_adapter import WorldPathfinder


@dataclass(frozen=True, kw_only=True)
class MapChangedEvent(WorldEvent):
    """Событие смены активной карты или её размеров (виджет сам перестроит камеру и кэш)."""
    map_name: str = ""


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
        super().__init__(**world_kwargs)

        self.maps: dict[str, TileMap] = {}
        self.active_map_name: str = "default"

        self.pathfinder = pathfinder
        self.hazard_updater = hazard_updater
        self.last_fog_diffs: dict[int | str, set[tuple[int, int]]] = {}
        self._last_fog_signatures: dict[int | str, tuple[Any, ...]] = {}

        if tile_map is not None:
            self.register_map("default", tile_map, set_active=True)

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
            self.active_map_name = "default"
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
        """Active TileMap instance (preserves backward compatibility with `world.map`)."""
        if self.active_map_name not in self.maps:
            raise RuntimeError(
                f"Active map {self.active_map_name!r} is not built yet. "
                "Call TileWorldBuilder.build(world, ...) or pass tile_map to TileWorld()."
            )
        return self.maps[self.active_map_name]

    @map.setter
    def map(self, value: TileMap) -> None:
        self.register_map(self.active_map_name, value, set_active=True)

    def register_map(self, name: str, tile_map: TileMap, *, set_active: bool = False) -> TileMap:
        """Attach an existing `TileMap` under `name`."""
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
        """Create, register, and return a new `TileMap` by `name`."""
        tmap = TileMap(rows, cols, **map_kwargs)
        return self.register_map(name, tmap, set_active=set_active)

    def get_map(self, name: str | None = None) -> TileMap:
        """Retrieve a registered map by name, or the currently active map if `None`."""
        target = name or self.active_map_name
        if target not in self.maps:
            raise KeyError(f"TileMap {target!r} not found in world.maps")
        return self.maps[target]

    def set_active_map(self, name: str) -> TileMap:
        """Switch active map by name and invalidate fog cache."""
        if name not in self.maps:
            raise KeyError(f"Cannot switch to unknown map {name!r}")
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
            self.respawn()

        self.emit_event(MapChangedEvent(map_name=target_name))
        self.flush_events()
        return new_map

    # ------------------------------------------------------------------ #
    #  Simulation Step & Fog of War
    # ------------------------------------------------------------------ #

    def _update_team_fog(self) -> None:
        """Recompute per-team Fog of War only when unit cells or vision radii change."""
        if not self.maps or not getattr(self.map, "fog_enabled", False):
            return

        tmap = self.map
        sources_by_team: dict[int | str, list[tuple[int, int, int]]] = {
            tid: [] for tid in tmap.fog_layers.keys()
        }
        sig_by_team: dict[int | str, list[tuple[str, int, int, int]]] = {
            tid: [] for tid in tmap.fog_layers.keys()
        }

        for entity in self.entities:
            if getattr(entity, "destroyed", False) or getattr(entity, "is_effect", False):
                continue
            radius = int(getattr(entity, "vision_radius", 0))
            if not (radius > 0):
                continue
            team_key = getattr(entity, "team_id", 0) or getattr(entity, "team", 0)
            if not team_key or team_key == "neutral":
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
            if not getattr(entity, "destroyed", False):
                updater = getattr(entity, "update", None)
                if callable(updater):
                    updater(dt, self)

        self.entities.sync_spatial_index()
        self._update_team_fog()

    def _resolve_environment_collisions(self) -> None:
        """Collide dynamic 2D bodies against impassable cells of their TileMap."""
        if not self.maps:
            return

        for entity in self.entities:
            if getattr(entity, "destroyed", False):
                continue
            rb = getattr(entity, "rigid_body", None)
            col = getattr(entity, "collider", None)
            if rb is None or not isinstance(col, Collider2D):
                continue

            map_key = getattr(entity, "map_name", "") or self.active_map_name
            tmap = self.maps.get(map_key)
            if tmap is None:
                continue

            ts = getattr(entity, "tile_size", 1.0) or 1.0
            half_ts = 0.5 * ts
            cx, cy = col.world_center(entity.transform)
            radius = col.bounding_radius(entity.transform)

            c_min = max(0, int(math.floor((cx - radius) / ts)))
            c_max = min(tmap.cols - 1, int(math.floor((cx + radius) / ts)))
            r_min = max(0, int(math.floor((cy - radius) / ts)))
            r_max = min(tmap.rows - 1, int(math.floor((cy + radius) / ts)))

            domain = getattr(entity, "movement_domain", "ground")
            restitution = (
                float(entity.props.get("restitution", 0.0)) if hasattr(entity, "props") else 0.0
            )

            for r in range(r_min, r_max + 1):
                for c in range(c_min, c_max + 1):
                    if tmap.is_passable(r, c, domain=domain):
                        continue

                    tile_cx = c * ts
                    tile_cy = r * ts
                    min_x, min_y = tile_cx - half_ts, tile_cy - half_ts
                    max_x, max_y = tile_cx + half_ts, tile_cy + half_ts

                    if col.shape == "circle":
                        hit, nx, ny, pen = collide_circle_aabb(
                            cx, cy, radius, min_x, min_y, max_x, max_y
                        )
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
