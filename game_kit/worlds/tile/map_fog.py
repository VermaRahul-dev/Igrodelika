from __future__ import annotations

from typing import Iterable

import numpy as np


class TileMapFogMixin:
    """Миксин 3-состояний тумана войны и трассировки линии обзора (Bresenham LOS)."""

    FOG_UNEXPLORED: int = 0
    FOG_EXPLORED: int = 1
    FOG_VISIBLE: int = 2

    _rows: int
    _cols: int
    fog_enabled: bool
    fog_layers: dict[int | str, np.ndarray]

    def _ensure_fog_layer(self, team: int | str = 1) -> np.ndarray:
        """Return the fog array for ``team``, allocating a fresh unexplored grid if needed."""
        self.fog_enabled = True
        arr = self.fog_layers.get(team)
        if arr is None:
            arr = np.zeros((self._rows, self._cols), dtype=np.uint8)
            self.fog_layers[team] = arr
        return arr

    def get_fog(self, row: int, col: int, *, team: int | str = 1) -> int:
        """Return fog state for ``team`` at ``(row, col)``: 0=UNEXPLORED, 1=EXPLORED, 2=VISIBLE."""
        if not self.fog_enabled or not self.in_bounds(row, col):  # type: ignore[attr-defined]
            return self.FOG_VISIBLE
        arr = self.fog_layers.get(team)
        if arr is None:
            return self.FOG_UNEXPLORED
        return int(arr[row, col])

    def _has_line_of_sight(self, r0: int, c0: int, r1: int, c1: int) -> bool:
        """Bresenham raycast from ``(r0, c0)`` to ``(r1, c1)``; target cell itself is visible."""
        dr = abs(r1 - r0)
        dc = abs(c1 - c0)
        sr = 1 if r0 < r1 else -1
        sc = 1 if c0 < c1 else -1
        err = dr - dc
        cr, cc = r0, c0

        while (cr, cc) != (r1, c1):
            if (cr, cc) != (r0, c0) and self.get_bit('vision_block', cr, cc):  # type: ignore[attr-defined]
                return False
            e2 = 2 * err
            if e2 > -dc:
                err -= dc
                cr += sr
            if e2 < dr:
                err += dr
                cc += sc
        return True

    def update_fog(
        self,
        sources: Iterable[tuple[int, int, int]],
        *,
        team: int | str = 1,
    ) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
        """Recompute 3-state fog for ``team`` from ``(row, col, radius)`` sources.

        Returns ``(changed_cells, newly_discovered_blockers)``.
        """
        fog = self._ensure_fog_layer(team)
        prev_fog = fog.copy()

        # Demote currently VISIBLE cells to EXPLORED before casting new vision rays
        fog[fog == self.FOG_VISIBLE] = self.FOG_EXPLORED

        newly_revealed_walls: set[tuple[int, int]] = set()

        for sr, sc, radius in sources:
            if not self.in_bounds(sr, sc) or radius < 0:  # type: ignore[attr-defined]
                continue
            r_sq = radius * radius
            r_min = max(0, sr - radius)
            r_max = min(self._rows - 1, sr + radius)
            c_min = max(0, sc - radius)
            c_max = min(self._cols - 1, sc + radius)

            for r in range(r_min, r_max + 1):
                dr = r - sr
                dr_sq = dr * dr
                for c in range(c_min, c_max + 1):
                    dc = c - sc
                    if dr_sq + dc * dc > r_sq:
                        continue
                    if fog[r, c] == self.FOG_VISIBLE:
                        continue
                    if self._has_line_of_sight(sr, sc, r, c):
                        was_unexplored = prev_fog[r, c] == self.FOG_UNEXPLORED
                        fog[r, c] = self.FOG_VISIBLE
                        if was_unexplored and self.get_bit('vision_block', r, c):  # type: ignore[attr-defined]
                            newly_revealed_walls.add((r, c))

        diff_r, diff_c = np.nonzero(fog != prev_fog)
        changed = {(int(r), int(c)) for r, c in zip(diff_r, diff_c)}
        return changed, newly_revealed_walls
