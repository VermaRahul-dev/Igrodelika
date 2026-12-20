from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

import numpy as np

from game_kit.world.protocols import WorldEvent


# Standard hazard type IDs matching uint8 values in map data layers
HAZARD_NONE   = 0
HAZARD_POISON = 1
HAZARD_FIRE   = 2
HAZARD_SMOKE  = 3
HAZARD_ACID   = 4


@dataclass(frozen=True)
class HazardRule:
    """Gameplay parameters and immunity tags for a single hazard type."""

    hazard_id: int
    name: str
    base_dps: float = 0.0
    affects_air: bool = False
    affects_submerged: bool = False
    accuracy_penalty: float = 0.0
    move_cost_multiplier: float = 1.0
    immune_tags: frozenset[str] = field(default_factory=frozenset)
    facemod_state: str | None = None


@dataclass(frozen=True)
class HazardDamageEvent(WorldEvent):
    """Emitted when an entity takes periodic damage from a map hazard."""

    entity_id: str
    hazard_name: str
    damage: float
    remaining_hp: float
    power: int


DEFAULT_HAZARD_RULES: dict[int, HazardRule] = {
    HAZARD_POISON: HazardRule(
        hazard_id=HAZARD_POISON,
        name='poison',
        base_dps=12.0,
        affects_air=True,
        affects_submerged=False,
        immune_tags=frozenset({'mechanical', 'undead', 'poison_immune'}),
        facemod_state='poisoned',
    ),
    HAZARD_FIRE: HazardRule(
        hazard_id=HAZARD_FIRE,
        name='fire',
        base_dps=25.0,
        affects_air=False,
        affects_submerged=False,
        immune_tags=frozenset({'fire_immune', 'elemental_fire'}),
        facemod_state='hurt',
    ),
    HAZARD_SMOKE: HazardRule(
        hazard_id=HAZARD_SMOKE,
        name='smoke',
        base_dps=0.0,
        affects_air=True,
        affects_submerged=False,
        accuracy_penalty=0.45,
        immune_tags=frozenset({'thermal_vision', 'smoke_immune'}),
        facemod_state=None,
    ),
    HAZARD_ACID: HazardRule(
        hazard_id=HAZARD_ACID,
        name='acid',
        base_dps=18.0,
        affects_air=False,
        affects_submerged=True,
        immune_tags=frozenset({'acid_immune'}),
        facemod_state='hurt',
    ),
}


class HazardSystem:
    """Vectorized NumPy hazard decay and entity effect processor (2D & 3D compatible)."""

    def __init__(
        self,
        rules: dict[int, HazardRule] | None = None,
        *,
        ttl_step_interval: float = 1.0,
        fade_threshold: int = 3,
    ) -> None:
        """Initialize hazard rules and decay timing parameters."""
        self.rules: dict[int, HazardRule] = (
            dict(rules) if rules is not None else dict(DEFAULT_HAZARD_RULES)
        )
        self.ttl_step_interval = max(1e-4, float(ttl_step_interval))
        self.fade_threshold = max(1, int(fade_threshold))
        self._accumulated_dt: float = 0.0

    def register_rule(self, rule: HazardRule) -> None:
        """Register or override a ``HazardRule`` by its ``hazard_id``."""
        self.rules[rule.hazard_id] = rule

    @staticmethod
    def _extract_grids(
        tile_map: Any,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """Fetch ``(hazard_type, hazard_ttl, hazard_power)`` arrays from 2D or 3D maps."""
        if not getattr(tile_map, 'hazards_enabled', False):
            return None
        layers = getattr(tile_map, 'data_layers', None) or getattr(tile_map, 'layers', None)
        if not layers or 'hazard_type' not in layers:
            return None
        return (
            layers['hazard_type'],
            layers['hazard_ttl'],
            layers['hazard_power'],
        )

    # ------------------------------------------------------------------ #
    #  Vectorized Grid Decay (Works identically on 2D and 3D NumPy)
    # ------------------------------------------------------------------ #

    def decay_step(self, tile_map: Any, steps: int = 1) -> bool:
        """Decrement ``hazard_ttl`` by ``steps``, fade ``hazard_power``, and clear expired cells."""
        grids = self._extract_grids(tile_map)
        if grids is None or steps <= 0:
            return False

        h_type, h_ttl, h_pow = grids
        active = h_type > HAZARD_NONE
        if not np.any(active):
            return False

        step_u8 = np.uint8(min(255, steps))

        # Subtract TTL safely without uint8 underflow
        surviving = active & (h_ttl > step_u8)
        expired = active & ~surviving

        if np.any(surviving):
            h_ttl[surviving] -= step_u8

            # Smoothly fade power when remaining TTL drops below fade_threshold
            fading = surviving & (h_ttl <= self.fade_threshold)
            if np.any(fading):
                # Scale power proportionally toward zero as TTL approaches 0
                ratio = h_ttl[fading].astype(np.float32) / float(self.fade_threshold + 1)
                new_pow = np.maximum(1, np.round(h_pow[fading].astype(np.float32) * ratio))
                h_pow[fading] = new_pow.astype(np.uint8)

        if np.any(expired):
            h_type[expired] = HAZARD_NONE
            h_ttl[expired] = 0
            h_pow[expired] = 0

        return True

    # ------------------------------------------------------------------ #
    #  Entity Effect & Damage Application
    # ------------------------------------------------------------------ #

    def apply_to_entities(
        self,
        tile_map: Any,
        entities: Iterable[Any],
        dt: float,
        world: Any = None,
    ) -> None:
        """Evaluate hazards beneath each entity, apply scaled damage, and update HUD state."""
        grids = self._extract_grids(tile_map)
        if grids is None or dt <= 0.0:
            return

        h_type, _, h_pow = grids
        rows, cols = tile_map.rows, tile_map.cols

        for entity in entities:
            if getattr(entity, 'destroyed', False) or getattr(entity, 'is_effect', False):
                continue

            r, c = entity.cell
            if not (0 <= r < rows and 0 <= c < cols):
                continue

            # Support both 2D (r, c) and 3D (floor, r, c) maps seamlessly
            if h_type.ndim == 3:
                floor = int(getattr(entity, 'floor', 0))
                if not (0 <= floor < h_type.shape):
                    continue
                hid = int(h_type[floor, r, c])
                power = int(h_pow[floor, r, c])
            else:
                hid = int(h_type[r, c])
                power = int(h_pow[r, c])

            props = getattr(entity, 'props', None)

            if hid == HAZARD_NONE or power <= 0:
                if props is not None and 'active_hazard' in props:
                    del props['active_hazard']
                    if props.get('facemod_state') in ('poisoned', 'hurt'):
                        props['facemod_state'] = 'normal'
                continue

            rule = self.rules.get(hid)
            if rule is None:
                continue

            # Domain & immersion filtering
            domain = getattr(entity, 'movement_domain', 'ground')
            if domain == 'air' and not rule.affects_air:
                continue
            if getattr(entity, 'submerged', False) and not rule.affects_submerged:
                continue

            # Tag immunity check
            ent_immune = getattr(entity, 'immune_tags', None)
            if ent_immune and (ent_immune & rule.immune_tags):
                continue

            # Record active hazard metadata in _TrackedProps for HUD / Facemod / AI
            if props is not None:
                props['active_hazard'] = rule.name
                props['hazard_accuracy_penalty'] = rule.accuracy_penalty
                if rule.facemod_state is not None:
                    props['facemod_state'] = rule.facemod_state

            # Apply DPS scaled by hazard_power (1..255 -> 0.004..1.0)
            if rule.base_dps > 0.0 and props is not None and 'hp' in props:
                scale = float(power) / 255.0
                dmg = rule.base_dps * scale * float(dt)
                if dmg > 0.0:
                    cur_hp = float(props['hp'])
                    new_hp = max(0.0, cur_hp - dmg)
                    props['hp'] = new_hp

                    if world is not None and hasattr(world, 'emit'):
                        world.emit(
                            HazardDamageEvent(
                                entity_id=entity.entity_id,
                                hazard_name=rule.name,
                                damage=dmg,
                                remaining_hp=new_hp,
                                power=power,
                            )
                        )

                    if new_hp <= 0.0:
                        entity.destroyed = True
                        entity.state = 'dead'

    # ------------------------------------------------------------------ #
    #  Main Tick Entry Point (Plug directly into TileWorld.hazard_updater)
    # ------------------------------------------------------------------ #

    def update(self, tile_map: Any, dt: float, world: Any = None) -> None:
        """Apply active hazard effects to entities first, then advance grid TTL decay."""
        if dt <= 0.0:
            return

        # 1. Apply damage/effects using current cloud strength during this tick
        if world is not None and hasattr(world, 'entities'):
            self.apply_to_entities(tile_map, list(world.entities), dt, world=world)

        # 2. Decay TTL and fade power for subsequent ticks
        self._accumulated_dt += float(dt)
        if self._accumulated_dt >= self.ttl_step_interval:
            steps = int(self._accumulated_dt // self.ttl_step_interval)
            self._accumulated_dt -= steps * self.ttl_step_interval
            self.decay_step(tile_map, steps=steps)

__all__ = [
    "HAZARD_NONE",
    "HAZARD_POISON",
    "HAZARD_FIRE",
    "HAZARD_SMOKE",
    "HAZARD_ACID",
    "HazardRule",
    "HazardDamageEvent",
    "DEFAULT_HAZARD_RULES",
    "HazardSystem",
]
