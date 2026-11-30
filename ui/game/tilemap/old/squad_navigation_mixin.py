from __future__ import annotations

from collections import deque
from typing import Callable, Iterable

from game_engine.worlds import TileGameObject
from game_engine.worlds.tile_game_object import DIRTY_VISUAL


class SquadNavigationMixin:
    """Multi-unit squad selection, group movement, speed sync, and automatic path replanning."""

    def _init_squad_nav(
        self,
        *,
        path_algo: str = 'astar',
        path_diagonal: bool = True,
        allow_unexplored: bool = True,
        show_visited: bool = False,
        auto_replan: bool = True,
        squad_speed_mode: str = 'individual',  # 'individual' | 'slowest'
    ) -> None:
        self._selected_ids: list[str] = []
        self._unit_goals: dict[str, tuple[int, int]] = {}
        self._saved_speeds: dict[str, float] = {}
        self._route_cells: set[tuple[int, int]] = set()
        self._visited_cells: set[tuple[int, int]] = set()

        self._path_algo: str = str(path_algo)
        self._path_diagonal: bool = bool(path_diagonal)
        self._allow_unexplored: bool = bool(allow_unexplored)
        self._show_visited: bool = bool(show_visited)
        self.auto_replan: bool = bool(auto_replan)
        self.squad_speed_mode: str = str(squad_speed_mode)

    # ------------------------------------------------------------------ #
    #  Navigation Settings (auto-replan on change)
    # ------------------------------------------------------------------ #

    @property
    def path_algo(self) -> str:
        return self._path_algo

    @path_algo.setter
    def path_algo(self, value: str) -> None:
        self._path_algo = str(value)
        if self.auto_replan:
            self.replan_selected()

    @property
    def path_diagonal(self) -> bool:
        return self._path_diagonal

    @path_diagonal.setter
    def path_diagonal(self, value: bool) -> None:
        self._path_diagonal = bool(value)
        if self.auto_replan:
            self.replan_selected()

    @property
    def allow_unexplored(self) -> bool:
        return self._allow_unexplored

    @allow_unexplored.setter
    def allow_unexplored(self, value: bool) -> None:
        self._allow_unexplored = bool(value)
        if self.auto_replan:
            self.replan_selected()

    @property
    def show_visited(self) -> bool:
        return self._show_visited

    @show_visited.setter
    def show_visited(self, value: bool) -> None:
        self._show_visited = bool(value)
        if not self._show_visited:
            self.set_visited_preview(())
        elif self.auto_replan:
            self.replan_selected()

    # ------------------------------------------------------------------ #
    #  Single & Multi-Unit Selection
    # ------------------------------------------------------------------ #

    @property
    def selected_entity_ids(self) -> tuple[str, ...]:
        return tuple(self._selected_ids)

    @property
    def selected_entity_id(self) -> str | None:
        return self._selected_ids[0] if self._selected_ids else None

    @property
    def selected_objects(self) -> list[TileGameObject]:
        res: list[TileGameObject] = []
        for eid in list(self._selected_ids):
            obj = self._tile_map.get_object(eid)
            if obj is not None:
                res.append(obj)
            else:
                self._selected_ids.remove(eid)
        return res

    @property
    def selected_object(self) -> TileGameObject | None:
        objs = self.selected_objects
        return objs[0] if objs else None

    def is_selected(self, obj: TileGameObject) -> bool:
        return obj.entity_id in self._selected_ids

    def select_object(
        self,
        obj_or_id: TileGameObject | str | None,
        *,
        additive: bool = False,
        visited: Iterable[tuple[int, int]] = (),
    ) -> bool:
        """Select a single unit or toggle/add an ally unit into the active squad."""
        if obj_or_id is None:
            self.clear_selection()
            return True

        obj = self._tile_map.get_object(obj_or_id) if isinstance(obj_or_id, str) else obj_or_id
        if obj is None or not getattr(obj, 'selectable', True):
            return False

        if additive and self._selected_ids:
            if obj.team != self._active_team:
                return self.select_object(obj, additive=False, visited=visited)
            current = self.selected_objects
            if any(u.team != self._active_team for u in current):
                return self.select_object(obj, additive=False, visited=visited)

            if obj.entity_id in self._selected_ids:
                self._selected_ids.remove(obj.entity_id)
                self._restore_unit_speed(obj.entity_id)
                self._unit_goals.pop(obj.entity_id, None)
            else:
                self._selected_ids.append(obj.entity_id)
            obj._dirty_mask |= DIRTY_VISUAL
        else:
            for prev in self.selected_objects:
                if prev is not obj:
                    prev._dirty_mask |= DIRTY_VISUAL
            self._selected_ids = [obj.entity_id]
            obj._dirty_mask |= DIRTY_VISUAL

        self.set_visited_preview(visited)
        self._sync_selected_route()
        return True

    def select_objects(self, objs: Iterable[TileGameObject], *, team_only: bool = True) -> list[TileGameObject]:
        """Select multiple units at once (filtering to `active_team` by default)."""
        valid: list[TileGameObject] = []
        for obj in objs:
            if obj is None or not getattr(obj, 'selectable', True):
                continue
            if team_only and obj.team != self._active_team:
                continue
            valid.append(obj)

        for prev in self.selected_objects:
            prev._dirty_mask |= DIRTY_VISUAL

        self._selected_ids = [u.entity_id for u in valid]
        for u in valid:
            u._dirty_mask |= DIRTY_VISUAL

        self._visited_cells.clear()
        self._sync_selected_route()
        return valid

    def select_in_box(
        self,
        objs: Iterable[TileGameObject],
        *,
        additive: bool = False,
    ) -> list[TileGameObject]:
        """Warcraft-style box selection: selects all allies in rect, or 1 enemy if no allies."""
        selectable = [o for o in objs if getattr(o, 'selectable', True)]
        if not selectable:
            if not additive:
                self.clear_selection()
            return []

        allies = [o for o in selectable if o.team == self._active_team]
        if allies:
            if additive:
                merged = list(self.selected_objects)
                for a in allies:
                    if a not in merged and a.team == self._active_team:
                        merged.append(a)
                return self.select_objects(merged, team_only=True)
            return self.select_objects(allies, team_only=True)

        if not additive:
            self.select_object(selectable[0], additive=False)
            return [selectable[0]]
        return self.selected_objects

    def clear_selection(self) -> None:
        for prev in self.selected_objects:
            prev._dirty_mask |= DIRTY_VISUAL
        self._selected_ids.clear()
        self._visited_cells.clear()
        self._sync_selected_route()

    def set_visited_preview(self, visited: Iterable[tuple[int, int]]) -> None:
        old_vis = self._visited_cells
        new_vis = {(int(r), int(c)) for r, c in visited}
        self._visited_cells = new_vis
        changed = old_vis ^ new_vis
        if changed:
            self.notify_cells_changed(changed)

    def _sync_selected_route(self) -> None:
        new_route: set[tuple[int, int]] = set()
        for obj in self.selected_objects:
            if getattr(obj, 'show_route', True) and getattr(obj, '_path', None):
                cur = obj.cell
                for r, c in obj._path:
                    cell = (int(round(r)), int(round(c)))
                    if cell != cur:
                        new_route.add(cell)

        changed = self._route_cells ^ new_route
        self._route_cells = new_route
        if changed:
            self.notify_cells_changed(changed)

    # ------------------------------------------------------------------ #
    #  Squad Movement, Formation Targets & Auto-Replanning
    # ------------------------------------------------------------------ #

    def _restore_unit_speed(self, eid: str) -> None:
        base_spd = self._saved_speeds.pop(eid, None)
        if base_spd is not None:
            obj = self._tile_map.get_object(eid)
            if obj is not None:
                obj.speed = base_spd

    def _pick_squad_destinations(
        self,
        goal: tuple[int, int],
        units: list[TileGameObject],
    ) -> dict[str, tuple[int, int]]:
        """Spread squad units onto nearest passable cells around `goal` without stacking."""
        raw_r, raw_c = goal
        gr, gc = int(raw_r), int(raw_c)
        if len(units) == 1:
            first_unit = next(iter(units))
            return {first_unit.entity_id: (gr, gc)}
        
        unit_set = set(units)
        reserved_by_others: set[tuple[int, int]] = {
            cell
            for obj in self._tile_map.objects.values()
            if obj not in unit_set and getattr(obj, 'blocks_cell', False)
            for cell in (getattr(obj, 'occupied_cells', None) or [obj.cell])
        }

        chosen: list[tuple[int, int]] = []
        queue = deque([(gr, gc)])
        seen = {(gr, gc)}

        while queue and len(chosen) < len(units):
            r, c = queue.popleft()
            if (r, c) not in reserved_by_others and self._tile_map.is_passable(r, c, ignore_objects=True):
                chosen.append((r, c))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    nr, nc = r + dr, c + dc
                    if (nr, nc) not in seen and self._tile_map.in_bounds(nr, nc):
                        seen.add((nr, nc))
                        queue.append((nr, nc))

        while len(chosen) < len(units):
            chosen.append((gr, gc))

        # Назначаем каждому юниту ближайшую свободную клетку из выбранных (чтобы маршруты не перекрещивались)
        remaining = list(chosen)
        assignments: dict[str, tuple[int, int]] = {}
        for u in units:
            ur, uc = u.cell
            best_idx = 0
            best_dist = float('inf')
            for i, (tr, tc) in enumerate(remaining):
                d = (tr - ur) ** 2 + (tc - uc) ** 2
                if d < best_dist:
                    best_dist = d
                    best_idx = i
            assignments[u.entity_id] = remaining.pop(best_idx)

        return assignments

    def move_selected_to(
        self,
        goal: tuple[int, int],
        *,
        on_arrive: Callable[[TileGameObject], None] | None = None,
    ) -> bool:
        """Send all selected ally mobile units to `goal` with spread formation."""
        units = [
            u for u in self.selected_objects
            if u.team == self._active_team and getattr(u, 'group_selectable', True)
        ]
        if not units:
            return False

        raw_r, raw_c = goal
        goal_cell = (int(raw_r), int(raw_c))
        targets = self._pick_squad_destinations(goal_cell, units)

        if self.squad_speed_mode == 'slowest' and len(units) > 1:
            for u in units:
                if u.entity_id not in self._saved_speeds:
                    self._saved_speeds[u.entity_id] = float(u.speed)
            min_speed = min(self._saved_speeds[u.entity_id] for u in units)
            for u in units:
                u.speed = min_speed
        else:
            for u in units:
                self._restore_unit_speed(u.entity_id)

        any_moved = False
        first_visited: list[tuple[int, int]] = []

        for idx, u in enumerate(units):
            dest = targets.get(u.entity_id, goal_cell)

            u.path_algo = self._path_algo
            u.path_diagonal = self._path_diagonal
            u.allow_unexplored = self._allow_unexplored
            u.use_fog_for_path = self._fog_enabled
            u.auto_replan = self.auto_replan

            res = self._tile_map.find_path(
                u.cell,
                dest,
                algo=self._path_algo,
                diagonal=self._path_diagonal,
                team=self._active_team if self._fog_enabled else None,
                allow_unexplored=self._allow_unexplored,
                track_visited=(idx == 0 and self._show_visited),
            )
            if idx == 0 and self._show_visited and getattr(res, 'visited', None):
                first_visited = list(res.visited)

            if res.found and res.path:
                self._unit_goals[u.entity_id] = dest
                waypoints = list(res.path)
                if len(waypoints) > 1 and (round(waypoints[0][0]), round(waypoints[0][1])) == u.cell:
                    waypoints.pop(0)

                def _make_arrive_cb(unit_obj: TileGameObject):
                    def _cb(_obj):
                        self._unit_goals.pop(unit_obj.entity_id, None)
                        self._restore_unit_speed(unit_obj.entity_id)
                        self._sync_selected_route()
                        if callable(on_arrive):
                            on_arrive(unit_obj)
                    return _cb

                u.move_along(waypoints, on_arrive=_make_arrive_cb(u), goal_cell=dest)
                any_moved = True

        self.set_visited_preview(first_visited if self._show_visited else ())
        self._sync_selected_route()
        return any_moved


    def replan_selected(self) -> None:
        """Recompute active routes for all selected units that currently have a goal."""
        units = [u for u in self.selected_objects if u.entity_id in self._unit_goals]
        if not units:
            return

        all_visited: set[tuple[int, int]] = set()
        for u in units:
            dest = self._unit_goals.get(u.entity_id)
            if dest is None or u.cell == dest:
                self._unit_goals.pop(u.entity_id, None)
                self._restore_unit_speed(u.entity_id)
                continue

            res = self._tile_map.find_path(
                u.cell,
                dest,
                algo=self._path_algo,
                diagonal=self._path_diagonal,
                team=u.team if self._fog_enabled else None,
                allow_unexplored=self._allow_unexplored,
                track_visited=self._show_visited,
            )
            if res.found and res.path:
                if self._show_visited:
                    all_visited.update(res.visited)
                waypoints = list(res.path)
                if len(waypoints) > 1 and (round(waypoints[0][0]), round(waypoints[0][1])) == u.cell:
                    waypoints.pop(0)
                u.move_along(waypoints, on_arrive=getattr(u, '_on_arrive', None))
            else:
                self._unit_goals.pop(u.entity_id, None)
                self._restore_unit_speed(u.entity_id)
                u.stop()

        self.set_visited_preview(all_visited if self._show_visited else ())
        self._sync_selected_route()

    def _check_blocked_active_routes(self) -> None:
        if not self.auto_replan or not self._unit_goals:
            return
        for u in self.selected_objects:
            if u.entity_id in self._unit_goals and getattr(u, '_path', None):
                if any(not self._tile_map.is_passable(round(pr), round(pc)) for pr, pc in u._path):
                    self.replan_selected()
                    return
