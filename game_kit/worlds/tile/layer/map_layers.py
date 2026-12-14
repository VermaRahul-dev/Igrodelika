from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np

from .visual_layer import VisualLayer
from .layer_rule import LayerRule


class TileMapLayersMixin:
    """Миксин управления визуальными слоями (VisualLayer), тайлсетами ассетов, data-слоями и клетками."""

    _rows: int
    _cols: int
    _default_move_cost: float
    visual_layers: dict[str, VisualLayer]
    visual_version: int
    tilesets: dict[str, dict[str, Any]]
    active_tileset: str | None
    data_layers: dict[str, np.ndarray]
    move_cost_layers: dict[str, np.ndarray]

    # ------------------------------------------------------------------ #
    #  Visual Layers & Tilesets
    # ------------------------------------------------------------------ #

    def add_visual_layer(
        self,
        name: str,
        *,
        visible: bool = True,
        z_index: int = 0,
        dtype: Any = np.uint16,
        default: int = 0,
        blocks_move: bool = False,
        blocks_vision: bool = False,
        move_costs: dict[int, float] | None = None,
        domain: str = 'ground',
        tileset: dict[int, Any] | None = None,
        rule: LayerRule | None = None,
        shader: str | None = None
    ) -> VisualLayer:
        """Register a ``VisualLayer`` with optional tileset assets and collision/vision rules."""
        arr = np.full((self._rows, self._cols), default, dtype=dtype)

        if rule is None:
            clean_tileset = {int(k): v for k, v in tileset.items()} if tileset else {}
            rule = LayerRule(
                default_value=int(default),
                blocks_move=bool(blocks_move),
                blocks_vision=bool(blocks_vision),
                move_costs={int(k): float(v) for k, v in move_costs.items()} if move_costs else {},
                domain=str(domain),
                tileset=clean_tileset,
            )
        else:
            rule.default_value = int(default)
            if tileset:
                rule.tileset = {int(k): v for k, v in tileset.items()}

        rule.rebuild_derived()

        layer = VisualLayer(
            name=name,
            data=arr,
            z_index=int(z_index),
            default=int(default),
            visible=bool(visible),
            tileset_version=1,
            rule=rule,
            shader = shader
        )
        self.visual_layers[name] = layer
        self.visual_version += 1

        self._ensure_rule_domains(rule)

        if default != 0 and self._rule_affects_navigation(rule):
            self._recompute_cell_rules_rect(0, 0, self._rows - 1, self._cols - 1)

        return layer

    def get_visual_layer(self, name: str) -> VisualLayer:
        """Return the ``VisualLayer`` object by name."""
        if name not in self.visual_layers:
            raise KeyError(f'Unknown visual layer: {name!r}')
        return self.visual_layers[name]

    def set_layer_visible(self, name: str, visible: bool) -> bool:
        """Toggle layer visibility; returns ``True`` if visibility changed."""
        layer = self.get_visual_layer(name)
        new_vis = bool(visible)
        if layer.visible == new_vis:
            return False
        layer.visible = new_vis
        self.visual_version += 1
        return True

    def set_layer_tileset(
        self,
        name: str,
        tileset: dict[int, Any],
        *,
        clear_existing: bool = True,
    ) -> None:
        """Update visual assets and/or gameplay rules for tiles in ``name``."""
        layer = self.get_visual_layer(name)
        rule = layer.rule

        old_costs = rule._domain_costs
        old_vision = rule._vision_block_ids
        old_air = rule._air_block_ids

        target = {} if clear_existing else dict(rule.tileset)
        for raw_tid, spec in tileset.items():
            tid = int(raw_tid)
            if spec is None or (tid == 0 and spec == ''):
                target.pop(tid, None)
            else:
                target[tid] = spec

        layer.set_tileset(target)
        rule.rebuild_derived()

        self._ensure_rule_domains(rule)
        self.visual_version += 1

        if (
            rule._domain_costs != old_costs
            or rule._vision_block_ids != old_vision
            or rule._air_block_ids != old_air
        ):
            self._recompute_cell_rules_rect(0, 0, self._rows - 1, self._cols - 1)

    def get_layer_tileset(self, name: str) -> dict[int, Any]:
        """Return the tileset dictionary registered for visual layer ``name``."""
        layer = self.visual_layers.get(name)
        return layer.rule.tileset if layer is not None else {}

    def get_tileset_version(self, name: str) -> int:
        """Return per-layer tileset revision counter for view cache invalidation."""
        layer = self.visual_layers.get(name)
        return layer.tileset_version if layer is not None else 0


    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        """Store bundle ``tilesets`` mapping and activate ``default_tileset`` if present."""
        raw_tilesets = spec.get('tilesets')
        if isinstance(raw_tilesets, dict):
            self.tilesets = dict(raw_tilesets)

        default_ts = spec.get('default_tileset')
        if default_ts is None and len(self.tilesets) == 1:
            default_ts = next(iter(self.tilesets.keys()))

        if default_ts is not None and str(default_ts) in self.tilesets:
            self.set_tileset(str(default_ts))

    def set_tileset(self, name: str) -> None:
        """Switch active bundle tileset theme and distribute per-layer tile tables."""
        if name not in self.tilesets:
            raise KeyError(f'Unknown tileset theme: {name!r}')

        self.active_tileset = name
        ts_spec = self.tilesets[name]
        layers_tables = ts_spec.get('layers', {}) if isinstance(ts_spec, dict) else {}
        if not isinstance(layers_tables, dict):
            return

        for layer_name in self.visual_layers:
            if layer_name in layers_tables and isinstance(layers_tables[layer_name], dict):
                self.set_layer_tileset(
                    layer_name,
                    {int(tid): val for tid, val in layers_tables[layer_name].items()},
                )

    def get_ordered_visual_layer_names(self) -> list[str]:
        """Return visual layer names sorted ascending by ``(z_index, name)``."""
        return sorted(
            self.visual_layers.keys(),
            key=lambda k: (self.visual_layers[k].z_index, k),
        )

    def _ensure_rule_domains(self, rule: LayerRule) -> None:
        for dom in rule.all_domains:
            if dom not in self.move_cost_layers:
                self.add_movement_domain(dom, default_cost=self._default_move_cost)  # type: ignore[attr-defined]
        if rule.move_costs and rule.domain not in self.move_cost_layers:
            self.add_movement_domain(rule.domain, default_cost=self._default_move_cost)  # type: ignore[attr-defined]

    @staticmethod
    def _rule_affects_navigation(rule: LayerRule) -> bool:
        return bool(
            rule.blocks_move
            or rule.blocks_vision
            or rule._domain_costs
            or rule._vision_block_ids
            or rule._air_block_ids
        )

    def _recompute_cell_rules(self, row: int, col: int) -> None:
        """Re-evaluate collision, air_collision, vision_block, and move_costs in z_index order."""
        blocked_move = False
        blocked_air = False
        blocked_vision = False
        domain_costs: dict[str, float] = {}

        for lname in self.get_ordered_visual_layer_names():
            layer = self.visual_layers[lname]
            rule = layer.rule
            val = int(layer.data[row, col])
            if val == 0:
                continue

            if rule.blocks_move:
                blocked_move = True
            if rule.blocks_vision or (val in rule._vision_block_ids):
                blocked_vision = True
            if val in rule._air_block_ids:
                blocked_air = True

            for dom, cost_table in rule._domain_costs.items():
                if val in cost_table:
                    cost = cost_table[val]
                    domain_costs[dom] = cost
                    if math.isinf(cost):
                        if dom == 'ground':
                            blocked_move = True
                        elif dom == 'air':
                            blocked_air = True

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
            return self.visual_layers[name].data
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
        is_visual = layer in self.visual_layers
        changed: set[tuple[int, int]] = set()

        for r, c in coords:
            if not self.in_bounds(r, c):  # type: ignore[attr-defined]
                continue
            if arr[r, c] != value:
                arr[r, c] = value
                changed.add((r, c))
                if is_visual:
                    self._recompute_cell_rules(r, c)
        if changed and is_visual:
            self.visual_version += 1
        return changed

    def clear_layer(self, layer: str, value: int | None = None) -> set[tuple[int, int]]:
        """Reset all cells in ``layer`` to ``value`` (or layer default) and return changed coords."""
        if layer in self.visual_layers:
            vlayer = self.visual_layers[layer]
            fill_val = vlayer.default if value is None else int(value)
            diff_r, diff_c = np.nonzero(vlayer.data != fill_val)
            changed = {(int(r), int(c)) for r, c in zip(diff_r, diff_c)}
            if not changed:
                return changed

            vlayer.clear(fill_val)
            self.visual_version += 1
            for r, c in changed:
                self._recompute_cell_rules(r, c)
            return changed

        arr = self._resolve_dense_layer(layer)
        fill_val = 0 if value is None else value
        diff_r, diff_c = np.nonzero(arr != fill_val)
        changed = {(int(r), int(c)) for r, c in zip(diff_r, diff_c)}
        if changed:
            arr.fill(fill_val)
        return changed

    def remove_layer(self, name: str) -> bool:
        """Remove a visual or data layer and recompute collision/vision rules if needed."""
        if name in self.visual_layers:
            vlayer = self.visual_layers.pop(name)
            self.visual_version += 1
            if self._rule_affects_navigation(vlayer.rule):
                diff_r, diff_c = np.nonzero(vlayer.data != 0)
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
            self._recompute_cell_rules_rect(min_r, min_c, max_r, max_c)
