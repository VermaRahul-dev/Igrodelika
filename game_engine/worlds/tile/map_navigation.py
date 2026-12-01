from __future__ import annotations

import math
from typing import Any

import numpy as np


class TileMapNavigationMixin:
    """Миксин битовых масок, доменов передвижения, высот и проверок проходимости."""

    _rows: int
    _cols: int
    _packed_cols: int
    bit_layers: dict[str, np.ndarray]
    move_cost_layers: dict[str, np.ndarray]
    data_layers: dict[str, np.ndarray]

    # ------------------------------------------------------------------ #
    #  Bit-Packed Layers (collision, air_collision, ramps, vision_block)
    # ------------------------------------------------------------------ #

    def add_bit_layer(self, name: str, *, default: bool = False) -> np.ndarray:
        """Create a bit-packed boolean layer storing 8 cells per ``uint8`` byte."""
        fill_val = 0xFF if default else 0x00
        arr = np.full((self._rows, self._packed_cols), fill_val, dtype=np.uint8)
        self.bit_layers[name] = arr
        return arr

    def get_bit(self, name: str, row: int, col: int) -> bool:
        """Read a single boolean flag from a bit-packed layer."""
        byte_idx = col >> 3
        bit_mask = 1 << (col & 7)
        return bool(self.bit_layers[name][row, byte_idx] & bit_mask)

    def set_bit(self, name: str, row: int, col: int, value: bool) -> None:
        """Set or clear a single boolean flag in a bit-packed layer."""
        byte_idx = col >> 3
        bit_mask = np.uint8(1 << (col & 7))
        arr = self.bit_layers[name]
        if value:
            arr[row, byte_idx] |= bit_mask
        else:
            arr[row, byte_idx] &= np.uint8(~bit_mask)

    def set_rect_bits(
        self,
        name: str,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
        value: bool,
    ) -> None:
        """Set or clear an inclusive rectangle in a bit-packed layer."""
        bounds = self.clamp_rect(r0, c0, r1, c1)  # type: ignore[attr-defined]
        if bounds is None:
            return
        min_r, min_c, max_r, max_c = bounds
        arr = self.bit_layers[name]

        first_byte = min_c >> 3
        last_byte = max_c >> 3

        if first_byte == last_byte:
            mask = np.uint8(((0xFF << (min_c & 7)) & 0xFF) & (0xFF >> (7 - (max_c & 7))))
            if value:
                arr[min_r : max_r + 1, first_byte] |= mask
            else:
                arr[min_r : max_r + 1, first_byte] &= np.uint8(~mask)
            return

        start_mask = np.uint8((0xFF << (min_c & 7)) & 0xFF)
        end_mask = np.uint8(0xFF >> (7 - (max_c & 7)))

        if value:
            arr[min_r : max_r + 1, first_byte] |= start_mask
            if last_byte - first_byte > 1:
                arr[min_r : max_r + 1, first_byte + 1 : last_byte] = 0xFF
            arr[min_r : max_r + 1, last_byte] |= end_mask
        else:
            arr[min_r : max_r + 1, first_byte] &= np.uint8(~start_mask)
            if last_byte - first_byte > 1:
                arr[min_r : max_r + 1, first_byte + 1 : last_byte] = 0x00
            arr[min_r : max_r + 1, last_byte] &= np.uint8(~end_mask)

    def unpack_bit_rect(
        self,
        name: str,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
    ) -> np.ndarray:
        """Unpack an inclusive rectangle from a bit layer into a boolean ``(H, W)`` array."""
        bounds = self.clamp_rect(r0, c0, r1, c1)  # type: ignore[attr-defined]
        if bounds is None:
            return np.zeros((0, 0), dtype=bool)
        min_r, min_c, max_r, max_c = bounds
        first_byte = min_c >> 3
        last_byte = max_c >> 3

        packed_slice = self.bit_layers[name][min_r : max_r + 1, first_byte : last_byte + 1]
        unpacked = np.unpackbits(packed_slice, axis=1, bitorder='little')
        offset = min_c & 7
        width = max_c - min_c + 1
        return unpacked[:, offset : offset + width].astype(bool)

    # ------------------------------------------------------------------ #
    #  Navigation, Sight Queries & Elevation Cliffs
    # ------------------------------------------------------------------ #

    def add_movement_domain(
        self,
        domain: str,
        *,
        default_cost: float = 1.0,
    ) -> np.ndarray:
        """Register a traversal cost matrix for a movement domain."""
        arr = np.full((self._rows, self._cols), float(default_cost), dtype=np.float32)
        self.move_cost_layers[domain] = arr
        return arr

    def get_move_cost(
        self,
        row: int,
        col: int,
        *,
        domain: str = 'ground',
    ) -> float:
        """Return terrain traversal cost for ``domain`` at ``(row, col)``, or ``math.inf``."""
        if not (0 <= row < self._rows and 0 <= col < self._cols):
            return math.inf
        if domain == 'ground' and self.get_bit('collision', row, col):
            return math.inf
        if domain == 'air' and self.get_bit('air_collision', row, col):
            return math.inf

        grid = self.move_cost_layers.get(domain)
        if grid is None:
            return math.inf
        cost = float(grid[row, col])
        return math.inf if cost <= 0.0 else cost

    def is_passable(self, row: int, col: int, *, domain: str = 'ground') -> bool:
        """Return ``True`` if ``(row, col)`` can be traversed in ``domain``."""
        return not math.isinf(self.get_move_cost(row, col, domain=domain))

    def blocks_sight(self, row: int, col: int) -> bool:
        """Return ``True`` if ``(row, col)`` obstructs line of sight."""
        if not self.in_bounds(row, col):  # type: ignore[attr-defined]
            return True
        return self.get_bit('vision_block', row, col)

    def set_move_cost_rect(
        self,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
        cost: float,
        *,
        domain: str = 'ground',
    ) -> None:
        """Assign terrain movement cost across an inclusive rectangle for ``domain``."""
        bounds = self.clamp_rect(r0, c0, r1, c1)  # type: ignore[attr-defined]
        if bounds is None:
            return
        grid = self.move_cost_layers.get(domain)
        if grid is None:
            grid = self.add_movement_domain(domain, default_cost=math.inf)
        min_r, min_c, max_r, max_c = bounds
        grid[min_r : max_r + 1, min_c : max_c + 1] = float(cost)

    def get_elevation(self, row: int, col: int) -> int:
        """Return integer height level at ``(row, col)``, defaulting to ``0``."""
        height_layer = self.data_layers.get('height')
        if height_layer is None:
            return 0
        return int(height_layer[row, col])

    def can_traverse_step(
        self,
        r1: int,
        c1: int,
        r2: int,
        c2: int,
        *,
        domain: str = 'ground',
    ) -> bool:
        """Return ``True`` if an entity in ``domain`` can step between adjacent cells."""
        if not (self.in_bounds(r1, c1) and self.in_bounds(r2, c2)):  # type: ignore[attr-defined]
            return False

        if domain == 'air':
            return not self.get_bit('air_collision', r2, c2)

        height_layer = self.data_layers.get('height')
        if height_layer is not None and domain == 'ground':
            h1 = int(height_layer[r1, c1])
            h2 = int(height_layer[r2, c2])
            if h1 != h2:
                if abs(h1 - h2) > 1:
                    return False
                has_ramp = self.get_bit('ramps', r1, c1) or self.get_bit('ramps', r2, c2)
                if not has_ramp:
                    return False

        return not math.isinf(self.get_move_cost(r2, c2, domain=domain))
