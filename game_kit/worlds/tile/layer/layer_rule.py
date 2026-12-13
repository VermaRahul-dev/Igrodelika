from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

# Ключи геймплея и метаданных, которые отфильтровываются перед передачей в визуальный компилятор
GAMEPLAY_TILE_KEYS: frozenset[str] = frozenset({
    'name',
    'terrain',
    'cost',
    'move_costs',
    'blocks_move',
    'blocks_air',
    'blocks_vision',
})


def extract_visual_spec(tile_spec: Any) -> Any:
    """Извлекает визуальную часть из описания тайла (поддерживает frames/fps, asset, color, dict)."""
    if not isinstance(tile_spec, dict):
        return tile_spec

    extra_visual = {k: v for k, v in tile_spec.items() if k not in GAMEPLAY_TILE_KEYS}
    if not extra_visual:
        return None
    if list(extra_visual.keys()) == ['asset']:
        return extra_visual['asset']
    return extra_visual


@dataclass(slots=True)
class LayerRule:
    """Декларативные правила геймплея и привязка тайлсета ассетов к визуальному слою."""

    default_value: int = 0
    blocks_move: bool = False
    blocks_vision: bool = False
    move_costs: dict[int, float] = field(default_factory=dict)
    domain: str = 'ground'
    tileset: dict[int, Any] = field(default_factory=dict)

    # Предкомпилированные плоские таблицы для O(1) доступа в _recompute_cell_rules:
    # domain -> {tile_id -> cost}
    _domain_costs: dict[str, dict[int, float]] = field(default_factory=dict, repr=False)
    _vision_block_ids: frozenset[int] = field(default_factory=frozenset, repr=False)
    _air_block_ids: frozenset[int] = field(default_factory=frozenset, repr=False)

    def rebuild_derived(self) -> None:
        """Собрать плоские таблицы стоимостей по всем доменам и битовых блокировок."""
        d_costs: dict[str, dict[int, float]] = {}
        if self.move_costs:
            d_costs[self.domain] = {int(k): float(v) for k, v in self.move_costs.items()}

        vision_blocks: set[int] = set()
        air_blocks: set[int] = set()

        for raw_tid, spec in self.tileset.items():
            tid = int(raw_tid)
            if not isinstance(spec, dict):
                continue

            # 1. Мультидоменные стоимости (как в rts_nature.yaml)
            mc_map = spec.get('move_costs')
            if isinstance(mc_map, dict):
                for dom, raw_cost in mc_map.items():
                    cost_val = math.inf if raw_cost is None else float(raw_cost)
                    d_costs.setdefault(str(dom), {})[tid] = cost_val
            else:
                # Fallback для одиночного cost / blocks_move
                if spec.get('blocks_move', False):
                    d_costs.setdefault(self.domain, {})[tid] = math.inf
                elif 'cost' in spec:
                    d_costs.setdefault(self.domain, {})[tid] = float(spec['cost'])

            # 2. Блокировки обзора и воздуха
            if spec.get('blocks_vision', False):
                vision_blocks.add(tid)
            if spec.get('blocks_air', False):
                air_blocks.add(tid)
                d_costs.setdefault('air', {})[tid] = math.inf

        self._domain_costs = d_costs
        self._vision_block_ids = frozenset(vision_blocks)
        self._air_block_ids = frozenset(air_blocks)

    @property
    def all_domains(self) -> set[str]:
        """Все домены передвижения, упомянутые в правилах этого слоя."""
        return set(self._domain_costs.keys())


LayerDef = LayerRule

__all__ = [
    'GAMEPLAY_TILE_KEYS',
    'extract_visual_spec',
    'LayerRule',
    'LayerDef',
]
