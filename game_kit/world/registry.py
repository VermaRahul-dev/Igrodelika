from __future__ import annotations

from typing import Any, Iterator


class EntityRegistry:
    """Stores world entities and maintains a multi-cell spatial index for fast lookups."""

    def __init__(self) -> None:
        """Initialize empty ID and multi-cell spatial lookup tables."""
        self._by_id: dict[str, Any] = {}
        self._cell_index: dict[tuple[int, int], list[Any]] = {}
        self._tracked_cells: dict[str, tuple[tuple[int, int], ...]] = {}

    def __len__(self) -> int:
        """Return total number of registered entities."""
        return len(self._by_id)

    def __iter__(self) -> Iterator[Any]:
        """Iterate over all registered entities."""
        return iter(self._by_id.values())

    def get(self, entity_id: str) -> Any | None:
        """Retrieve an entity by its unique identifier."""
        return self._by_id.get(entity_id)

    @staticmethod
    def _matches_map(obj: Any, map_name: str | None) -> bool:
        if not map_name:
            return True
        obj_map = getattr(obj, 'map_name', '')
        return not obj_map or obj_map == map_name

    @staticmethod
    def _resolve_cells(entity: Any) -> tuple[tuple[int, int], ...]:
        """Extract all grid cells occupied by ``entity`` (returns empty tuple for non-grid entities)."""
        occupied = getattr(entity, 'occupied_cells', None)
        if occupied is not None:
            return tuple(occupied)
        row = getattr(entity, 'row', None)
        col = getattr(entity, 'col', None)
        if row is not None and col is not None:
            return ((int(round(row)), int(round(col))),)
        return ()

    def _insert_into_cells(self, entity: Any, cells: tuple[tuple[int, int], ...]) -> None:
        for cell in cells:
            self._cell_index.setdefault(cell, list()).append(entity)

    def _remove_from_cells(self, entity: Any, cells: tuple[tuple[int, int], ...]) -> None:
        for cell in cells:
            bucket = self._cell_index.get(cell)
            if bucket is not None:
                if entity in bucket:
                    bucket.remove(entity)
                if not bucket:
                    del self._cell_index[cell]

    def add(self, entity: Any) -> None:
        """Register an entity and index it across all cells it occupies."""
        eid = entity.entity_id
        if eid in self._by_id:
            self.remove(eid)

        self._by_id[eid] = entity
        cells = self._resolve_cells(entity)
        if cells:
            self._tracked_cells[eid] = cells
            self._insert_into_cells(entity, cells)

    def remove(self, entity_id: str) -> Any | None:
        """Unregister an entity and remove it from all spatial index buckets."""
        entity = self._by_id.pop(entity_id, None)
        if entity is None:
            return None

        old_cells = self._tracked_cells.pop(entity_id, None)
        if old_cells:
            self._remove_from_cells(entity, old_cells)
        return entity

    def sync_spatial_index(self) -> None:
        """Re-index entities whose occupied cells changed since the last simulation tick."""
        for eid, entity in self._by_id.items():
            new_cells = self._resolve_cells(entity)
            old_cells = self._tracked_cells.get(eid)
            if new_cells != old_cells:
                if old_cells:
                    self._remove_from_cells(entity, old_cells)
                if new_cells:
                    self._tracked_cells[eid] = new_cells
                    self._insert_into_cells(entity, new_cells)
                else:
                    self._tracked_cells.pop(eid, None)

    def at_cell(self, row: int, col: int, *, map_name: str | None = None) -> list[Any]:
        """Return a shallow list of entities occupying ``(row, col)``."""
        bucket = self._cell_index.get((row, col), ())
        if not map_name:
            return list(bucket)
        return [obj for obj in bucket if self._matches_map(obj, map_name)]

    def is_cell_blocked(
        self,
        row: int,
        col: int,
        *,
        domain: str | None = None,
        ignore_entity_id: str | None = None,
        map_name: str | None = None,
    ) -> bool:
        """Return ``True`` if a blocking entity occupies ``(row, col)`` in ``domain``."""
        for obj in self._cell_index.get((row, col), ()):
            if obj.entity_id == ignore_entity_id:
                continue
            if not self._matches_map(obj, map_name):
                continue
            if not getattr(obj, 'is_blocking', False):
                continue
            if domain is not None and getattr(obj, 'movement_domain', 'ground') != domain:
                continue
            return True
        return False

    def query_rect(
        self,
        r_min: int,
        c_min: int,
        r_max: int,
        c_max: int,
        *,
        map_name: str | None = None,
    ) -> list[Any]:
        """Return unique entities within the inclusive grid rectangle for frustum culling."""
        seen: set[str] = set()
        result: list[Any] = list()
        for r in range(r_min, r_max + 1):
            for c in range(c_min, c_max + 1):
                bucket = self._cell_index.get((r, c))
                if not bucket:
                    continue
                for obj in bucket:
                    if not self._matches_map(obj, map_name):
                        continue
                    eid = obj.entity_id
                    if eid not in seen:
                        seen.add(eid)
                        result.append(obj)
        return result

    def clear(self) -> None:
        """Remove all entities and reset all spatial indices."""
        self._by_id.clear()
        self._cell_index.clear()
        self._tracked_cells.clear()

__all__ = [
    "EntityRegistry",
]
