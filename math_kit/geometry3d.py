from __future__ import annotations

import math
import numpy as np


# ------------------------------------------------------------------ #
#  Point tests
# ------------------------------------------------------------------ #

def point_in_sphere(
    px: float, py: float, pz: float,
    cx: float, cy: float, cz: float, cr: float,
) -> bool:
    """Return True if point (px, py, pz) lies inside sphere (cx, cy, cz, cr)."""
    dx = px - cx
    dy = py - cy
    dz = pz - cz
    return (dx * dx + dy * dy + dz * dz) <= (cr * cr)


def point_in_aabb3d(
    px: float, py: float, pz: float,
    min_x: float, min_y: float, min_z: float,
    max_x: float, max_y: float, max_z: float,
) -> bool:
    """Return True if point (px, py, pz) lies inside 3D axis-aligned bounding box."""
    return (
        min_x <= px <= max_x
        and min_y <= py <= max_y
        and min_z <= pz <= max_z
    )


# ------------------------------------------------------------------ #
#  Broadphase & Exact Sphere / AABB3D Collisions
# ------------------------------------------------------------------ #

def broadphase_spheres(
    x1: float, y1: float, z1: float, r1: float,
    x2: float, y2: float, z2: float, r2: float,
) -> bool:
    """Fast squared-distance broadphase check between two spheres without math.sqrt."""
    dx = x1 - x2
    dy = y1 - y2
    dz = z1 - z2
    sum_r = r1 + r2
    return (dx * dx + dy * dy + dz * dz) < (sum_r * sum_r)


def collide_spheres(
    x1: float, y1: float, z1: float, r1: float,
    x2: float, y2: float, z2: float, r2: float,
) -> tuple[bool, float, float, float, float]:
    """
    Exact sphere-to-sphere collision test.
    Returns (hit, nx, ny, nz, penetration), with normal pointing from sphere 2 to sphere 1.
    """
    dx = x1 - x2
    dy = y1 - y2
    dz = z1 - z2
    dist_sq = dx * dx + dy * dy + dz * dz
    sum_r = r1 + r2

    if dist_sq < (sum_r * sum_r):
        dist = math.sqrt(dist_sq)
        if dist > 1e-8:
            inv = 1.0 / dist
            return True, dx * inv, dy * inv, dz * inv, sum_r - dist
        return True, 0.0, 1.0, 0.0, sum_r

    return False, 0.0, 0.0, 0.0, 0.0


def broadphase_aabb3d(
    min_x1: float, min_y1: float, min_z1: float,
    max_x1: float, max_y1: float, max_z1: float,
    min_x2: float, min_y2: float, min_z2: float,
    max_x2: float, max_y2: float, max_z2: float,
) -> bool:
    """Fast overlap check between two 3D AABBs."""
    return (
        max_x1 >= min_x2 and min_x1 <= max_x2
        and max_y1 >= min_y2 and min_y1 <= max_y2
        and max_z1 >= min_z2 and min_z1 <= max_z2
    )


def collide_aabb3d(
    min_x1: float, min_y1: float, min_z1: float,
    max_x1: float, max_y1: float, max_z1: float,
    min_x2: float, min_y2: float, min_z2: float,
    max_x2: float, max_y2: float, max_z2: float,
) -> tuple[bool, float, float, float, float]:
    """
    Exact 3D AABB-to-AABB collision test using Minimum Translation Vector (MTV).
    Returns (hit, nx, ny, nz, penetration), with normal pointing from box 2 to box 1.
    """
    overlap_x = min(max_x1, max_x2) - max(min_x1, min_x2)
    if overlap_x <= 0.0:
        return False, 0.0, 0.0, 0.0, 0.0

    overlap_y = min(max_y1, max_y2) - max(min_y1, min_y2)
    if overlap_y <= 0.0:
        return False, 0.0, 0.0, 0.0, 0.0

    overlap_z = min(max_z1, max_z2) - max(min_z1, min_z2)
    if overlap_z <= 0.0:
        return False, 0.0, 0.0, 0.0, 0.0

    c1x = (min_x1 + max_x1) * 0.5
    c2x = (min_x2 + max_x2) * 0.5
    c1y = (min_y1 + max_y1) * 0.5
    c2y = (min_y2 + max_y2) * 0.5
    c1z = (min_z1 + max_z1) * 0.5
    c2z = (min_z2 + max_z2) * 0.5

    if overlap_x <= overlap_y and overlap_x <= overlap_z:
        nx = 1.0 if c1x >= c2x else -1.0
        return True, nx, 0.0, 0.0, overlap_x
    if overlap_y <= overlap_z:
        ny = 1.0 if c1y >= c2y else -1.0
        return True, 0.0, ny, 0.0, overlap_y
    nz = 1.0 if c1z >= c2z else -1.0
    return True, 0.0, 0.0, nz, overlap_z


def collide_sphere_aabb3d(
    cx: float, cy: float, cz: float, cr: float,
    min_x: float, min_y: float, min_z: float,
    max_x: float, max_y: float, max_z: float,
) -> tuple[bool, float, float, float, float]:
    """
    Exact collision test between sphere (cx, cy, cz, cr) and 3D AABB.
    Returns (hit, nx, ny, nz, penetration), with normal pointing from AABB to sphere.
    """
    closest_x = max(min_x, min(cx, max_x))
    closest_y = max(min_y, min(cy, max_y))
    closest_z = max(min_z, min(cz, max_z))

    dx = cx - closest_x
    dy = cy - closest_y
    dz = cz - closest_z
    dist_sq = dx * dx + dy * dy + dz * dz

    if dist_sq < (cr * cr):
        dist = math.sqrt(dist_sq)
        if dist > 1e-8:
            inv = 1.0 / dist
            return True, dx * inv, dy * inv, dz * inv, cr - dist

        # Sphere center is inside the AABB: push out along the shallowest face
        d_left = cx - min_x
        d_right = max_x - cx
        d_bottom = cy - min_y
        d_top = max_y - cy
        d_back = cz - min_z
        d_front = max_z - cz

        min_pen = d_left
        nx, ny, nz = -1.0, 0.0, 0.0
        if d_right < min_pen:
            min_pen, nx, ny, nz = d_right, 1.0, 0.0, 0.0
        if d_bottom < min_pen:
            min_pen, nx, ny, nz = d_bottom, 0.0, -1.0, 0.0
        if d_top < min_pen:
            min_pen, nx, ny, nz = d_top, 0.0, 1.0, 0.0
        if d_back < min_pen:
            min_pen, nx, ny, nz = d_back, 0.0, 0.0, -1.0
        if d_front < min_pen:
            min_pen, nx, ny, nz = d_front, 0.0, 0.0, 1.0

        return True, nx, ny, nz, cr + min_pen

    return False, 0.0, 0.0, 0.0, 0.0


# ------------------------------------------------------------------ #
#  3D Raycasting & Vector Helpers
# ------------------------------------------------------------------ #

def ray_intersects_sphere(
    ox: float, oy: float, oz: float,
    dx: float, dy: float, dz: float,
    cx: float, cy: float, cz: float, cr: float,
) -> tuple[bool, float]:
    """
    Test ray (origin O, unit direction D) against sphere (C, cr).
    Returns (hit, distance_t >= 0).
    """
    ocx = ox - cx
    ocy = oy - cy
    ocz = oz - cz
    b = ocx * dx + ocy * dy + ocz * dz
    c = (ocx * ocx + ocy * ocy + ocz * ocz) - (cr * cr)
    disc = b * b - c
    if disc < 0.0:
        return False, 0.0
    sqrt_disc = math.sqrt(disc)
    t = -b - sqrt_disc
    if t < 0.0:
        t = -b + sqrt_disc
    if t >= 0.0:
        return True, t
    return False, 0.0


def ray_intersects_aabb3d(
    ox: float, oy: float, oz: float,
    dx: float, dy: float, dz: float,
    min_x: float, min_y: float, min_z: float,
    max_x: float, max_y: float, max_z: float,
) -> tuple[bool, float]:
    """
    Slab test for ray (origin O, direction D) against 3D AABB.
    Returns (hit, distance_t >= 0).
    """
    t_min = 0.0
    t_max = float('inf')

    for o, d, b_min, b_max in (
        (ox, dx, min_x, max_x),
        (oy, dy, min_y, max_y),
        (oz, dz, min_z, max_z),
    ):
        if abs(d) < 1e-8:
            if o < b_min or o > b_max:
                return False, 0.0
        else:
            inv_d = 1.0 / d
            t1 = (b_min - o) * inv_d
            t2 = (b_max - o) * inv_d
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > t_min:
                t_min = t1
            if t2 < t_max:
                t_max = t2
            if t_min > t_max:
                return False, 0.0

    return True, t_min


def transform_aabb3d(
    min_x: float, min_y: float, min_z: float,
    max_x: float, max_y: float, max_z: float,
    matrix4: np.ndarray,
) -> tuple[float, float, float, float, float, float]:
    """
    Transform a local 3D AABB by a 4x4 transformation matrix and return the new world AABB.
    """
    corners = np.array([
        [min_x, min_y, min_z, 1.0],
        [max_x, min_y, min_z, 1.0],
        [min_x, max_y, min_z, 1.0],
        [max_x, max_y, min_z, 1.0],
        [min_x, min_y, max_z, 1.0],
        [max_x, min_y, max_z, 1.0],
        [min_x, max_y, max_z, 1.0],
        [max_x, max_y, max_z, 1.0],
    ], dtype=np.float32)
    world = corners @ matrix4.T
    lo = world[:, :3].min(axis=0)
    hi = world[:, :3].max(axis=0)
    return (
        float(lo[0]), float(lo[1]), float(lo[2]),
        float(hi[0]), float(hi[1]), float(hi[2]),
    )


def reflect_vector3d(
    vx: float, vy: float, vz: float,
    nx: float, ny: float, nz: float,
) -> tuple[float, float, float]:
    """Reflect 3D velocity vector (vx, vy, vz) across a surface with unit normal (nx, ny, nz)."""
    dot = vx * nx + vy * ny + vz * nz
    return vx - 2.0 * dot * nx, vy - 2.0 * dot * ny, vz - 2.0 * dot * nz
