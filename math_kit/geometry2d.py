from __future__ import annotations

import math
import numpy as np


def point_in_polygon(px: float, py: float, poly: np.ndarray) -> bool:
    """
    Classic Ray-Casting test to determine whether point (px, py)
    lies inside any 2D polygon (convex or concave).
    """
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = float(poly[i][0]), float(poly[i][1])
        xj, yj = float(poly[j][0]), float(poly[j][1])

        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi):
            inside = not inside
        j = i

    return inside


def lines_intersect(
    p1: tuple[float, float] | np.ndarray,
    p2: tuple[float, float] | np.ndarray,
    p3: tuple[float, float] | np.ndarray,
    p4: tuple[float, float] | np.ndarray,
) -> bool:
    """Return True if line segment (p1-p2) intersects line segment (p3-p4)."""
    def ccw(a, b, c) -> bool:
        return (c[1] - a[1]) * (b[0] - a[0]) > (b[1] - a[1]) * (c[0] - a[0])

    return ccw(p1, p3, p4) != ccw(p2, p3, p4) and ccw(p1, p2, p3) != ccw(p1, p2, p4)


def get_polygon_axes(vertices: np.ndarray) -> list[tuple[float, float]]:
    """Compute unit edge normals (projection axes) for Separating Axis Theorem (SAT)."""
    axes: list[tuple[float, float]] = []
    n = len(vertices)
    for i in range(n):
        p1 = vertices[i]
        p2 = vertices[(i + 1) % n]
        nx = -(float(p2[1]) - float(p1[1]))
        ny = float(p2[0]) - float(p1[0])
        length = math.hypot(nx, ny)
        if length > 0.0:
            axes.append((nx / length, ny / length))
    return axes


def project_polygon(vertices: np.ndarray, axis: tuple[float, float]) -> tuple[float, float]:
    """Project polygon vertices onto a unit axis, returning (min_proj, max_proj)."""
    projs = vertices[:, 0] * axis[0] + vertices[:, 1] * axis[1]
    return float(np.min(projs)), float(np.max(projs))


def broadphase_circles(
    x1: float, y1: float, r1: float,
    x2: float, y2: float, r2: float,
) -> bool:
    """Fast squared-distance broadphase check between two circles without math.sqrt."""
    dx = x1 - x2
    dy = y1 - y2
    sum_r = r1 + r2
    return (dx * dx + dy * dy) < (sum_r * sum_r)


def collide_circles(
    x1: float, y1: float, r1: float,
    x2: float, y2: float, r2: float,
) -> tuple[bool, float, float, float]:
    """
    Exact circle-to-circle collision test.
    Returns (hit, normal_x, normal_y, penetration), with normal pointing from circle 2 to circle 1.
    """
    dx = x1 - x2
    dy = y1 - y2
    dist_sq = dx * dx + dy * dy
    sum_r = r1 + r2

    if dist_sq < (sum_r * sum_r):
        dist = math.sqrt(dist_sq)
        if dist > 0.0:
            return True, dx / dist, dy / dist, sum_r - dist
        return True, 0.0, 1.0, sum_r

    return False, 0.0, 0.0, 0.0


def collide_circle_aabb(
    cx: float, cy: float, cr: float,
    min_x: float, min_y: float, max_x: float, max_y: float,
) -> tuple[bool, float, float, float]:
    """
    Exact collision test between a circle (cx, cy, cr) and an axis-aligned bounding box (AABB).
    Returns (hit, normal_x, normal_y, penetration), with normal pointing from AABB to circle.
    """
    closest_x = max(min_x, min(cx, max_x))
    closest_y = max(min_y, min(cy, max_y))

    dx = cx - closest_x
    dy = cy - closest_y
    dist_sq = dx * dx + dy * dy

    if dist_sq < (cr * cr):
        dist = math.sqrt(dist_sq)
        if dist > 0.0:
            return True, dx / dist, dy / dist, cr - dist
        return True, 0.0, 1.0, cr

    return False, 0.0, 0.0, 0.0


def collide_circle_polygon(
    cx: float, cy: float, cr: float,
    poly: np.ndarray,
) -> tuple[bool, float, float, float]:
    """
    Exact collision test between a circle (cx, cy, cr) and any 2D polygon (convex or concave).
    Finds the closest edge and returns (hit, normal_x, normal_y, penetration).
    """
    if point_in_polygon(cx, cy, poly):
        mx = float(np.mean(poly[:, 0]))
        my = float(np.mean(poly[:, 1]))
        dx = cx - mx
        dy = cy - my
        dist = math.hypot(dx, dy)
        if dist > 0.0:
            return True, dx / dist, dy / dist, cr
        return True, 0.0, 1.0, cr

    min_dist_sq = float('inf')
    best_nx, best_ny = 0.0, 1.0
    cr_sq = cr * cr
    hit = False
    n = len(poly)

    for i in range(n):
        p1 = poly[i]
        p2 = poly[(i + 1) % n]
        ex = float(p2[0]) - float(p1[0])
        ey = float(p2[1]) - float(p1[1])
        edge_len_sq = ex * ex + ey * ey
        if edge_len_sq == 0.0:
            continue

        t = ((cx - float(p1[0])) * ex + (cy - float(p1[1])) * ey) / edge_len_sq
        t = max(0.0, min(1.0, t))

        dx = cx - (float(p1[0]) + t * ex)
        dy = cy - (float(p1[1]) + t * ey)
        dist_sq = dx * dx + dy * dy

        if dist_sq < cr_sq and dist_sq < min_dist_sq:
            min_dist_sq = dist_sq
            hit = True
            dist = math.sqrt(dist_sq)
            if dist > 0.0:
                best_nx = dx / dist
                best_ny = dist_y / dist if False else dy / dist
            else:
                best_nx, best_ny = 0.0, 1.0

    if hit:
        return True, best_nx, best_ny, cr - math.sqrt(min_dist_sq)

    return False, 0.0, 0.0, 0.0


def collide_polygons_sat(poly1: np.ndarray, poly2: np.ndarray) -> bool:
    """Fast overlap test between two CONVEX polygons using Separating Axis Theorem (SAT)."""
    for axis in get_polygon_axes(poly1) + get_polygon_axes(poly2):
        min1, max1 = project_polygon(poly1, axis)
        min2, max2 = project_polygon(poly2, axis)
        if max1 < min2 or max2 < min1:
            return False
    return True


def collide_polygons_concave(poly1: np.ndarray, poly2: np.ndarray) -> bool:
    """Exact overlap test between any two 2D polygons (including concave contours)."""
    n1 = len(poly1)
    n2 = len(poly2)

    for i in range(n1):
        a1, a2 = poly1[i], poly1[(i + 1) % n1]
        for j in range(n2):
            b1, b2 = poly2[j], poly2[(j + 1) % n2]
            if lines_intersect(a1, a2, b1, b2):
                return True

    return (
        point_in_polygon(float(poly1[0][0]), float(poly1[0][1]), poly2)
        or point_in_polygon(float(poly2[0][0]), float(poly2[0][1]), poly1)
    )


def reflect_vector(vx: float, vy: float, nx: float, ny: float) -> tuple[float, float]:
    """Reflect velocity vector (vx, vy) across a surface with unit normal (nx, ny)."""
    dot = vx * nx + vy * ny
    return vx - 2.0 * dot * nx, vy - 2.0 * dot * ny
