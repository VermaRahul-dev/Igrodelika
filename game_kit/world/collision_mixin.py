"""Universal 2D/3D entity collision and trigger resolution mixin for World."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from game_kit.world.protocols import WorldEvent
from math_kit import Collider2D, Collider3D


@dataclass(frozen=True, kw_only=True)
class CollisionEvent(WorldEvent):
    """Emitted when two entities or an entity and the environment collide/overlap."""

    entity_a: Any
    entity_b: Any = None
    normal: tuple[float, float, float] = (0.0, 0.0, 0.0)
    penetration: float = 0.0
    is_trigger: bool = False
    cell: tuple[int, int] | None = None


class WorldCollisionMixin:
    """Provides automatic 2D/3D entity-to-entity collision resolution, per-tick contact list, and event hooks."""

    def resolve_collisions(self) -> None:
        """Run environment collisions first, then pairwise entity collisions."""
        if not hasattr(self, "collisions"):
            self.collisions: list[CollisionEvent] = []
        else:
            self.collisions.clear()

        self._resolve_environment_collisions()
        self._resolve_entity_collisions()

    def get_collisions_for(self, entity: Any) -> list[CollisionEvent]:
        """Return all `CollisionEvent` records involving `entity` from the current tick."""
        cols = getattr(self, "collisions", None)
        if not cols:
            return []
        return [ev for ev in cols if ev.entity_a is entity or ev.entity_b is entity]

    def on_collision(
        self,
        handler: Callable[[CollisionEvent], None],
    ) -> Callable[[CollisionEvent], None]:
        """Subscribe `handler(event: CollisionEvent)` to world collision events."""
        on_fn = getattr(self, "on", None)
        if callable(on_fn):
            return on_fn(CollisionEvent, handler)
        return handler

    def _resolve_environment_collisions(self) -> None:
        """Override in subclasses (e.g. TileWorld, World3D) to collide entities against static map geometry."""

    def _resolve_entity_collisions(self) -> None:
        """Check active entities with Collider2D/Collider3D, separate solid bodies, and emit events."""
        entities_reg = getattr(self, "entities", None)
        if entities_reg is None:
            return

        colliders_2d: list[Any] = []
        colliders_3d: list[Any] = []
        for ent in entities_reg:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            if isinstance(col, Collider2D):
                colliders_2d.append(ent)
            elif isinstance(col, Collider3D):
                colliders_3d.append(ent)

        if len(colliders_2d) > 1:
            self._solve_2d_pairs(colliders_2d)
        if len(colliders_3d) > 1:
            self._solve_3d_pairs(colliders_3d)

    def _solve_2d_pairs(self, items: list[Any]) -> None:
        n = len(items)
        for i in range(n):
            a = items[i]
            if a.destroyed:
                continue
            rb_a = getattr(a, "rigid_body", None)
            col_a: Collider2D = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed:
                    continue
                rb_b = getattr(b, "rigid_body", None)
                if rb_a is None and rb_b is None:
                    continue

                col_b: Collider2D = b.collider
                hit, nx, ny, pen = col_a.collide(a.transform, col_b, b.transform)
                if not hit:
                    continue

                is_trigger = bool(col_a.is_trigger or col_b.is_trigger)
                if not is_trigger and pen > 0.0:
                    self._separate_2d(a, rb_a, b, rb_b, nx, ny, pen)

                self._dispatch_collision(a, b, (nx, ny, 0.0), pen, is_trigger)

    def _solve_3d_pairs(self, items: list[Any]) -> None:
        n = len(items)
        for i in range(n):
            a = items[i]
            if a.destroyed:
                continue
            rb_a = getattr(a, "rigid_body", None)
            col_a: Collider3D = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed:
                    continue
                rb_b = getattr(b, "rigid_body", None)
                if rb_a is None and rb_b is None:
                    continue

                col_b: Collider3D = b.collider
                hit, nx, ny, nz, pen = col_a.collide(a.transform, col_b, b.transform)
                if not hit:
                    continue

                is_trigger = bool(col_a.is_trigger or col_b.is_trigger)
                if not is_trigger and pen > 0.0:
                    self._separate_3d(a, rb_a, b, rb_b, nx, ny, nz, pen)

                self._dispatch_collision(a, b, (nx, ny, nz), pen, is_trigger)

    @staticmethod
    def _separate_2d(
        a: Any,
        rb_a: Any,
        b: Any,
        rb_b: Any,
        nx: float,
        ny: float,
        pen: float,
    ) -> None:
        inv_a = (1.0 / rb_a.mass) if (rb_a is not None and rb_a.mass > 0.0) else 0.0
        inv_b = (1.0 / rb_b.mass) if (rb_b is not None and rb_b.mass > 0.0) else 0.0
        total_inv = inv_a + inv_b
        if total_inv <= 0.0:
            return

        if inv_a > 0.0:
            share_a = pen * (inv_a / total_inv)
            a.transform.tx += nx * share_a
            a.transform.ty += ny * share_a
            rest_a = float(a.props.get("restitution", 0.0)) if hasattr(a, "props") else 0.0
            rb_a.reflect_velocity(nx, ny, restitution=rest_a)

        if inv_b > 0.0:
            share_b = pen * (inv_b / total_inv)
            b.transform.tx -= nx * share_b
            b.transform.ty -= ny * share_b
            rest_b = float(b.props.get("restitution", 0.0)) if hasattr(b, "props") else 0.0
            rb_b.reflect_velocity(-nx, -ny, restitution=rest_b)

    @staticmethod
    def _separate_3d(
        a: Any,
        rb_a: Any,
        b: Any,
        rb_b: Any,
        nx: float,
        ny: float,
        nz: float,
        pen: float,
    ) -> None:
        inv_a = (1.0 / rb_a.mass) if (rb_a is not None and rb_a.mass > 0.0) else 0.0
        inv_b = (1.0 / rb_b.mass) if (rb_b is not None and rb_b.mass > 0.0) else 0.0
        total_inv = inv_a + inv_b
        if total_inv <= 0.0:
            return

        if inv_a > 0.0:
            share_a = pen * (inv_a / total_inv)
            a.transform.tx += nx * share_a
            a.transform.ty += ny * share_a
            a.transform.tz += nz * share_a
            rest_a = float(a.props.get("restitution", 0.0)) if hasattr(a, "props") else 0.0
            rb_a.reflect_velocity_3d(nx, ny, nz, restitution=rest_a)

        if inv_b > 0.0:
            share_b = pen * (inv_b / total_inv)
            b.transform.tx -= nx * share_b
            b.transform.ty -= ny * share_b
            b.transform.tz -= nz * share_b
            rest_b = float(b.props.get("restitution", 0.0)) if hasattr(b, "props") else 0.0
            rb_b.reflect_velocity_3d(-nx, -ny, -nz, restitution=rest_b)

    def _dispatch_collision(
        self,
        a: Any,
        b: Any,
        normal: tuple[float, float, float],
        penetration: float,
        is_trigger: bool,
        cell: tuple[int, int] | None = None,
    ) -> None:
        ev = CollisionEvent(
            entity_a=a,
            entity_b=b,
            normal=normal,
            penetration=penetration,
            is_trigger=is_trigger,
            cell=cell,
        )
        if not hasattr(self, "collisions"):
            self.collisions = []
        self.collisions.append(ev)

        emit = getattr(self, "emit_event", None)
        if callable(emit):
            emit(ev)

        hook_a = getattr(a, "on_collide", None)
        if callable(hook_a):
            hook_a(b, ev)
        if b is not None:
            hook_b = getattr(b, "on_collide", None)
            if callable(hook_b):
                hook_b(a, ev)


__all__ = [
    "CollisionEvent",
    "WorldCollisionMixin",
]
