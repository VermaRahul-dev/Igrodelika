from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from game_engine.worlds.tile.pathfinding.path_finder import (
    GridPathfinderA,
    PathfindingGridA,
    PathResult,
)

if TYPE_CHECKING:
    from game_engine.registry import EntityRegistry


class WorldGridView:
    """Combines static TileMap terrain costs with dynamic EntityRegistry blockers."""

    def __init__(
        self,
        tile_map: PathfindingGridA,
        entities: EntityRegistry,
        *,
        domain: str = 'ground',
        ignore_entity_id: str | None = None,
        respect_entities: bool = True,
        map_name: str = '',
    ) -> None:
        """Bind a tile map and entity registry for a single pathfinding query."""
        self._map = tile_map
        self._entities = entities
        self._domain = str(domain)
        self._ignore_id = ignore_entity_id
        self._respect_entities = respect_entities
        self._map_name = str(map_name)

    @property
    def rows(self) -> int:
        """Total number of grid rows."""
        return self._map.rows

    @property
    def cols(self) -> int:
        """Total number of grid columns."""
        return self._map.cols

    def get_move_cost(self, row: int, col: int) -> float:
        """Return terrain traversal cost for ``domain``, or ``math.inf`` if blocked."""
        base_cost = float(self._map.get_move_cost(row, col, domain=self._domain))
        if math.isinf(base_cost) or base_cost <= 0.0:
            return math.inf

        if self._respect_entities:
            if self._map_name and hasattr(self._entities, 'at_cell'):
                for ent in self._entities.at_cell(row, col):
                    if getattr(ent, 'destroyed', False) or getattr(ent, 'is_effect', False):
                        continue
                    if self._ignore_id is not None and ent.entity_id == self._ignore_id:
                        continue
                    ent_map = getattr(ent, 'map_name', '')
                    if ent_map and ent_map != self._map_name:
                        continue
                    if getattr(ent, 'blocks_cell', False):
                        return math.inf
            elif self._entities.is_cell_blocked(
                row,
                col,
                domain=self._domain,
                ignore_entity_id=self._ignore_id,
            ):
                return math.inf

        return base_cost




class WorldPathfinder:
    """High-level pathfinding facade attached to ``TileWorld``."""

    def __init__(
        self,
        map_or_world: Any,
        entities: EntityRegistry,
        default_solver: GridPathfinderA,
    ) -> None:
        """Initialize with a TileMap, a TileWorld (tracks active map), or a map getter."""
        self._source = map_or_world
        self._entities = entities
        self.solver = default_solver

    def _resolve_map(self, override_map: PathfindingGridA | None = None) -> PathfindingGridA:
        if override_map is not None:
            return override_map
        if callable(self._source):
            return self._source()
        if hasattr(self._source, 'map'):
            return self._source.map
        return self._source

    def _resolve_map_name(self) -> str:
        if callable(self._source):
            return ''
        return str(getattr(self._source, 'active_map_name', ''))

    def find_path(
        self,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        domain: str = 'ground',
        solver: GridPathfinderA | None = None,
        fog: Any = None,
        ignore_entity_id: str | None = None,
        respect_entities: bool = True,
        min_step_cost: float = 1.0,
        tile_map: PathfindingGridA | None = None,
    ) -> PathResult:
        """Compute a ``PathResult`` from ``start`` to ``goal`` considering map and entities."""
        active_solver = solver or self.solver
        active_map = self._resolve_map(tile_map)
        grid_view = WorldGridView(
            active_map,
            self._entities,
            domain=domain,
            ignore_entity_id=ignore_entity_id,
            respect_entities=respect_entities,
            map_name=self._resolve_map_name(),
        )
        return active_solver.find_path(
            grid_view,
            start,
            goal,
            fog=fog,
            min_step_cost=min_step_cost,
        )
