"""Composable 2D/3D collision resolution components for `World`, `World2D`, `TileWorld`, and `World3D`."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable

from game_kit.world.protocols import WorldEvent
from math_kit import Collider2D


@dataclass(frozen=True, kw_only=True)
class CollisionEvent(WorldEvent):
    """Emitted when two entities or an entity and the environment collide/overlap."""

    entity_a: Any
    entity_b: Any = None
    normal: tuple[float, float, float] = (0.0, 0.0, 0.0)
    penetration: float = 0.0
    is_trigger: bool = False
    cell: tuple[int, int] | None = None
    phase: str = "stay"  # "enter", "stay", or "exit"


class BaseCollisionResolver(ABC):
    """Base collision and trigger manager attached to a `World` instance."""

    def __init__(self, world: Any) -> None:
        self.world = world
        self.collisions: list[CollisionEvent] = []
        self._prev_pairs: set[tuple[int, int]] = set()
        self._curr_pairs: set[tuple[int, int]] = set()

    def clear(self) -> None:
        """Reset per-tick collision history and active pair state."""
        self.collisions.clear()
        self._prev_pairs.clear()
        self._curr_pairs.clear()

    def resolve(self) -> None:
        """Run environment collisions first, then pairwise entity collisions, and update pair states."""
        self.collisions.clear()
        self._curr_pairs.clear()

        self.resolve_environment()
        self.resolve_entities()

        self._prev_pairs = set(self._curr_pairs)

    def get_collisions_for(self, entity: Any) -> list[CollisionEvent]:
        """Return all `CollisionEvent` records involving `entity` from the current tick."""
        return [ev for ev in self.collisions if ev.entity_a is entity or ev.entity_b is entity]

    def on_collision(
        self,
        handler: Callable[[CollisionEvent], None],
    ) -> Callable[[CollisionEvent], None]:
        """Subscribe `handler(event: CollisionEvent)` to world collision events."""
        on_fn = getattr(self.world, "on", None)
        if callable(on_fn):
            return on_fn(CollisionEvent, handler)
        return handler

    @abstractmethod
    def resolve_environment(self) -> None:
        """Resolve entity collisions against static world/map geometry."""

    @abstractmethod
    def resolve_entities(self) -> None:
        """Resolve pairwise collisions and triggers between active world entities."""

    def dispatch_collision(
        self,
        a: Any,
        b: Any,
        normal: tuple[float, float, float],
        penetration: float,
        is_trigger: bool,
        cell: tuple[int, int] | None = None,
    ) -> CollisionEvent:
        """Record a `CollisionEvent`, determine enter/stay phase, and notify world & entities."""
        phase = "stay"
        if b is not None:
            pair_key = (min(id(a), id(b)), max(id(a), id(b)))
            self._curr_pairs.add(pair_key)
            if pair_key not in self._prev_pairs:
                phase = "enter"

        ev = CollisionEvent(
            entity_a=a,
            entity_b=b,
            normal=normal,
            penetration=penetration,
            is_trigger=is_trigger,
            cell=cell,
            phase=phase,
        )
        self.collisions.append(ev)

        emit = getattr(self.world, "emit_event", None)
        if callable(emit):
            emit(ev)

        hook_a = getattr(a, "on_collide", None)
        if callable(hook_a):
            hook_a(b, ev)
        if b is not None:
            hook_b = getattr(b, "on_collide", None)
            if callable(hook_b):
                hook_b(a, ev)
        return ev

class NullCollisionResolver(BaseCollisionResolver):
    """No-op collision resolver for worlds without spatial physics."""

    def resolve_environment(self) -> None:
        pass

    def resolve_entities(self) -> None:
        pass


__all__ = [
    "BaseCollisionResolver",
    "CollisionEvent",
    "NullCollisionResolver",
]
