from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np

from .geometry2d import (
    broadphase_circles,
    collide_circle_polygon,
    collide_circles,
    collide_polygons_concave,
    collide_polygons_sat,
    point_in_polygon,
)
from .transform import Transform

AABB2D = tuple[float, float, float, float]  # (min_x, min_y, max_x, max_y)


class Collider2D:
    """2D collision shape descriptor ('circle', 'rect', 'polygon', or 'complex') using Transform."""

    __slots__ = (
        'shape',
        'radius',
        'half_w',
        'half_h',
        'local_vertices',
        'offset_x',
        'offset_y',
        'is_trigger',
        'concave',
        'parts',
    )

    def __init__(
        self,
        shape: str = 'rect',
        *,
        radius: float = 0.5,
        width: float = 1.0,
        height: float = 1.0,
        vertices: Sequence[Sequence[float]] | np.ndarray | None = None,
        offset: tuple[float, float] = (0.0, 0.0),
        is_trigger: bool = False,
        concave: bool = False,
        parts: Iterable[Collider2D] | None = None,
    ) -> None:
        self.shape: str = str(shape).strip().lower()
        self.radius: float = max(0.0, float(radius))
        self.half_w: float = max(0.0, float(width) * 0.5)
        self.half_h: float = max(0.0, float(height) * 0.5)
        self.offset_x: float = float(offset[0])
        self.offset_y: float = float(offset[1])
        self.is_trigger: bool = bool(is_trigger)
        self.concave: bool = bool(concave)
        self.parts: tuple[Collider2D, ...] = tuple(parts) if parts else ()

        if self.parts:
            self.shape = 'complex'
            self.local_vertices = None
            self._recompute_local_bounds_from_parts()
        elif self.shape == 'polygon' and vertices is not None:
            self.local_vertices: np.ndarray | None = np.asarray(vertices, dtype=np.float32)
        elif self.shape == 'rect':
            hw, hh = self.half_w, self.half_h
            self.local_vertices = np.array(
                [[-hw, -hh], [hw, -hh], [hw, hh], [-hw, hh]],
                dtype=np.float32,
            )
        else:
            self.local_vertices = None

    def _recompute_local_bounds_from_parts(self) -> None:
        """Compute local bounding box and radius enclosing all child parts."""
        min_x = min_y = float('inf')
        max_x = max_y = float('-inf')

        for p in self.parts:
            if p.shape == 'circle':
                px0, py0 = p.offset_x - p.radius, p.offset_y - p.radius
                px1, py1 = p.offset_x + p.radius, p.offset_y + p.radius
            elif p.local_vertices is not None and len(p.local_vertices) > 0:
                vx = p.local_vertices[:, 0] + p.offset_x
                vy = p.local_vertices[:, 1] + p.offset_y
                px0, py0 = float(vx.min()), float(vy.min())
                px1, py1 = float(vx.max()), float(vy.max())
            else:
                px0, py0 = p.offset_x - p.half_w, p.offset_y - p.half_h
                px1, py1 = p.offset_x + p.half_w, p.offset_y + p.half_h

            min_x = min(min_x, px0)
            min_y = min(min_y, py0)
            max_x = max(max_x, px1)
            max_y = max(max_y, py1)

        if min_x <= max_x:
            self.offset_x = 0.5 * (min_x + max_x)
            self.offset_y = 0.5 * (min_y + max_y)
            self.half_w = 0.5 * (max_x - min_x)
            self.half_h = 0.5 * (max_y - min_y)
            self.radius = math.hypot(self.half_w, self.half_h)

    @classmethod
    def circle(
        cls,
        radius: float = 0.5,
        *,
        offset: tuple[float, float] = (0.0, 0.0),
        is_trigger: bool = False,
    ) -> Collider2D:
        return cls('circle', radius=radius, offset=offset, is_trigger=is_trigger)

    @classmethod
    def rect(
        cls,
        width: float = 1.0,
        height: float = 1.0,
        *,
        offset: tuple[float, float] = (0.0, 0.0),
        is_trigger: bool = False,
    ) -> Collider2D:
        return cls('rect', width=width, height=height, offset=offset, is_trigger=is_trigger)

    @classmethod
    def polygon(
        cls,
        vertices: Sequence[Sequence[float]] | np.ndarray,
        *,
        offset: tuple[float, float] = (0.0, 0.0),
        is_trigger: bool = False,
        concave: bool = False,
    ) -> Collider2D:
        return cls('polygon', vertices=vertices, offset=offset, is_trigger=is_trigger, concave=concave)

    @classmethod
    def complex(
        cls,
        parts: Iterable[Collider2D],
        *,
        is_trigger: bool = False,
    ) -> Collider2D:
        part_list = list(parts)
        if len(part_list) == 1:
            single = part_list[0]
            if is_trigger and not single.is_trigger:
                return cls(
                    single.shape,
                    radius=single.radius,
                    width=single.half_w * 2.0,
                    height=single.half_h * 2.0,
                    vertices=single.local_vertices,
                    offset=(single.offset_x, single.offset_y),
                    is_trigger=True,
                    concave=single.concave,
                )
            return single
        return cls('complex', parts=part_list, is_trigger=is_trigger)

    def world_center(self, transform: Transform) -> tuple[float, float]:
        if self.offset_x == 0.0 and self.offset_y == 0.0:
            return transform.tx, transform.ty
        ox, oy = self.offset_x * transform.sx, self.offset_y * transform.sy
        cos_z, sin_z = transform.get_forward_vector2d()
        return transform.tx + (ox * cos_z - oy * sin_z), transform.ty + (ox * sin_z + oy * cos_z)

    def bounding_radius(self, transform: Transform) -> float:
        max_scale = max(abs(transform.sx), abs(transform.sy))
        if self.shape == 'circle':
            return self.radius * max_scale
        if self.parts:
            return self.radius * max_scale
        if self.shape == 'rect':
            return math.hypot(self.half_w * transform.sx, self.half_h * transform.sy)
        if self.local_vertices is not None and len(self.local_vertices) > 0:
            scaled = self.local_vertices * np.array([transform.sx, transform.sy], dtype=np.float32)
            return float(np.max(np.hypot(scaled[:, 0], scaled[:, 1])))
        return math.hypot(self.half_w * transform.sx, self.half_h * transform.sy)

    def get_world_polygon(self, transform: Transform) -> np.ndarray:
        if self.parts:
            x0, y0, x1, y1 = self.get_world_aabb(transform)
            return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float32)
        if self.local_vertices is None or len(self.local_vertices) == 0:
            r, (cx, cy) = self.bounding_radius(transform), self.world_center(transform)
            return np.array([[cx - r, cy - r], [cx + r, cy - r], [cx + r, cy + r], [cx - r, cy + r]], dtype=np.float32)
        xyzw = np.empty((len(self.local_vertices), 4), dtype=np.float32)
        xyzw[:, 0] = self.local_vertices[:, 0] + self.offset_x
        xyzw[:, 1] = self.local_vertices[:, 1] + self.offset_y
        xyzw[:, 2], xyzw[:, 3] = 0.0, 1.0
        return (transform.matrix @ xyzw.T).T[:, :2]

    def get_world_aabb(self, transform: Transform) -> AABB2D:
        """Compute axis-aligned world bounding box `(min_x, min_y, max_x, max_y)`."""
        if self.parts:
            min_x = min_y = float('inf')
            max_x = max_y = float('-inf')
            for p in self.parts:
                px0, py0, px1, py1 = p.get_world_aabb(transform)
                min_x = min(min_x, px0)
                min_y = min(min_y, py0)
                max_x = max(max_x, px1)
                max_y = max(max_y, py1)
            if min_x <= max_x:
                return min_x, min_y, max_x, max_y
        if self.shape == 'circle':
            cx, cy = self.world_center(transform)
            r = self.bounding_radius(transform)
            return cx - r, cy - r, cx + r, cy + r
        poly = self.get_world_polygon(transform)
        return (
            float(poly[:, 0].min()),
            float(poly[:, 1].min()),
            float(poly[:, 0].max()),
            float(poly[:, 1].max()),
        )

    def iter_world_parts(self, transform: Transform) -> list[tuple[Collider2D, AABB2D]]:
        """Return `(leaf_collider, world_aabb)` pairs for all leaf shapes (useful for debug overlays)."""
        if self.parts:
            result: list[tuple[Collider2D, AABB2D]] = []
            for p in self.parts:
                result.extend(p.iter_world_parts(transform))
            return result
        return [(self, self.get_world_aabb(transform))]

    def contains_point(self, px: float, py: float, transform: Transform) -> bool:
        if self.parts:
            x0, y0, x1, y1 = self.get_world_aabb(transform)
            if px < x0 or px > x1 or py < y0 or py > y1:
                return False
            return any(p.contains_point(px, py, transform) for p in self.parts)
        if self.shape == 'circle':
            cx, cy, r = *self.world_center(transform), self.bounding_radius(transform)
            return (px - cx) ** 2 + (py - cy) ** 2 <= r ** 2
        return point_in_polygon(px, py, self.get_world_polygon(transform))

    def collide_aabb(self, transform: Transform, box: AABB2D) -> tuple[bool, float, float, float]:
        """Test collision against a static world-space AABB `(min_x, min_y, max_x, max_y)`."""
        x0, y0, x1, y1 = box
        box_col = Collider2D.rect(max(1e-4, x1 - x0), max(1e-4, y1 - y0))
        box_tf = Transform(x=0.5 * (x0 + x1), y=0.5 * (y0 + y1))
        return self.collide(transform, box_col, box_tf)

    def collide(self, self_tf: Transform, other: Collider2D, other_tf: Transform) -> tuple[bool, float, float, float]:
        c1x, c1y = self.world_center(self_tf)
        c2x, c2y = other.world_center(other_tf)
        r1, r2 = self.bounding_radius(self_tf), other.bounding_radius(other_tf)

        if not broadphase_circles(c1x, c1y, r1, c2x, c2y, r2):
            return False, 0.0, 0.0, 0.0

        if self.parts or other.parts:
            parts_a = self.parts if self.parts else (self,)
            parts_b = other.parts if other.parts else (other,)
            best: tuple[bool, float, float, float] = (False, 0.0, 0.0, 0.0)
            for pa in parts_a:
                for pb in parts_b:
                    res = pa.collide(self_tf, pb, other_tf)
                    if res[0] and res[3] >= best[3]:
                        best = res
            return best

        if self.shape == 'circle' and other.shape == 'circle':
            return collide_circles(c1x, c1y, r1, c2x, c2y, r2)
        if self.shape == 'circle':
            return collide_circle_polygon(c1x, c1y, r1, other.get_world_polygon(other_tf))
        if other.shape == 'circle':
            hit, nx, ny, pen = collide_circle_polygon(c2x, c2y, r2, self.get_world_polygon(self_tf))
            return hit, -nx, -ny, pen

        if (
            self.shape == 'rect'
            and other.shape == 'rect'
            and abs(self_tf.rz) <= 1e-4
            and abs(other_tf.rz) <= 1e-4
        ):
            hw1, hh1 = self.half_w * abs(self_tf.sx), self.half_h * abs(self_tf.sy)
            hw2, hh2 = other.half_w * abs(other_tf.sx), other.half_h * abs(other_tf.sy)
            dx, dy = c1x - c2x, c1y - c2y
            ox = (hw1 + hw2) - abs(dx)
            oy = (hh1 + hh2) - abs(dy)
            if ox <= 0.0 or oy <= 0.0:
                return False, 0.0, 0.0, 0.0
            if ox <= oy:
                return True, (1.0 if dx >= 0.0 else -1.0), 0.0, ox
            return True, 0.0, (1.0 if dy >= 0.0 else -1.0), oy

        poly1, poly2 = self.get_world_polygon(self_tf), other.get_world_polygon(other_tf)
        hit = collide_polygons_concave(poly1, poly2) if (self.concave or other.concave) else collide_polygons_sat(poly1, poly2)
        if not hit:
            return False, 0.0, 0.0, 0.0

        dx, dy = c1x - c2x, c1y - c2y
        dist = math.hypot(dx, dy)
        return (True, dx / dist, dy / dist, max(0.0, (r1 + r2) - dist)) if dist > 1e-6 else (True, 0.0, 1.0, 0.0)
