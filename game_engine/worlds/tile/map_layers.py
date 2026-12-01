from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np

from .layer_rule import LayerRule


class TileMapLayersMixin:
    """Миксин управления визуальными слоями, тайлсетами ассетов, data-слоями и клетками."""

    _rows: int
    _cols: int
    _default_move_cost: float
    visual_layers: dict[str, np.ndarray]
    visual_version: int
    layer_z_index: dict[str, int]
    layer_rules: dict[str, LayerRule]
    _tileset_version: dict[str, int]
    data_layers: dict[str, np.ndarray]
    move_cost_layers: dict[str, np.ndarray]

    # ------------------------------------------------------------------ #
    #  Visual Layers & Tilesets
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
        tileset: dict[int, Any] | None = None,
    ) -> np.ndarray:
        """Register a visual tile layer with optional tileset assets and collision/vision rules."""
        arr = np.full((self._rows, self._cols), default, dtype=dtype)
        self.visual_layers[name] = arr
        self.layer_z_index[name] = int(z_index)
        self._tileset_version[name] = 1

        clean_tileset = {int(k): v for k, v in tileset.items()} if tileset else {}
        rule = LayerRule(
            default_value=int(default),
            blocks_move=bool(blocks_move),
            blocks_vision=bool(blocks_vision),
            move_costs={int(k): float(v) for k, v in move_costs.items()} if move_costs else {},
            domain=str(domain),
            tileset=clean_tileset,
        )
        rule.rebuild_derived()
        self.layer_rules[name] = rule

        for dom in getattr(rule, 'all_domains', ()):
            if dom not in self.move_cost_layers:
                self.add_movement_domain(dom, default_cost=self._default_move_cost)  # type: ignore[attr-defined]
        if getattr(rule, '_resolved_costs', None) and rule.domain not in self.move_cost_layers:
            self.add_movement_domain(rule.domain, default_cost=self._default_move_cost)  # type: ignore[attr-defined]

        if default != 0 and (
            rule.blocks_move
            or rule.blocks_vision
            or getattr(rule, '_resolved_costs', None)
            or getattr(rule, '_domain_costs', None)
            or rule._vision_block_ids
        ):
            self._recompute_cell_rules_rect(0, 0, self._rows - 1, self._cols - 1)

        return arr

    def set_layer_tileset(
        self,
        name: str,
        tileset: dict[int, Any],
        *,
        clear_existing: bool = True,
    ) -> None:
        """Update visual assets and/or gameplay rules for tiles in ``name``."""
        if name not in self.visual_layers:
            raise KeyError(f'Unknown visual layer: {name!r}')

        rule = self.layer_rules.get(name)
        if rule is None:
            rule = LayerRule()
            self.layer_rules[name] = rule

        old_costs = getattr(rule, '_domain_costs', getattr(rule, '_resolved_costs', None))
        old_vision = rule._vision_block_ids
        old_air = getattr(rule, '_air_block_ids', frozenset())

        target = {} if clear_existing else dict(rule.tileset)
        for raw_tid, spec in tileset.items():
            tid = int(raw_tid)
            if spec is None or (tid == 0 and spec == ''):
                target.pop(tid, None)
            else:
                target[tid] = spec

        rule.tileset = target
        rule.rebuild_derived()

        for dom in getattr(rule, 'all_domains', ()):
            if dom not in self.move_cost_layers:
                self.add_movement_domain(dom, default_cost=self._default_move_cost)  # type: ignore[attr-defined]
        if getattr(rule, '_resolved_costs', None) and rule.domain not in self.move_cost_layers:
            self.add_movement_domain(rule.domain, default_cost=self._default_move_cost)  # type: ignore[attr-defined]

        self._tileset_version[name] = self._tileset_version.get(name, 0) + 1
        self.visual_version += 1

        new_costs = getattr(rule, '_domain_costs', getattr(rule, '_resolved_costs', None))
        new_air = getattr(rule, '_air_block_ids', frozenset())
        if new_costs != old_costs or rule._vision_block_ids != old_vision or new_air != old_air:
            self._recompute_cell_rules_rect(0, 0, self._rows - 1, self._cols - 1)

    def get_layer_tileset(self, name: str) -> dict[int, Any]:
        """Return the tileset dictionary registered for visual layer ``name``."""
        rule = self.layer_rules.get(name)
        return rule.tileset if rule is not None else {}

    def get_tileset_version(self, name: str) -> int:
        """Return per-layer tileset revision counter for view cache invalidation."""
        return self._tileset_version.get(name, 0)

    def get_ordered_visual_layer_names(self) -> list[str]:
        """Return visual layer names sorted ascending by ``z_index``."""
        return sorted(self.visual_layers.keys(), key=lambda k: self.layer_z_index.get(k, 0))

    def _recompute_cell_rules(self, row: int, col: int) -> None:
        """Re-evaluate collision, air_collision, vision_block, and move_costs in z_index order."""
        blocked_move = False
        blocked_air = False
        blocked_vision = False
        domain_costs: dict[str, float] = {}

        # Проходим слои снизу вверх по z_index: верхний ненулевой слой (дорога/мост) перекрывает нижний
        for lname in self.get_ordered_visual_layer_names():
            arr = self.visual_layers[lname]
            rule = self.layer_rules.get(lname)
            if rule is None:
                continue
            val = int(arr[row, col])
            if val == 0:
                continue

            if rule.blocks_move:
                blocked_move = True
            if rule.blocks_vision or (val in rule._vision_block_ids):
                blocked_vision = True
            if val in getattr(rule, '_air_block_ids', frozenset()):
                blocked_air = True

            # Поддержка как мультидоменного _domain_costs, так и одиночного _resolved_costs
            d_costs = getattr(rule, '_domain_costs', None)
            if d_costs is not None:
                for dom, cost_table in d_costs.items():
                    if val in cost_table:
                        cost = cost_table[val]
                        domain_costs[dom] = cost
                        if math.isinf(cost):
                            if dom == 'ground':
                                blocked_move = True
                            elif dom == 'air':
                                blocked_air = True
            else:
                r_costs = getattr(rule, '_resolved_costs', {})
                if val in r_costs:
                    cost = r_costs[val]
                    domain_costs[rule.domain] = cost
                    if math.isinf(cost) and rule.domain == 'ground':
                        blocked_move = True

        self.set_bit('collision', row, col, blocked_move)  # type: ignore[attr-defined]
        self.set_bit('air_collision', row, col, blocked_air)  # type: ignore[attr-defined]
        self.set_bit('vision_block', row, col, blocked_vision)  # type: ignore[attr-defined]

        for domain, grid in self.move_cost_layers.items():
            if domain in domain_costs:
                grid[row, col] = domain_costs[domain]
            elif domain == 'ground':
                grid[row, col] = self._default_move_cost

    def _recompute_cell_rules_rect(self, r0: int, c0: int, r1: int, c1: int) -> None:
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                self._recompute_cell_rules(r, c)

    # ------------------------------------------------------------------ #
    #  Data Layers & Cell Editing
    # ------------------------------------------------------------------ #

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
        if not self.in_bounds(row, col):  # type: ignore[attr-defined]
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
            if not self.in_bounds(r, c):  # type: ignore[attr-defined]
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
            self._tileset_version.pop(name, None)
            self.visual_version += 1
            rule = self.layer_rules.pop(name, None)
            if rule is not None and (
                rule.blocks_move
                or rule.blocks_vision
                or getattr(rule, '_resolved_costs', None)
                or getattr(rule, '_domain_costs', None)
                or rule._vision_block_ids
            ):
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
        bounds = self.clamp_rect(r0, c0, r1, c1)  # type: ignore[attr-defined]
        if bounds is None:
            return
        min_r, min_c, max_r, max_c = bounds
        arr = self._resolve_dense_layer(layer)
        arr[min_r : max_r + 1, min_c : max_c + 1] = value
        if layer in self.visual_layers:
            self.visual_version += 1
        if layer in self.layer_rules:
            self._recompute_cell_rules_rect(min_r, min_c, max_r, max_c)
