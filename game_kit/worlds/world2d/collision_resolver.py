"""2D & 2.5D collision resolver handling static AABBs, ground plane, lane depth, and point casts."""

from __future__ import annotations

from typing import Any

from game_kit.world.collision_resolver import BaseCollisionResolver
from math_kit import Collider2D, Transform

AABB2D = tuple[float, float, float, float]  # (min_x, min_y, max_x, max_y)

class CollisionResolver2D(BaseCollisionResolver):
    """2D physics collision & point-cast solver attached to `World2D`."""

    def __init__(
        self,
        world: Any,
        *,
        lane_tolerance: float | None = None,
    ) -> None:
        super().__init__(world)
        self.static_colliders: list[AABB2D] = []
        self.lane_tolerance: float | None = float(lane_tolerance) if lane_tolerance is not None else None
        self._box_col = Collider2D.rect(1.0, 1.0)
        self._box_tf = Transform()

    def clear(self) -> None:
        super().clear()
        self.static_colliders.clear()

    def add_static_collider(
        self,
        min_x: float,
        min_y: float,
        max_x: float,
        max_y: float,
    ) -> AABB2D:
        """Register an immovable world-space 2D AABB obstacle."""
        box: AABB2D = (
            min(float(min_x), float(max_x)),
            min(float(min_y), float(max_y)),
            max(float(min_x), float(max_x)),
            max(float(min_y), float(max_y)),
        )
        self.static_colliders.append(box)
        return box

    def _collide_with_aabb(self, ent: Any, col: Collider2D, box: AABB2D) -> tuple[bool, float, float, float]:
        x0, y0, x1, y1 = box
        w = max(1e-4, x1 - x0)
        h = max(1e-4, y1 - y0)
        box_col = Collider2D.rect(w, h)
        self._box_tf.tx = 0.5 * (x0 + x1)
        self._box_tf.ty = 0.5 * (y0 + y1)
        return col.collide(ent.transform, box_col, self._box_tf)
    
    def _apply_surface_resolution(
        self,
        ent: Any,
        rb: Any,
        nx: float,
        ny: float,
        pen: float,
    ) -> None:
        ent.transform.tx += nx * pen
        ent.transform.ty += ny * pen
        if ny > 0.5:
            ent.props["grounded"] = True

        if rb is not None:
            vn = rb.speed_x * nx + rb.speed_y * ny
            if vn < 0.0:
                rest = float(ent.props.get("restitution", getattr(rb, "restitution", 0.0)))
                if rest > 0.0 and hasattr(rb, "reflect_velocity"):
                    rb.reflect_velocity(nx, ny, restitution=rest)
                else:
                    rb.speed_x -= vn * nx
                    rb.speed_y -= vn * ny

    def resolve_environment(self) -> None:
        """Resolve active 2D entities against static AABBs, floor_bounds, and ground_y."""
        ground_y = getattr(self.world, "ground_y", None)
        floor_bounds = getattr(self.world, "floor_bounds", None)

        for ent in self.world.entities:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            if not isinstance(col, Collider2D) or col.is_trigger:
                continue

            ent.props["grounded"] = False
            rb = getattr(ent, "rigid_body", None)
            if rb is None and not getattr(ent, "props", {}).get("check_env", False):
                continue

            for box in self.static_colliders:
                hit, nx, ny, pen = self._collide_with_aabb(ent, col, box)
                if hit and pen > 0.0:
                    self._apply_surface_resolution(ent, rb, nx, ny, pen)

            if floor_bounds is not None:
                min_gy, max_gy = float(floor_bounds[0]), float(floor_bounds[1])
                if ent.transform.ty < min_gy:
                    ent.transform.ty = min_gy
                    if rb is not None and rb.speed_y < 0.0:
                        rb.speed_y = 0.0
                elif ent.transform.ty > max_gy:
                    ent.transform.ty = max_gy
                    if rb is not None and rb.speed_y > 0.0:
                        rb.speed_y = 0.0

            if ground_y is not None:
                poly = col.get_world_polygon(ent.transform)
                min_py = float(poly[:, 1].min())
                if float(ground_y) > min_py:
                    pen = float(ground_y) - min_py
                    self._apply_surface_resolution(ent, rb, 0.0, 1.0, pen)

    def _within_25d_lane(self, a: Any, b: Any) -> bool:
        tol = self.lane_tolerance if self.lane_tolerance is not None else getattr(self.world, "lane_tolerance", None)
        if tol is None or float(tol) <= 0.0:
            return True
        gy_a = float(getattr(a, "ground_y", a.transform.ty))
        gy_b = float(getattr(b, "ground_y", b.transform.ty))
        return abs(gy_a - gy_b) <= float(tol)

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
                if rb_a is None and rb_b is None and not (col_a.is_trigger or b.collider.is_trigger):
                    continue

                if not self._within_25d_lane(a, b):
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
            default_ra = float(getattr(rb_a, "restitution", 0.0))
            rest_a = float(a.props.get("restitution", default_ra)) if hasattr(a, "props") else default_ra
            if hasattr(rb_a, "reflect_velocity"):
                rb_a.reflect_velocity(nx, ny, restitution=rest_a)

        if inv_b > 0.0:
            share_b = pen * (inv_b / total_inv)
            b.transform.tx -= nx * share_b
            b.transform.ty -= ny * share_b
            default_rb = float(getattr(rb_b, "restitution", 0.0))
            rest_b = float(b.props.get("restitution", default_rb)) if hasattr(b, "props") else default_rb
            if hasattr(rb_b, "reflect_velocity"):
                rb_b.reflect_velocity(-nx, -ny, restitution=rest_b)

    def point_cast(
        self,
        wx: float,
        wy: float,
        *,
        include_triggers: bool = True,
        tag: str | None = None,
    ) -> list[Any]:
        """Return all active entities whose `Collider2D` contains world point `(wx, wy)`."""
        hits: list[Any] = []
        for ent in self.world.entities:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            if not isinstance(col, Collider2D):
                continue
            if col.is_trigger and not include_triggers:
                continue
            if tag is not None and tag not in getattr(ent, "tags", ()):
                continue
            if col.contains_point(float(wx), float(wy), ent.transform):
                hits.append(ent)

        hits.sort(
            key=lambda e: (
                int(getattr(e, "z_layer", 0)),
                -float(getattr(e, "ground_y", e.transform.ty)),
            ),
            reverse=True,
        )
        return hits

    def get_debug_rects(self) -> list[tuple[float, float, float, float, tuple[float, float, float, float]]]:
        """Generate `(x, y, w, h, rgba)` rectangles for `Scene2DRenderer.debug_rects`."""
        rects: list[tuple[float, float, float, float, tuple[float, float, float, float]]] = []
        for x0, y0, x1, y1 in self.static_colliders:
            rects.append((x0, y0, x1 - x0, y1 - y0, (0.3, 0.7, 1.0, 0.85)))

        for ent in self.world.entities:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            if not isinstance(col, Collider2D):
                continue
            poly = col.get_world_polygon(ent.transform)
            min_x, min_y = float(poly[:, 0].min()), float(poly[:, 1].min())
            max_x, max_y = float(poly[:, 0].max()), float(poly[:, 1].max())
            rgba = (0.95, 0.25, 0.25, 0.90) if col.is_trigger else (0.25, 0.90, 0.35, 0.85)
            rects.append((min_x, min_y, max_x - min_x, max_y - min_y, rgba))

        return rects

__all__ = [
    "AABB2D",
    "CollisionResolver2D",
]

