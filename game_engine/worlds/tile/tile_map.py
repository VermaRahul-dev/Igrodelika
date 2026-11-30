from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Any, Iterable

import numpy as np


@dataclass(slots=True)
class LayerRule:
    """Declarative gameplay rules bound to a visual tile layer."""

    default_value: int = 0
    blocks_move: bool = False
    blocks_vision: bool = False
    move_costs: dict[int, float] = field(default_factory=dict)
    domain: str = 'ground'


class TileMap:
    """2D NumPy-backed tile map with multi-domain navigation, LOS fog, and hazard grids."""

    FOG_UNEXPLORED: int = 0
    FOG_EXPLORED: int = 1
    FOG_VISIBLE: int = 2

    def __init__(
        self,
        rows: int,
        cols: int,
        *,
        fog_enabled: bool = False,
        hazards_enabled: bool = True,
        default_move_cost: float | None = 1.0,
    ) -> None:
        """Initialize a 2D map of shape ``(rows, cols)`` with optional fog, hazards, and domains."""
        if rows <= 0 or cols <= 0:
            raise ValueError(f'Map dimensions must be positive, got ({rows}, {cols})')

        self._rows = int(rows)
        self._cols = int(cols)
        self._packed_cols = (self._cols + 7) // 8

        # Visual tile layers rendered in z_index order
        self.visual_layers: dict[str, np.ndarray] = {}
        self.visual_version: int = 0
        self.layer_z_index: dict[str, int] = {}
        self.layer_rules: dict[str, LayerRule] = {}

        # Non-rendered simulation arrays ('height', 'slope_mask', 'fog', 'hazard_*')
        self.data_layers: dict[str, np.ndarray] = {}

        # Bit-packed boolean grids (8 cells per byte)
        self.bit_layers: dict[str, np.ndarray] = {}

        # Traversal cost matrices per movement domain ('ground', 'naval', 'submarine', 'air')
        self.move_cost_layers: dict[str, np.ndarray] = {}
        self._default_move_cost: float = (
            float(default_move_cost) if default_move_cost is not None else 1.0
        )
        if default_move_cost is not None:
            self.add_movement_domain('ground', default_cost=default_move_cost)

        # Core navigation & visibility bitmasks
        self.add_bit_layer('collision')
        self.add_bit_layer('air_collision')
        self.add_bit_layer('ramps')
        self.add_bit_layer('vision_block')

        # 3-state Fog of War (0=UNEXPLORED, 1=EXPLORED, 2=VISIBLE)
                # 3-state Fog of War per team (0=UNEXPLORED, 1=EXPLORED, 2=VISIBLE)
        self.fog_enabled = bool(fog_enabled)
        self.fog_layers: dict[int | str, np.ndarray] = {}

        if self.fog_enabled:
            self.fog_layers[1] = np.zeros((self._rows, self._cols), dtype=np.uint8)
       
        # Dynamic hazard grids (poison, fire, smoke, acid)
        self.hazards_enabled = bool(hazards_enabled)
        if self.hazards_enabled:
            self.data_layers['hazard_type'] = np.zeros((self._rows, self._cols), dtype=np.uint8)
            self.data_layers['hazard_ttl'] = np.zeros((self._rows, self._cols), dtype=np.uint8)
            self.data_layers['hazard_power'] = np.zeros((self._rows, self._cols), dtype=np.uint8)

    @property
    def rows(self) -> int:
        """Total number of map rows (Y axis)."""
        return self._rows

    @property
    def cols(self) -> int:
        """Total number of map columns (X axis)."""
        return self._cols

    @property
    def shape(self) -> tuple[int, int]:
        """Grid shape as ``(rows, cols)``."""
        return (self._rows, self._cols)

    def in_bounds(self, row: int, col: int) -> bool:
        """Return ``True`` if ``(row, col)`` lies inside map boundaries."""
        return 0 <= row < self._rows and 0 <= col < self._cols

    def clamp_rect(
        self,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
    ) -> tuple[int, int, int, int] | None:
        """Normalize and clamp an inclusive grid rectangle, or ``None`` if empty."""
        min_r = max(0, min(r0, r1))
        max_r = min(self._rows - 1, max(r0, r1))
        min_c = max(0, min(c0, c1))
        max_c = min(self._cols - 1, max(c0, c1))
        if min_r > max_r or min_c > max_c:
            return None
        return (min_r, min_c, max_r, max_c)

    # ------------------------------------------------------------------ #
    #  Visual Layers & Automatic Rule Synchronization
    # ------------------------------------------------------------------ #

    def add_visual_layer(
        self,
        name: str,
        *,
        z_index: int = 0,
        dtype: Any = np.uint16,
        default: int = 0,
        blocks_move: bool = False,
        blocks_vision: bool = False,
        move_costs: dict[int, float] | None = None,
        domain: str = 'ground',
    ) -> np.ndarray:
        """Register a visual tile layer with optional automatic collision/vision/cost rules."""
        arr = np.full((self._rows, self._cols), default, dtype=dtype)
        self.visual_layers[name] = arr
        self.layer_z_index[name] = int(z_index)

        rule = LayerRule(
            default_value=int(default),
            blocks_move=bool(blocks_move),
            blocks_vision=bool(blocks_vision),
            move_costs={int(k): float(v) for k, v in move_costs.items()} if move_costs else {},
            domain=str(domain),
        )
        self.layer_rules[name] = rule

        if rule.move_costs and rule.domain not in self.move_cost_layers:
            self.add_movement_domain(rule.domain, default_cost=self._default_move_cost)

        if default != 0 and (rule.blocks_move or rule.blocks_vision or rule.move_costs):
            self._recompute_cell_rules_rect(0, 0, self._rows - 1, self._cols - 1)

        return arr

    def get_ordered_visual_layer_names(self) -> list[str]:
        """Return visual layer names sorted ascending by ``z_index``."""
        return sorted(self.visual_layers.keys(), key=lambda k: self.layer_z_index.get(k, 0))

    def _recompute_cell_rules(self, row: int, col: int) -> None:
        """Re-evaluate collision, vision_block, and move_costs for a single cell."""
        blocked_move = False
        blocked_vision = False
        domain_costs: dict[str, float] = {}

        for lname, arr in self.visual_layers.items():
            rule = self.layer_rules.get(lname)
            if rule is None:
                continue
            val = int(arr[row, col])
            if val != 0:
                if rule.blocks_move:
                    blocked_move = True
                if rule.blocks_vision:
                    blocked_vision = True
            if val in rule.move_costs:
                domain_costs[rule.domain] = rule.move_costs[val]

        self.set_bit('collision', row, col, blocked_move)
        self.set_bit('vision_block', row, col, blocked_vision)

        for domain, grid in self.move_cost_layers.items():
            if domain in domain_costs:
                grid[row, col] = domain_costs[domain]
            elif domain == 'ground':
                grid[row, col] = self._default_move_cost

    def _recompute_cell_rules_rect(self, r0: int, c0: int, r1: int, c1: int) -> None:
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                self._recompute_cell_rules(r, c)

    def add_data_layer(
        self,
        name: str,
        *,
        dtype: Any = np.uint8,
        default: int | float = 0,
    ) -> np.ndarray:
        """Register a non-rendered simulation grid (e.g., ``height``, ``slope_mask``)."""
        arr = np.full((self._rows, self._cols), default, dtype=dtype)
        self.data_layers[name] = arr
        return arr

    def _resolve_dense_layer(self, name: str) -> np.ndarray:
        if name in self.visual_layers:
            return self.visual_layers[name]
        if name in self.data_layers:
            return self.data_layers[name]
        raise KeyError(f'Unknown dense layer: {name!r}')

    def get_layer(self, name: str) -> np.ndarray:
        """Return the underlying 2D NumPy array from either visual or data layers."""
        return self._resolve_dense_layer(name)


    def bump_visual_version(self) -> None:
        """Increment visual layer revision counter for automatic renderer invalidation."""
        self.visual_version += 1

    def set_tile(self, layer: str, row: int, col: int, value: int | float) -> bool:
        """Set a single cell value; returns ``True`` if the cell actually changed."""
        if not self.in_bounds(row, col):
            return False
        arr = self._resolve_dense_layer(layer)
        if arr[row, col] == value:
            return False
        arr[row, col] = value
        if layer in self.visual_layers:
            self.visual_version += 1
        if layer in self.layer_rules:
            self._recompute_cell_rules(row, col)
        return True

    def get_tile(self, layer: str, row: int, col: int) -> int | float:
        """Read a single cell value from a visual or data layer."""
        return self._resolve_dense_layer(layer)[row, col].item()



    def set_cells(
        self,
        layer: str,
        coords: Iterable[tuple[int, int]],
        value: int | float,
    ) -> set[tuple[int, int]]:
        """Bulk-assign ``value`` to valid ``coords`` and return the set of changed cells."""
        arr = self._resolve_dense_layer(layer)
        has_rules = layer in self.layer_rules
        changed: set[tuple[int, int]] = set()

        for r, c in coords:
            if not self.in_bounds(r, c):
                continue
            if arr[r, c] != value:
                arr[r, c] = value
                changed.add((r, c))
                if has_rules:
                    self._recompute_cell_rules(r, c)
        if changed and layer in self.visual_layers:
            self.visual_version += 1
        return changed

    def clear_layer(self, layer: str) -> set[tuple[int, int]]:
        """Reset all cells in ``layer`` to its default value and return changed coordinates."""
        arr = self._resolve_dense_layer(layer)
        rule = self.layer_rules.get(layer)
        default_val = rule.default_value if rule is not None else 0

        diff_r, diff_c = np.nonzero(arr != default_val)
        changed = {(int(r), int(c)) for r, c in zip(diff_r, diff_c)}
        if not changed:
            return changed

        arr.fill(default_val)
        if layer in self.visual_layers:
            self.visual_version += 1
        if rule is not None:
            for r, c in changed:
                self._recompute_cell_rules(r, c)
        return changed
    
    def remove_layer(self, name: str) -> bool:
        """Remove a visual or data layer and recompute collision/vision rules if needed."""
        if name in self.visual_layers:
            arr = self.visual_layers.pop(name)
            self.layer_z_index.pop(name, None)
            self.visual_version += 1
            rule = self.layer_rules.pop(name, None)
            if rule is not None and (rule.blocks_move or rule.blocks_vision or rule.move_costs):
                diff_r, diff_c = np.nonzero(arr != 0)
                for r, c in zip(diff_r, diff_c):
                    self._recompute_cell_rules(int(r), int(c))
            return True

        if name in self.data_layers:
            del self.data_layers[name]
            return True

        return False


    def fill_rect(
        self,
        layer: str,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
        value: int | float,
    ) -> None:
        """Fill an inclusive rectangle in a visual or data layer."""
        bounds = self.clamp_rect(r0, c0, r1, c1)
        if bounds is None:
            return
        min_r, min_c, max_r, max_c = bounds
        arr = self._resolve_dense_layer(layer)
        arr[min_r : max_r + 1, min_c : max_c + 1] = value
        if layer in self.visual_layers:
            self.visual_version += 1
        if layer in self.layer_rules:
            self._recompute_cell_rules_rect(min_r, min_c, max_r, max_c)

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
        bounds = self.clamp_rect(r0, c0, r1, c1)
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
        bounds = self.clamp_rect(r0, c0, r1, c1)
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
        if not self.in_bounds(row, col):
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
        bounds = self.clamp_rect(r0, c0, r1, c1)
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
        if not (self.in_bounds(r1, c1) and self.in_bounds(r2, c2)):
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

    # ------------------------------------------------------------------ #
    #  3-State Fog of War & Bresenham Line-of-Sight
    # ------------------------------------------------------------------ #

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
        if not self.fog_enabled or not self.in_bounds(row, col):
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
            if (cr, cc) != (r0, c0) and self.get_bit('vision_block', cr, cc):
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
            if not self.in_bounds(sr, sc) or radius < 0:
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
                        if was_unexplored and self.get_bit('vision_block', r, c):
                            newly_revealed_walls.add((r, c))

        diff_r, diff_c = np.nonzero(fog != prev_fog)
        changed = {(int(r), int(c)) for r, c in zip(diff_r, diff_c)}
        return changed, newly_revealed_walls

    # ------------------------------------------------------------------ #
    #  Viewport Slicing, Hazards & Serialization
    # ------------------------------------------------------------------ #

    def get_visible_visual_slices(
        self,
        r_min: int,
        c_min: int,
        r_max: int,
        c_max: int,
    ) -> tuple[tuple[int, int, int, int], list[tuple[str, np.ndarray]]]:
        """Return clamped bounds and z-ordered zero-copy views for visual layers only."""
        bounds = self.clamp_rect(r_min, c_min, r_max, c_max)
        if bounds is None:
            return (0, 0, -1, -1), list()
        min_r, min_c, max_r, max_c = bounds
        ordered_views = [
            (name, self.visual_layers[name][min_r : max_r + 1, min_c : max_c + 1])
            for name in self.get_ordered_visual_layer_names()
        ]
        return bounds, ordered_views

    def get_visible_data_slices(
        self,
        r_min: int,
        c_min: int,
        r_max: int,
        c_max: int,
    ) -> tuple[tuple[int, int, int, int], dict[str, np.ndarray]]:
        """Return clamped bounds and zero-copy views for simulation data layers."""
        bounds = self.clamp_rect(r_min, c_min, r_max, c_max)
        if bounds is None:
            return (0, 0, -1, -1), {}
        min_r, min_c, max_r, max_c = bounds
        views = {
            name: arr[min_r : max_r + 1, min_c : max_c + 1]
            for name, arr in self.data_layers.items()
        }
        return bounds, views

    def apply_hazard_rect(
        self,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
        *,
        hazard_type: int,
        ttl: int,
        power: int = 128,
    ) -> None:
        """Apply or reinforce a hazard zone over an inclusive rectangle."""
        if not self.hazards_enabled:
            return
        bounds = self.clamp_rect(r0, c0, r1, c1)
        if bounds is None:
            return
        min_r, min_c, max_r, max_c = bounds
        r_slice = slice(min_r, max_r + 1)
        c_slice = slice(min_c, max_c + 1)

        h_type = self.data_layers['hazard_type'][r_slice, c_slice]
        h_ttl = self.data_layers['hazard_ttl'][r_slice, c_slice]
        h_pow = self.data_layers['hazard_power'][r_slice, c_slice]

        h_type[:] = np.uint8(hazard_type)
        np.maximum(h_ttl, np.uint8(min(255, max(0, ttl))), out=h_ttl)
        np.maximum(h_pow, np.uint8(min(255, max(1, power))), out=h_pow)

    def save(self, path: str | Path) -> None:
        """Save visual layers, z-indices, data layers, bitmasks, and domain costs to ``.npz``."""
        vis_names = list(self.visual_layers.keys())
        vis_z = [self.layer_z_index.get(name, 0) for name in vis_names]

        payload: dict[str, np.ndarray] = {
            '__meta_shape__': np.array([self._rows, self._cols], dtype=np.int32),
            '__meta_flags__': np.array(
                [int(self.fog_enabled), int(self.hazards_enabled)], dtype=np.uint8
            ),
            '__vis_names__': np.array(vis_names, dtype='<U64'),
            '__vis_z__': np.array(vis_z, dtype=np.int32),
        }
        for name, arr in self.visual_layers.items():
            payload[f'vis:{name}'] = arr
        for name, arr in self.data_layers.items():
            payload[f'data:{name}'] = arr
        for name, arr in self.bit_layers.items():
            payload[f'bit:{name}'] = arr
        for domain, arr in self.move_cost_layers.items():
            payload[f'cost:{domain}'] = arr
        np.savez_compressed(path, **payload)

    @classmethod
    def load(cls, path: str | Path) -> TileMap:
        """Restore a ``TileMap`` instance from a compressed ``.npz`` archive."""
        with np.load(path, allow_pickle=False) as data:
            rows, cols = (int(x) for x in data['__meta_shape__'])
            fog_flag, hazard_flag = (bool(x) for x in data['__meta_flags__'])

            tile_map = cls(
                rows,
                cols,
                fog_enabled=fog_flag,
                hazards_enabled=hazard_flag,
                default_move_cost=None,
            )

            vis_names = [str(x) for x in data['__vis_names__']]
            vis_z = [int(x) for x in data['__vis_z__']]
            for name, z in zip(vis_names, vis_z):
                tile_map.visual_layers[name] = data[f'vis:{name}']
                tile_map.layer_z_index[name] = z

            for key in data.files:
                if key.startswith('data:'):
                    tile_map.data_layers[key[5:]] = data[key]
                elif key.startswith('bit:'):
                    tile_map.bit_layers[key[4:]] = data[key]
                elif key.startswith('cost:'):
                    tile_map.move_cost_layers[key[5:]] = data[key].astype(np.float32)
        return tile_map
