"""Backward-compatible re-exports and thin adapter delegating to `BaseCollisionResolver`."""

from __future__ import annotations

from typing import Any, Callable

from game_kit.world.collision_resolver import (
    BaseCollisionResolver,
    CollisionEvent,
    NullCollisionResolver,
)


class WorldCollisionMixin:
    """Thin compatibility mixin delegating collision calls to `self.collision_resolver`."""

    collision_resolver: BaseCollisionResolver

    @property
    def collisions(self) -> list[CollisionEvent]:
        return self.collision_resolver.collisions

    def resolve_collisions(self) -> None:
        self.collision_resolver.resolve()

    def get_collisions_for(self, entity: Any) -> list[CollisionEvent]:
        return self.collision_resolver.get_collisions_for(entity)

    def on_collision(
        self,
        handler: Callable[[CollisionEvent], None],
    ) -> Callable[[CollisionEvent], None]:
        return self.collision_resolver.on_collision(handler)


__all__ = [
    "BaseCollisionResolver",
    "CollisionEvent",
    "NullCollisionResolver",
    "WorldCollisionMixin",
]
