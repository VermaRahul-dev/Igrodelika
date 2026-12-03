from __future__ import annotations

import math
from typing import Any
import numpy as np

from math_kit.geometry2d import (
    broadphase_circles,
    collide_circle_aabb,
    collide_circle_polygon,
    collide_circles,
    collide_polygons_concave,
)


class TileCollisionSystem:
    """
    Thin collision adapter connecting TileGameObject and TileMap
    to the pure 2D geometry routines in math_kit.
    """

    @staticmethod
    def check_collision(obj1: Any, obj2: Any) -> tuple[bool, float, float, float]:
        """
        Universal collision check between two TileGameObject instances.
        Returns (hit, normal_x, normal_y, penetration), with normal pointing from obj2 to obj1.
        """
        t1 = getattr(obj1, 'bound_type', 'rect')
        t2 = getattr(obj2, 'bound_type', 'rect')
        if t1 == 'none' or t2 == 'none':
            return False, 0.0, 0.0, 0.0

        x1, y1 = obj1.center_xy
        r1 = obj1.bounding_radius
        x2, y2 = obj2.center_xy
        r2 = obj2.bounding_radius

        if t1 == 'circle' and t2 == 'circle':
            return collide_circles(x1, y1, r1, x2, y2, r2)

        if not broadphase_circles(x1, y1, r1, x2, y2, r2):
            return False, 0.0, 0.0, 0.0

        if t1 == 'circle' and t2 == 'rect' and abs(getattr(obj2, 'angle', 0.0)) < 1e-4:
            verts = obj2.get_world_polygon()
            return collide_circle_aabb(
                x1, y1, r1,
                float(np.min(verts[:, 0])), float(np.min(verts[:, 1])),
                float(np.max(verts[:, 0])), float(np.max(verts[:, 1])),
            )

        if t1 == 'rect' and t2 == 'circle' and abs(getattr(obj1, 'angle', 0.0)) < 1e-4:
            verts = obj1.get_world_polygon()
            hit, nx, ny, pen = collide_circle_aabb(
                x2, y2, r2,
                float(np.min(verts[:, 0])), float(np.min(verts[:, 1])),
                float(np.max(verts[:, 0])), float(np.max(verts[:, 1])),
            )
            return hit, -nx, -ny, pen

        if t1 == 'circle':
            return collide_circle_polygon(x1, y1, r1, obj2.get_world_polygon())

        if t2 == 'circle':
            hit, nx, ny, pen = collide_circle_polygon(x2, y2, r2, obj1.get_world_polygon())
            return hit, -nx, -ny, pen

        poly1 = obj1.get_world_polygon()
        poly2 = obj2.get_world_polygon()
        if collide_polygons_concave(poly1, poly2):
            dx, dy = x1 - x2, y1 - y2
            dist = math.hypot(dx, dy)
            sum_r = r1 + r2
            if dist > 0.0:
                return True, dx / dist, dy / dist, max(0.05, sum_r - dist)
            return True, 0.0, 1.0, max(0.05, sum_r)

        return False, 0.0, 0.0, 0.0

    @staticmethod
    def check_tilemap_walls(
        circle_obj: Any,
        tile_map: Any,
        *,
        domain: str = 'ground',
    ) -> list[tuple[int, int, float, float, float]]:
        """
        Check collision between a circular TileGameObject and impassable tiles in TileMap.
        Returns a list of contacts: [(row, col, normal_x, normal_y, penetration), ...].
        """
        cx, cy = circle_obj.center_xy
        cr = circle_obj.bounding_radius

        min_c = int(math.floor(cx - cr))
        max_c = int(math.floor(cx + cr))
        min_r = int(math.floor(cy - cr))
        max_r = int(math.floor(cy + cr))

        contacts: list[tuple[int, int, float, float, float]] = []

        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                if not tile_map.in_bounds(r, c):
                    continue
                if tile_map.is_passable(r, c, domain=domain, ignore_objects=True):
                    continue

                hit, nx, ny, pen = collide_circle_aabb(
                    cx, cy, cr,
                    float(c), float(r), float(c + 1), float(r + 1),
                )
                if hit:
                    contacts.append((r, c, nx, ny, pen))

        return contacts
