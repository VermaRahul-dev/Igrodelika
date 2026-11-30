from __future__ import annotations

from typing import Iterable


class SelectionManager:
    """Tracks currently selected entity IDs for single-click and box selection."""

    def __init__(self) -> None:
        """Initialize an empty selection set."""
        self._selected: set[str] = set()
        self.primary_id: str | None = None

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
        self.primary_id = ids if ids else next(iter(self._selected), None)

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
        """Remove ``entity_id`` from selection if present."""
        if entity_id in self._selected:
            self._selected.remove(entity_id)
            if self.primary_id == entity_id:
                self.primary_id = next(iter(self._selected), None)

    def clear(self) -> None:
        """Clear all selected entities."""
        self._selected.clear()
        self.primary_id = None
