from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

from game_engine.world import World
from game_engine.worlds.tile.pathfinding.path_finder import GridPathfinderA, PathResult
from game_engine.registry import EntityRegistry
from collections import deque

if TYPE_CHECKING:
    from game_engine.worlds.tile.pathfinding.world_adapter import WorldPathfinder


class TileWorld(World):
    """2D grid-based simulation world for RTS, RPG, TD, and tycoon games."""

    def __init__(
        self,
        tile_map: Any,
        *,
        team_count: int = 2,
        pathfinder: WorldPathfinder | None = None,
        hazard_updater: Callable[[Any, float, TileWorld], None] | None = None,
    ) -> None:
        """Bind a 2D tile map and optional pathfinding and hazard subsystems."""
        super().__init__(team_count=team_count)
        self.map = tile_map
        self.entities = EntityRegistry()
        self.pathfinder = pathfinder
        self.hazard_updater = hazard_updater
        self.last_fog_diffs: dict[int | str, set[tuple[int, int]]] = {}

    def spawn(self, entity: Any) -> Any:
        """Register an entity in the world and return it."""
        self.entities.add(entity)
        return entity

    def despawn(self, entity_id: str) -> None:
        """Remove an entity from selection and unregister it from the world."""
        self.selection.remove(entity_id)
        self.entities.remove(entity_id)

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

        tr, tc = target
        picked: list[tuple[int, int]] = list()
        visited: set[tuple[int, int]] = {(tr, tc)}
        queue = deque([(tr, tc)])

        while queue and len(picked) != count:
            r, c = queue.popleft()
            if self.map.in_bounds(r, c):
                is_unexplored = (
                    fog is not None
                    and int(fog[r, c]) == getattr(self.map, 'FOG_UNEXPLORED', 0)
                )
                passable = is_unexplored or self.map.is_passable(r, c, domain=domain)
                occupied = any(
                    o.entity_id not in (ignore_ids or set())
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
                    if nxt not in visited and self.map.in_bounds(*nxt):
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

    def select_at_point(
        self,
        row: float,
        col: float,
        *,
        team_id: int | None = None,
        clear_if_empty: bool = False,
    ) -> str | None:
        """Select the top-most ``selectable`` entity at ``(row, col)``."""
        cr, cc = int(row), int(col)
        candidates = self.entities.query_rect(cr - 1, cc - 1, cr + 1, cc + 1)
        for obj in reversed(candidates):
            if getattr(obj, 'is_effect', False) or getattr(obj, 'destroyed', False):
                continue
            if not getattr(obj, 'selectable', True):
                continue
            if team_id is not None and getattr(obj, 'team_id', 0) != team_id:
                continue
            if not (abs(obj.row - cr) > 0.65 or abs(obj.col - cc) > 0.65):
                self.selection.select_one(obj.entity_id)
                return obj.entity_id

        if clear_if_empty:
            self.selection.clear()
        return None

    def move_selected_to(
        self,
        target: tuple[int, int],
        *,
        team_id: int | None = None,
        fog: Any = None,
        sync_speed: bool = False,
        on_arrive: Callable[[Any], None] | None = None,
    ) -> Any:
        """Command all currently selected entities to move toward ``target``."""
        units: list[Any] = list()
        for eid in self.selection.selected_ids:
            ent = self.entities.get(eid)
            if ent is None or getattr(ent, 'destroyed', False):
                continue
            if team_id is not None and getattr(ent, 'team_id', 0) != team_id:
                continue
            units.append(ent)

        if not units:
            return 0, set()

        return self.move_units_to(
            units,
            target,
            fog=fog,
            sync_speed=sync_speed,
            on_arrive=on_arrive,
        )



    def select_in_world_rect(
        self,
        r0: float,
        c0: float,
        r1: float,
        c1: float,
        *,
        team_id: int | None = 1,
        additive: bool = False,
    ) -> list[str]:
        """Select ``group_selectable`` entities within a world-space bounding box."""
        min_r, max_r = min(r0, r1), max(r0, r1)
        min_c, max_c = min(c0, c1), max(c0, c1)

        candidates = self.entities.query_rect(
            int(min_r) - 1,
            int(min_c) - 1,
            int(max_r) + 1,
            int(max_c) + 1,
        )
        matched_ids: list[str] = list()
        for obj in candidates:
            if getattr(obj, 'is_effect', False) or getattr(obj, 'destroyed', False):
                continue
            if not getattr(obj, 'selectable', True):
                continue
            if not getattr(obj, 'group_selectable', True):
                continue
            if team_id is not None and getattr(obj, 'team_id', 0) != team_id:
                continue
            if min_r <= obj.row <= max_r and min_c <= obj.col <= max_c:
                matched_ids.append(obj.entity_id)

        self.selection.select_many(matched_ids, additive=additive)
        return matched_ids

    def _update_team_fog(self) -> None:
        """Recompute per-team Fog of War only when unit cells or vision radii change."""
        if not getattr(self.map, 'fog_enabled', False):
            return

        sources_by_team: dict[int | str, list[tuple[int, int, int]]] = {
            tid: list() for tid in self.map.fog_layers.keys()
        }
        sig_by_team: dict[int | str, list[tuple[str, int, int, int]]] = {
            tid: list() for tid in self.map.fog_layers.keys()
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

        prev_sigs = getattr(self, '_last_fog_signatures', {})
        next_sigs: dict[int | str, tuple[Any, ...]] = {}
        diffs: dict[int | str, set[tuple[int, int]]] = {}

        for team_key, sources in sources_by_team.items():
            cur_sig = tuple(sorted(sig_by_team.get(team_key, list())))
            next_sigs[team_key] = cur_sig
            if prev_sigs.get(team_key) == cur_sig:
                continue
            changed, _ = self.map.update_fog(sources, team=team_key)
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
