from __future__ import annotations

from typing import Iterable


class SelectionManager:
    """Tracks currently selected entity IDs and saved control groups (e.g., slots 1..9)."""

    def __init__(self) -> None:
        """Initialize an empty selection set and control group storage."""
        self._selected: set[str] = set()
        self.primary_id: str | None = None
        self._groups: dict[int | str, set[str]] = {}

    @property
    def selected_ids(self) -> frozenset[str]:
        """Immutable snapshot of currently selected entity IDs."""
        return frozenset(self._selected)

    @property
    def count(self) -> int:
        """Number of currently selected entities."""
        return len(self._selected)

    def is_selected(self, entity_id: str) -> bool:
        """Return ``True`` if ``entity_id`` is currently selected."""
        return entity_id in self._selected

    def select_one(self, entity_id: str) -> None:
        """Replace current selection with a single entity."""
        self._selected = {entity_id}
        self.primary_id = entity_id

    def select_many(
        self, entity_ids: Iterable[str], additive: bool = False
    ) -> None:
        """Select multiple entities, optionally appending to existing selection."""
        ids = list(entity_ids)
        if not additive:
            self._selected.clear()
        self._selected.update(ids)
        if ids:
            if not additive or self.primary_id is None:
                self.primary_id = ids[0]
        elif not self._selected:
            self.primary_id = None

    def toggle(self, entity_id: str) -> None:
        """Toggle selection membership of ``entity_id``."""
        if entity_id in self._selected:
            self._selected.remove(entity_id)
            if self.primary_id == entity_id:
                self.primary_id = next(iter(self._selected), None)
        else:
            self._selected.add(entity_id)
            if self.primary_id is None:
                self.primary_id = entity_id

    def remove(self, entity_id: str) -> None:
        """Remove ``entity_id`` from active selection and all saved control groups."""
        if entity_id in self._selected:
            self._selected.remove(entity_id)
            if self.primary_id == entity_id:
                self.primary_id = next(iter(self._selected), None)
        for group in self._groups.values():
            group.discard(entity_id)

    def clear(self) -> None:
        """Clear active selection (preserves saved control groups)."""
        self._selected.clear()
        self.primary_id = None

    # ------------------------------------------------------------------ #
    #  Saved Control Groups (e.g. Ctrl+1..9 -> assign, 1..9 -> recall)
    # ------------------------------------------------------------------ #

    def assign_group(
        self,
        slot: int | str,
        entity_ids: Iterable[str] | None = None,
        *,
        additive: bool = False,
    ) -> frozenset[str]:
        """Save ``entity_ids`` (or current selection if ``None``) into control group ``slot``."""
        source = set(self._selected if entity_ids is None else entity_ids)
        if additive and slot in self._groups:
            self._groups[slot].update(source)
        else:
            self._groups[slot] = source
        return frozenset(self._groups[slot])

    def get_group(self, slot: int | str) -> frozenset[str]:
        """Return immutable snapshot of entity IDs stored in control group ``slot``."""
        return frozenset(self._groups.get(slot, ()))

    def recall_group(self, slot: int | str, *, additive: bool = False) -> frozenset[str]:
        """Load control group ``slot`` into active selection."""
        group_ids = self._groups.get(slot, ())
        self.select_many(group_ids, additive=additive)
        return self.selected_ids

    def clear_groups(self) -> None:
        """Remove all saved control groups."""
        self._groups.clear()

__all__ = [
    "SelectionManager",
]
