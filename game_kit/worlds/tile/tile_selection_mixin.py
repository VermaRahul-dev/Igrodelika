from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from game_kit.world.selection import SelectionManager


class TileSelectionMixin:
    """Опциональная подсистема выделения сущностей (отключается при selection_enabled=False)."""

    selection: SelectionManager | None
    entities: Any
    active_map_name: str

    def _is_entity_on_active_map(self, obj: Any) -> bool:
        obj_map = getattr(obj, 'map_name', '')
        return not obj_map or obj_map == getattr(self, 'active_map_name', '')

    def select_at_point(
        self,
        row: float,
        col: float,
        *,
        team_id: int | None = None,
        clear_if_empty: bool = False,
    ) -> str | None:
        """Select the top-most ``selectable`` entity at ``(row, col)``."""
        if self.selection is None:
            return None

        cr, cc = int(row), int(col)
        candidates = self.entities.query_rect(cr - 1, cc - 1, cr + 1, cc + 1)
        for obj in reversed(candidates):
            if getattr(obj, 'is_effect', False) or getattr(obj, 'destroyed', False):
                continue
            if not self._is_entity_on_active_map(obj):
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
        if self.selection is None:
            return list()

        min_r = min(r0, r1)
        max_r = max(r0, r1)
        min_c = min(c0, c1)
        max_c = max(c0, c1)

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
            if not self._is_entity_on_active_map(obj):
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
    
    def move_selected_to(
        self,
        target: tuple[int, int],
        *,
        team_id: int | None = None,
        fog: Any = None,
        sync_speed: bool = False,
        on_arrive: Callable[[Any], None] | None = None,
    ) -> tuple[int, set[tuple[int, int]]]:
        """Command all currently selected entities to move toward ``target``."""
        if self.selection is None:
            return 0, set()

        units: list[Any] = list()
        for eid in self.selection.selected_ids:
            ent = self.entities.get(eid)
            if ent is None or getattr(ent, 'destroyed', False):
                continue
            if not self._is_entity_on_active_map(ent):
                continue
            if team_id is not None and getattr(ent, 'team_id', 0) != team_id:
                continue
            units.append(ent)

        if not units:
            return 0, set()

        return self.move_units_to(  # type: ignore[attr-defined]
            units,
            target,
            fog=fog,
            sync_speed=sync_speed,
            on_arrive=on_arrive,
        )
