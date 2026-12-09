from __future__ import annotations

import math
from typing import Sequence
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


class Collider2D:
    """2D collision shape descriptor (circle, oriented rect, or polygon) using Transform."""

    __slots__ = (
        'shape', 'radius', 'half_w', 'half_h', 'local_vertices',
        'offset_x', 'offset_y', 'is_trigger', 'concave',
    )

    def __init__(
        self, shape: str = 'rect', *, radius: float = 0.5,
        width: float = 1.0, height: float = 1.0,
        vertices: Sequence[Sequence[float]] | np.ndarray | None = None,
        offset: tuple[float, float] = (0.0, 0.0),
        is_trigger: bool = False, concave: bool = False,
    ) -> None:
        self.shape: str = str(shape).strip().lower()
        self.radius: float = max(0.0, float(radius))
        self.half_w: float = max(0.0, float(width) * 0.5)
        self.half_h: float = max(0.0, float(height) * 0.5)
        self.offset_x: float = float(offset[0])
        self.offset_y: float = float(offset[1])
        self.is_trigger: bool = bool(is_trigger)
        self.concave: bool = bool(concave)

        if self.shape == 'polygon' and vertices is not None:
            self.local_vertices: np.ndarray | None = np.asarray(vertices, dtype=np.float32)
        elif self.shape == 'rect':
            hw, hh = self.half_w, self.half_h
            self.local_vertices = np.array([[-hw, -hh], [hw, -hh], [hw, hh], [-hw, hh]], dtype=np.float32)
        else:
            self.local_vertices = None

    @classmethod
    def circle(cls, radius: float = 0.5, *, offset: tuple[float, float] = (0.0, 0.0), is_trigger: bool = False) -> Collider2D:
        return cls('circle', radius=radius, offset=offset, is_trigger=is_trigger)

    @classmethod
    def rect(cls, width: float = 1.0, height: float = 1.0, *, offset: tuple[float, float] = (0.0, 0.0), is_trigger: bool = False) -> Collider2D:
        return cls('rect', width=width, height=height, offset=offset, is_trigger=is_trigger)

    @classmethod
    def polygon(cls, vertices: Sequence[Sequence[float]] | np.ndarray, *, offset: tuple[float, float] = (0.0, 0.0), is_trigger: bool = False, concave: bool = False) -> Collider2D:
        return cls('polygon', vertices=vertices, offset=offset, is_trigger=is_trigger, concave=concave)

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
        if self.local_vertices is not None and len(self.local_vertices) > 0:
            scaled = self.local_vertices * np.array([transform.sx, transform.sy], dtype=np.float32)
            return float(np.max(np.hypot(scaled[:, 0], scaled[:, 1])))
        return math.hypot(self.half_w * transform.sx, self.half_h * transform.sy)

    def get_world_polygon(self, transform: Transform) -> np.ndarray:
        if self.local_vertices is None or len(self.local_vertices) == 0:
            r, (cx, cy) = self.bounding_radius(transform), self.world_center(transform)
            return np.array([[cx - r, cy - r], [cx + r, cy - r], [cx + r, cy + r], [cx - r, cy + r]], dtype=np.float32)
        xyzw = np.empty((len(self.local_vertices), 4), dtype=np.float32)
        xyzw[:, 0] = self.local_vertices[:, 0] + self.offset_x
        xyzw[:, 1] = self.local_vertices[:, 1] + self.offset_y
        xyzw[:, 2], xyzw[:, 3] = 0.0, 1.0
        return (transform.matrix @ xyzw.T).T[:, :2]

    def contains_point(self, px: float, py: float, transform: Transform) -> bool:
        if self.shape == 'circle':
            cx, cy, r = *self.world_center(transform), self.bounding_radius(transform)
            return (px - cx) ** 2 + (py - cy) ** 2 <= r ** 2
        return point_in_polygon(px, py, self.get_world_polygon(transform))

    def collide(self, self_tf: Transform, other: Collider2D, other_tf: Transform) -> tuple[bool, float, float, float]:
        c1x, c1y = self.world_center(self_tf)
        c2x, c2y = other.world_center(other_tf)
        r1, r2 = self.bounding_radius(self_tf), other.bounding_radius(other_tf)

        if not broadphase_circles(c1x, c1y, r1, c2x, c2y, r2):
            return False, 0.0, 0.0, 0.0

        if self.shape == 'circle' and other.shape == 'circle':
            return collide_circles(c1x, c1y, r1, c2x, c2y, r2)
        if self.shape == 'circle':
            return collide_circle_polygon(c1x, c1y, r1, other.get_world_polygon(other_tf))
        if other.shape == 'circle':
            hit, nx, ny, pen = collide_circle_polygon(c2x, c2y, r2, self.get_world_polygon(self_tf))
            return hit, -nx, -ny, pen

        poly1, poly2 = self.get_world_polygon(self_tf), other.get_world_polygon(other_tf)
        hit = collide_polygons_concave(poly1, poly2) if (self.concave or other.concave) else collide_polygons_sat(poly1, poly2)
        if not hit:
            return False, 0.0, 0.0, 0.0

        dx, dy = c1x - c2x, c1y - c2y
        dist = math.hypot(dx, dy)
        return (True, dx / dist, dy / dist, max(0.0, (r1 + r2) - dist)) if dist > 1e-6 else (True, 0.0, 1.0, 0.0)
