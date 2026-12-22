from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable

from ...world.protocols import WorldEvent
from math_kit import Collider2D
from ...world.collision_resolver import BaseCollisionResolver

class CollisionResolver2D(BaseCollisionResolver):
    """2D collision resolver for continuous `World2D` (platformers, shooters, fighters) and `TileWorld`."""

    def __init__(self, world: Any) -> None:
        super().__init__(world)
        self.static_colliders: list[tuple[float, float, float, float]] = []

    def clear(self) -> None:
        super().clear()
        self.static_colliders.clear()

    def resolve_environment(self) -> None:
        """Resolve 2D entities against static 2D AABB obstacles (override/extend for tilemaps)."""
        if not self.static_colliders:
            return
        for ent in self.world.entities:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            rb = getattr(ent, "rigid_body", None)
            if not isinstance(col, Collider2D) or col.is_trigger or rb is None:
                continue
            for box in self.static_colliders:
                if hasattr(col, "collide_aabb"):
                    hit, nx, ny, pen = col.collide_aabb(ent.transform, box)
                    if hit and pen > 0.0:
                        ent.transform.tx += nx * pen
                        ent.transform.ty += ny * pen
                        rest = float(ent.props.get("restitution", 0.0)) if hasattr(ent, "props") else 0.0
                        rb.reflect_velocity(nx, ny, restitution=rest)

    def resolve_entities(self) -> None:
        """Resolve pairwise 2D entity collisions and triggers."""
        items = [
            e for e in self.world.entities
            if not getattr(e, "destroyed", False) and isinstance(getattr(e, "collider", None), Collider2D)
        ]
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
                    self.separate_2d(a, rb_a, b, rb_b, nx, ny, pen)

                self.dispatch_collision(a, b, (nx, ny, 0.0), pen, is_trigger)

    @staticmethod
    def separate_2d(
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
