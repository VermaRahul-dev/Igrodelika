from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING, Any, Callable

from game_engine.worlds.tile.pathfinding.path_finder import GridPathfinderA, PathResult

if TYPE_CHECKING:
    from game_engine.worlds.tile.pathfinding.world_adapter import WorldPathfinder


class TileNavigationMixin:
    """Подсистема навигации, поиска пути и группового движения отрядов для TileWorld."""

    pathfinder: WorldPathfinder | None
    map: Any
    entities: Any
    active_map_name: str

    def query_path(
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
    ) -> PathResult:
        """Compute a full ``PathResult`` considering map terrain, domain, and blocking entities."""
        if self.pathfinder is None:
            return PathResult()
        return self.pathfinder.find_path(
            start,
            goal,
            domain=domain,
            solver=solver,
            fog=fog,
            ignore_entity_id=ignore_entity_id,
            respect_entities=respect_entities,
            min_step_cost=min_step_cost,
            tile_map=self.map,
        )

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
    ) -> list[tuple[int, int]]:
        """Convenience wrapper returning only the ordered coordinate list."""
        return self.query_path(
            start,
            goal,
            domain=domain,
            solver=solver,
            fog=fog,
            ignore_entity_id=ignore_entity_id,
            respect_entities=respect_entities,
        ).path

    def allocate_group_targets(
        self,
        target: tuple[int, int],
        count: int,
        *,
        domain: str = 'ground',
        fog: Any = None,
        ignore_ids: set[str] | None = None,
    ) -> list[tuple[int, int]]:
        """Find ``count`` nearest passable, unreserved cells around ``target`` via BFS."""
        if not (count > 0):
            return list()

        tmap = self.map
        active_map = getattr(self, 'active_map_name', '')
        tr, tc = target
        picked: list[tuple[int, int]] = list()
        visited: set[tuple[int, int]] = {(tr, tc)}
        queue = deque([(tr, tc)])

        while queue and len(picked) != count:
            r, c = queue.popleft()
            if tmap.in_bounds(r, c):
                is_unexplored = (
                    fog is not None
                    and int(fog[r, c]) == getattr(tmap, 'FOG_UNEXPLORED', 0)
                )
                passable = is_unexplored or tmap.is_passable(r, c, domain=domain)
                occupied = any(
                    o.entity_id not in (ignore_ids or set())
                    and (not getattr(o, 'map_name', '') or o.map_name == active_map)
                    and not getattr(o, 'is_moving', False)
                    and not getattr(o, 'is_effect', False)
                    for o in self.entities.at_cell(r, c)
                )
                if passable and not occupied:
                    picked.append((r, c))

            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    nxt = (r + dr, c + dc)
                    if nxt not in visited and tmap.in_bounds(*nxt):
                        visited.add(nxt)
                        queue.append(nxt)

        return picked

    def move_units_to(
        self,
        units: list[Any],
        target: tuple[int, int],
        *,
        fog: Any = None,
        sync_speed: bool = False,
        on_arrive: Callable[[Any], None] | None = None,
    ) -> tuple[int, set[tuple[int, int]]]:
        """Command a squad of units to move toward ``target`` with automatic goal spreading."""
        if not units:
            return 0, set()

        first_unit, *_ = units
        primary_domain = getattr(first_unit, 'movement_domain', 'ground')
        unit_ids = {u.entity_id for u in units}

        goals = self.allocate_group_targets(
            target,
            len(units),
            domain=primary_domain,
            fog=fog,
            ignore_ids=unit_ids,
        )

        squad_speed = min(u.speed for u in units) if sync_speed else None
        all_visited: set[tuple[int, int]] = set()
        moved = 0

        for unit, dest in zip(units, goals):
            res = self.query_path(
                unit.cell,
                dest,
                domain=getattr(unit, 'movement_domain', 'ground'),
                fog=fog,
                ignore_entity_id=unit.entity_id,
            )
            if res.visited:
                all_visited.update(res.visited)
            if not res.found:
                continue
            if squad_speed is not None:
                unit.speed = squad_speed
            unit.move_along(res.path, goal_cell=dest, on_arrive=on_arrive)
            moved += 1

        return moved, all_visited
