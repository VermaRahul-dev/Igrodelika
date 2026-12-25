"""Core 2D/3D math, transforms, rigid-body kinematics, and collision primitives."""

from __future__ import annotations

from . import geometry2d, geometry3d
from .collider2d import Collider2D
from .collider3d import Collider3D
from .geometry2d import (
    broadphase_circles,
    collide_circle_aabb,
    collide_circle_polygon,
    collide_circles,
    collide_polygons_concave,
    collide_polygons_sat,
    get_polygon_axes,
    lines_intersect,
    point_in_polygon,
    project_polygon,
    reflect_vector,
    convex_hull_2d,
    polygon_from_alpha_mask,
)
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
    reflect_vector3d,
    transform_aabb3d,
)
from .rigid_body import RigidBody
from .transform import DIRTY_POS, DIRTY_TRANSFORM, Transform

__all__ = [
    # Modules
    'geometry2d',
    'geometry3d',
    # Transforms, Physics & Colliders
    'DIRTY_POS',
    'DIRTY_TRANSFORM',
    'Transform',
    'RigidBody',
    'Collider2D',
    'Collider3D',
    # 2D Geometry
    'broadphase_circles',
    'collide_circle_aabb',
    'collide_circle_polygon',
    'collide_circles',
    'collide_polygons_concave',
    'collide_polygons_sat',
    'get_polygon_axes',
    'lines_intersect',
    'point_in_polygon',
    'project_polygon',
    'reflect_vector',
    'convex_hull_2d',
    'polygon_from_alpha_mask',
    # 3D Geometry
    'broadphase_aabb3d',
    'broadphase_spheres',
    'collide_aabb3d',
    'collide_sphere_aabb3d',
    'collide_spheres',
    'point_in_aabb3d',
    'point_in_sphere',
    'ray_intersects_aabb3d',
    'ray_intersects_sphere',
    'reflect_vector3d',
    'transform_aabb3d',
]
