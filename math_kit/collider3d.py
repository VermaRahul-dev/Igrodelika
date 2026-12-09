from __future__ import annotations

import math
from .geometry3d import (
    broadphase_aabb3d,
    broadphase_spheres,
    collide_aabb3d,
    collide_sphere_aabb3d,
    collide_spheres,
    point_in_aabb3d,
    point_in_sphere,
    ray_intersects_aabb3d,
    ray_intersects_sphere,
    transform_aabb3d,
)
from .transform import Transform


class Collider3D:
    """3D collision shape descriptor (sphere or AABB) evaluated via Transform."""

    __slots__ = (
        'shape', 'radius', 'half_x', 'half_y', 'half_z',
        'offset_x', 'offset_y', 'offset_z', 'is_trigger',
    )

    def __init__(
        self, shape: str = 'aabb', *, radius: float = 0.5,
        size: tuple[float, float, float] = (1.0, 1.0, 1.0),
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
        is_trigger: bool = False,
    ) -> None:
        self.shape: str = str(shape).strip().lower()
        self.radius: float = max(0.0, float(radius))
        self.half_x: float = max(0.0, float(size[0]) * 0.5)
        self.half_y: float = max(0.0, float(size[1]) * 0.5)
        self.half_z: float = max(0.0, float(size[2]) * 0.5)
        self.offset_x: float = float(offset[0])
        self.offset_y: float = float(offset[1])
        self.offset_z: float = float(offset[2])
        self.is_trigger: bool = bool(is_trigger)

    @classmethod
    def sphere(cls, radius: float = 0.5, *, offset: tuple[float, float, float] = (0.0, 0.0, 0.0), is_trigger: bool = False) -> Collider3D:
        return cls('sphere', radius=radius, offset=offset, is_trigger=is_trigger)

    @classmethod
    def aabb(cls, size: tuple[float, float, float] = (1.0, 1.0, 1.0), *, offset: tuple[float, float, float] = (0.0, 0.0, 0.0), is_trigger: bool = False) -> Collider3D:
        return cls('aabb', size=size, offset=offset, is_trigger=is_trigger)

    def world_center(self, transform: Transform) -> tuple[float, float, float]:
        if self.offset_x == 0.0 and self.offset_y == 0.0 and self.offset_z == 0.0:
            return transform.tx, transform.ty, transform.tz
        m = transform.matrix
        ox, oy, oz = self.offset_x, self.offset_y, self.offset_z
        return (
            float(m[0, 0] * ox + m[0, 1] * oy + m[0, 2] * oz + m[0, 3]),
            float(m[1, 0] * ox + m[1, 1] * oy + m[1, 2] * oz + m[1, 3]),
            float(m[2, 0] * ox + m[2, 1] * oy + m[2, 2] * oz + m[2, 3]),
        )

    def bounding_radius(self, transform: Transform) -> float:
        if self.shape == 'sphere':
            return self.radius * max(abs(transform.sx), abs(transform.sy), abs(transform.sz))
        hx, hy, hz = self.half_x * abs(transform.sx), self.half_y * abs(transform.sy), self.half_z * abs(transform.sz)
        return math.sqrt(hx * hx + hy * hy + hz * hz)

    def get_world_aabb(self, transform: Transform) -> tuple[float, float, float, float, float, float]:
        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            r = self.bounding_radius(transform)
            return cx - r, cy - r, cz - r, cx + r, cy + r, cz + r
        return transform_aabb3d(
            self.offset_x - self.half_x, self.offset_y - self.half_y, self.offset_z - self.half_z,
            self.offset_x + self.half_x, self.offset_y + self.half_y, self.offset_z + self.half_z,
            transform.matrix,
        )

    def contains_point(self, px: float, py: float, pz: float, transform: Transform) -> bool:
        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            return point_in_sphere(px, py, pz, cx, cy, cz, self.bounding_radius(transform))
        return point_in_aabb3d(px, py, pz, *self.get_world_aabb(transform))

    def raycast(self, ox: float, oy: float, oz: float, dx: float, dy: float, dz: float, transform: Transform) -> tuple[bool, float]:
        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            return ray_intersects_sphere(ox, oy, oz, dx, dy, dz, cx, cy, cz, self.bounding_radius(transform))
        return ray_intersects_aabb3d(ox, oy, oz, dx, dy, dz, *self.get_world_aabb(transform))

    def collide(self, self_tf: Transform, other: Collider3D, other_tf: Transform) -> tuple[bool, float, float, float, float]:
        c1x, c1y, c1z = self.world_center(self_tf)
        c2x, c2y, c2z = other.world_center(other_tf)
        r1, r2 = self.bounding_radius(self_tf), other.bounding_radius(other_tf)

        if not broadphase_spheres(c1x, c1y, c1z, r1, c2x, c2y, c2z, r2):
            return False, 0.0, 0.0, 0.0, 0.0

        if self.shape == 'sphere' and other.shape == 'sphere':
            return collide_spheres(c1x, c1y, c1z, r1, c2x, c2y, c2z, r2)
        if self.shape == 'sphere':
            return collide_sphere_aabb3d(c1x, c1y, c1z, r1, *other.get_world_aabb(other_tf))
        if other.shape == 'sphere':
            hit, nx, ny, nz, pen = collide_sphere_aabb3d(c2x, c2y, c2z, r2, *self.get_world_aabb(self_tf))
            return hit, -nx, -ny, -nz, pen

        box1, box2 = self.get_world_aabb(self_tf), other.get_world_aabb(other_tf)
        if not broadphase_aabb3d(*box1, *box2):
            return False, 0.0, 0.0, 0.0, 0.0
        return collide_aabb3d(*box1, *box2)
