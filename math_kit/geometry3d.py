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

# ------------------------------------------------------------------ #
#  Triangle / Mesh Collision Helpers
# ------------------------------------------------------------------ #

def closest_point_on_triangle(
    px: float, py: float, pz: float,
    ax: float, ay: float, az: float,
    bx: float, by: float, bz: float,
    cx: float, cy: float, cz: float,
) -> tuple[float, float, float]:
    """Return closest point on triangle ABC to point P (Christer Ericson algorithm)."""
    abx, aby, abz = bx - ax, by - ay, bz - az
    acx, acy, acz = cx - ax, cy - ay, cz - az
    apx, apy, apz = px - ax, py - ay, pz - az

    d1 = abx * apx + aby * apy + abz * apz
    d2 = acx * apx + acy * apy + acz * apz
    if d1 <= 0.0 and d2 <= 0.0:
        return ax, ay, az

    bpx, bpy, bpz = px - bx, py - by, pz - bz
    d3 = abx * bpx + aby * bpy + abz * bpz
    d4 = acx * bpx + acy * bpy + acz * bpz
    if d3 >= 0.0 and d4 <= d3:
        return bx, by, bz

    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = d1 / (d1 - d3)
        return ax + v * abx, ay + v * aby, az + v * abz

    cpx, cpy, cpz = px - cx, py - cy, pz - cz
    d5 = abx * cpx + aby * cpy + abz * cpz
    d6 = acx * cpx + acy * cpy + acz * cpz
    if d6 >= 0.0 and d5 <= d6:
        return cx, cy, cz

    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = d2 / (d2 - d6)
        return ax + w * acx, ay + w * acy, az + w * acz

    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return bx + w * (cx - bx), by + w * (cy - by), bz + w * (cz - bz)

    denom = 1.0 / (va + vb + vc)
    v = vb * denom
    w = vc * denom
    return (
        ax + abx * v + acx * w,
        ay + aby * v + acy * w,
        az + abz * v + acz * w,
    )


def collide_sphere_triangle(
    cx: float, cy: float, cz: float, cr: float,
    ax: float, ay: float, az: float,
    bx: float, by: float, bz: float,
    tx: float, ty: float, tz: float,
    fnx: float, fny: float, fnz: float,
) -> tuple[bool, float, float, float, float]:
    """
    Exact sphere-to-triangle collision test.
    Returns (hit, nx, ny, nz, penetration), normal pointing from triangle to sphere.
    """
    qx, qy, qz = closest_point_on_triangle(cx, cy, cz, ax, ay, az, bx, by, bz, tx, ty, tz)
    dx = cx - qx
    dy = cy - qy
    dz = cz - qz
    dist_sq = dx * dx + dy * dy + dz * dz

    if dist_sq >= (cr * cr):
        return False, 0.0, 0.0, 0.0, 0.0

    dist = math.sqrt(dist_sq)
    if dist > 1e-7:
        inv = 1.0 / dist
        nx, ny, nz = dx * inv, dy * inv, dz * inv
        if nx * fnx + ny * fny + nz * fnz < -0.5:
            nx, ny, nz = fnx, fny, fnz
        return True, nx, ny, nz, cr - dist

    return True, fnx, fny, fnz, cr


def collide_aabb_triangle(
    min_x: float, min_y: float, min_z: float,
    max_x: float, max_y: float, max_z: float,
    ax: float, ay: float, az: float,
    bx: float, by: float, bz: float,
    tx: float, ty: float, tz: float,
    fnx: float, fny: float, fnz: float,
) -> tuple[bool, float, float, float, float]:
    """
    SAT + face-normal collision test between world AABB and triangle (A, B, T).
    Returns (hit, nx, ny, nz, penetration), normal pointing from triangle to AABB.
    """
    if max(ax, bx, tx) < min_x or min(ax, bx, tx) > max_x:
        return False, 0.0, 0.0, 0.0, 0.0
    if max(ay, by, ty) < min_y or min(ay, by, ty) > max_y:
        return False, 0.0, 0.0, 0.0, 0.0
    if max(az, bz, tz) < min_z or min(az, bz, tz) > max_z:
        return False, 0.0, 0.0, 0.0, 0.0

    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5
    cz = (min_z + max_z) * 0.5
    hx = (max_x - min_x) * 0.5
    hy = (max_y - min_y) * 0.5
    hz = (max_z - min_z) * 0.5

    v0x, v0y, v0z = ax - cx, ay - cy, az - cz
    v1x, v1y, v1z = bx - cx, by - cy, bz - cz
    v2x, v2y, v2z = tx - cx, ty - cy, tz - cz

    # 1. Triangle face normal axis
    r = hx * abs(fnx) + hy * abs(fny) + hz * abs(fnz)
    s = v0x * fnx + v0y * fny + v0z * fnz
    if abs(s) > r:
        return False, 0.0, 0.0, 0.0, 0.0
    min_pen = r - abs(s)
    best_nx, best_ny, best_nz = (fnx, fny, fnz) if s <= 0.0 else (-fnx, -fny, -fnz)

    # 2. AABB axes
    for lo, hi, half, ax_n in (
        (min(v0x, v1x, v2x), max(v0x, v1x, v2x), hx, (1.0, 0.0, 0.0)),
        (min(v0y, v1y, v2y), max(v0y, v1y, v2y), hy, (0.0, 1.0, 0.0)),
        (min(v0z, v1z, v2z), max(v0z, v1z, v2z), hz, (0.0, 0.0, 1.0)),
    ):
        if lo > half or hi < -half:
            return False, 0.0, 0.0, 0.0, 0.0
        pen_pos = half - lo
        pen_neg = hi + half
        pen, sign = (pen_pos, 1.0) if pen_pos < pen_neg else (pen_neg, -1.0)
        if pen < min_pen:
            min_pen = pen
            best_nx, best_ny, best_nz = ax_n[0] * sign, ax_n[1] * sign, ax_n[2] * sign

    # 3. 9 edge x axis cross products
    edges = (
        (v1x - v0x, v1y - v0y, v1z - v0z),
        (v2x - v1x, v2y - v1y, v2z - v1z),
        (v0x - v2x, v0y - v2y, v0z - v2z),
    )
    for ex, ey, ez in edges:
        if ez * ez + ey * ey > 1e-10:
            p0, p1, p2 = -v0y * ez + v0z * ey, -v1y * ez + v1z * ey, -v2y * ez + v2z * ey
            rad = hy * abs(ez) + hz * abs(ey)
            if min(p0, p1, p2) > rad or max(p0, p1, p2) < -rad:
                return False, 0.0, 0.0, 0.0, 0.0

        if ez * ez + ex * ex > 1e-10:
            p0, p1, p2 = v0x * ez - v0z * ex, v1x * ez - v1z * ex, v2x * ez - v2z * ex
            rad = hx * abs(ez) + hz * abs(ex)
            if min(p0, p1, p2) > rad or max(p0, p1, p2) < -rad:
                return False, 0.0, 0.0, 0.0, 0.0

        if ey * ey + ex * ex > 1e-10:
            p0, p1, p2 = -v0x * ey + v0y * ex, -v1x * ey + v1y * ex, -v2x * ey + v2y * ex
            rad = hx * abs(ey) + hy * abs(ex)
            if min(p0, p1, p2) > rad or max(p0, p1, p2) < -rad:
                return False, 0.0, 0.0, 0.0, 0.0

    # Prefer smooth triangle face normal on walkable slopes instead of sharp edge axis
    if fnx * best_nx + fny * best_ny + fnz * best_nz > 0.35:
        pen_fn = r - abs(s)
        if pen_fn <= min_pen * 1.35:
            return True, fnx, fny, fnz, pen_fn

    return True, best_nx, best_ny, best_nz, min_pen
