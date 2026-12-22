"""3D collision resolver handling static AABBs, terrain triangle meshes, doors, pushables, and world raycasts."""

from __future__ import annotations

import math
from typing import Any

from game_kit.world.collision_resolver import BaseCollisionResolver
from math_kit import Collider3D, Transform
from math_kit.geometry3d import ray_intersects_aabb3d

AABB3D = tuple[float, float, float, float, float, float]


class CollisionResolver3D(BaseCollisionResolver):
    """3D physics collision & raycast solver attached to `World3D`."""

    def __init__(
        self,
        world: Any,
        *,
        max_slope_angle: float = 50.0,
        step_height: float = 0.45,
    ) -> None:
        super().__init__(world)
        self.static_colliders: list[AABB3D] = []
        self.static_mesh_colliders: list[tuple[Collider3D, Transform]] = []
        self.max_slope_angle: float = float(max_slope_angle)
        self.step_height: float = float(step_height)

    def clear(self) -> None:
        super().clear()
        self.static_colliders.clear()
        self.static_mesh_colliders.clear()

    def add_static_collider(
        self,
        min_x: float,
        min_y: float,
        min_z: float,
        max_x: float,
        max_y: float,
        max_z: float,
    ) -> AABB3D:
        """Register an immovable world-space AABB obstacle."""
        box: AABB3D = (
            min(float(min_x), float(max_x)),
            min(float(min_y), float(max_y)),
            min(float(min_z), float(max_z)),
            max(float(min_x), float(max_x)),
            max(float(min_y), float(max_y)),
            max(float(min_z), float(max_z)),
        )
        self.static_colliders.append(box)
        return box

    def add_static_mesh_collider(self, model: Any, transform: Transform) -> Collider3D:
        """Register a static triangle-mesh collider for terrain, slopes, ramps, or complex geometry."""
        col = Collider3D.from_mesh(model)
        self.static_mesh_colliders.append((col, transform))
        return col

    # ------------------------------------------------------------------ #
    #  Environment Resolution (AABBs, Terrain Meshes, Ground Plane)
    # ------------------------------------------------------------------ #

    def resolve_environment(self) -> None:
        """Resolve all active 3D entities against static AABBs, mesh colliders, and ground_y."""
        for ent in self.world.entities:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            if not isinstance(col, Collider3D) or col.is_trigger:
                continue
            self.push_entity_out_of_environment(ent, col)

    def _apply_surface_resolution(
        self,
        ent: Any,
        rb: Any,
        nx: float,
        ny: float,
        nz: float,
        pen: float,
        min_slope_ny: float,
    ) -> None:
        """Separate entity from surface; climb walkable slopes along Y, slide along steep walls."""
        if ny >= min_slope_ny:
            ent.transform.ty += pen / max(ny, 0.25)
            if rb is not None:
                if rb.speed_y < 0.0:
                    rb.speed_y = 0.0
                ent.props["grounded"] = True
        else:
            ent.transform.tx += nx * pen
            ent.transform.ty += ny * pen
            ent.transform.tz += nz * pen
            if rb is not None:
                vn = rb.speed_x * nx + rb.speed_y * ny + rb.speed_z * nz
                if vn < 0.0:
                    rest = float(ent.props.get("restitution", rb.restitution))
                    if rest > 0.0:
                        rb.reflect_velocity_3d(nx, ny, nz, restitution=rest)
                    else:
                        rb.speed_x -= vn * nx
                        rb.speed_y -= vn * ny
                        rb.speed_z -= vn * nz

    def push_entity_out_of_environment(
        self,
        entity: Any,
        col: Collider3D | None = None,
    ) -> None:
        """Push dynamic/kinematic entity out of static AABBs, terrain meshes, and ground plane."""
        if col is None:
            raw_col = getattr(entity, "collider", None)
            if not isinstance(raw_col, Collider3D) or raw_col.is_trigger:
                return
            col = raw_col

        entity.props["grounded"] = False
        rb = getattr(entity, "rigid_body", None)
        if rb is None and not getattr(entity, "props", {}).get("check_env", False):
            return

        max_slope = float(getattr(entity, "props", {}).get("max_slope_angle", self.max_slope_angle))
        min_slope_ny = math.cos(math.radians(max_slope))
        step_h = float(getattr(entity, "props", {}).get("step_height", self.step_height))

        # 1. Static AABB colliders (walls, boxes, stairs)
        horiz_speed = math.hypot(rb.speed_x, rb.speed_z) if rb is not None else 0.0
        for box in self.static_colliders:
            hit, nx, ny, nz, pen = col.collide_aabb(entity.transform, box)
            if not hit or not (pen > 0.0):
                continue

            # Step-up check for stairs / low ledges (only when actively moving horizontally)
            if min_slope_ny > ny and step_h > 0.0 and horiz_speed > 0.08:
                ent_box = col.get_world_aabb(entity.transform)
                step_delta = box[4] - ent_box[1]
                if step_delta > 0.0 and (step_h - step_delta) >= 0.0:
                    entity.transform.ty += step_delta + 1e-3
                    if rb is not None and 0.0 > rb.speed_y:
                        rb.speed_y = 0.0
                    entity.props["grounded"] = True
                    continue

            self._apply_surface_resolution(entity, rb, nx, ny, nz, pen, min_slope_ny)

        # 2. Static triangle-mesh colliders (terrain, mountains, ramps)
        for mesh_col, mesh_tf in self.static_mesh_colliders:
            hit, nx, ny, nz, pen = col.collide(entity.transform, mesh_col, mesh_tf)
            if hit and pen > 0.0:
                self._apply_surface_resolution(entity, rb, nx, ny, nz, pen, min_slope_ny)

        # 3. Global ground_y plane fallback
        ground_y = getattr(self.world, "ground_y", None)
        if ground_y is not None:
            ent_box = col.get_world_aabb(entity.transform)
            if ground_y > ent_box[1]:
                pen = ground_y - ent_box[1]
                self._apply_surface_resolution(entity, rb, 0.0, 1.0, 0.0, pen, min_slope_ny)

    # ------------------------------------------------------------------ #
    #  Entity-to-Entity 3D Resolution (Doors, Dynamic Pairs, Pushables)
    # ------------------------------------------------------------------ #

    def _resolve_dynamic_vs_door(
        self,
        dyn: Any,
        kin: Any,
        nx: float,
        ny: float,
        nz: float,
        pen: float,
    ) -> None:
        """Push dynamic entity horizontally out of doors so revolving/lift doors never launch actors upward."""
        horiz = math.hypot(nx, nz)
        if horiz > 1e-5:
            nx, ny, nz = nx / horiz, 0.0, nz / horiz
        else:
            dx = float(dyn.transform.tx) - float(kin.transform.tx)
            dz = float(dyn.transform.tz) - float(kin.transform.tz)
            rad = math.radians(float(kin.transform.ry))
            dnx, dnz = math.sin(rad), math.cos(rad)
            sign = 1.0 if (dx * dnx + dz * dnz) >= 0.0 else -1.0
            nx, ny, nz = dnx * sign, 0.0, dnz * sign

        dyn.transform.tx += nx * pen
        dyn.transform.ty += ny * pen
        dyn.transform.tz += nz * pen

        rb = dyn.rigid_body
        if rb is not None:
            vn = rb.speed_x * nx + rb.speed_y * ny + rb.speed_z * nz
            if 0.0 > vn:
                rb.speed_x -= nx * vn
                rb.speed_y -= ny * vn
                rb.speed_z -= nz * vn

        self.push_entity_out_of_environment(dyn)

    @staticmethod
    def separate_3d(
        a: Any,
        rb_a: Any,
        b: Any,
        rb_b: Any,
        nx: float,
        ny: float,
        nz: float,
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
            a.transform.tz += nz * share_a
            rest_a = float(a.props.get("restitution", 0.0)) if hasattr(a, "props") else 0.0
            rb_a.reflect_velocity_3d(nx, ny, nz, restitution=rest_a)

        if inv_b > 0.0:
            share_b = pen * (inv_b / total_inv)
            b.transform.tx -= nx * share_b
            b.transform.ty -= ny * share_b
            b.transform.tz -= nz * share_b
            rest_b = float(b.props.get("restitution", 0.0)) if hasattr(b, "props") else 0.0
            rb_b.reflect_velocity_3d(-nx, -ny, -nz, restitution=rest_b)

    def resolve_entities(self) -> None:
        """Resolve doors horizontally, then dynamic pairs, then kinematic pushables."""
        items = [
            e for e in self.world.entities
            if not getattr(e, "destroyed", False) and isinstance(getattr(e, "collider", None), Collider3D)
        ]
        n = len(items)

        # 1. Pre-pass: all doors resolve horizontally before general pair separation
        for i in range(n):
            a = items[i]
            if a.destroyed:
                continue
            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed:
                    continue
                is_a_door = getattr(a, "door_type", None) is not None
                is_b_door = getattr(b, "door_type", None) is not None
                if not (is_a_door or is_b_door):
                    continue

                dyn = b if is_a_door else a
                kin = a if is_a_door else b
                if dyn.rigid_body is None or kin.rigid_body is not None:
                    continue

                hit, nx, ny, nz, pen = dyn.collider.collide(dyn.transform, kin.collider, kin.transform)
                if hit and pen > 0.0 and not (dyn.collider.is_trigger or kin.collider.is_trigger):
                    self._resolve_dynamic_vs_door(dyn, kin, nx, ny, nz, pen)

        # 2. Dynamic vs dynamic / static-non-door pairs
        for i in range(n):
            a = items[i]
            if a.destroyed:
                continue
            rb_a = getattr(a, "rigid_body", None)
            col_a: Collider3D = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed:
                    continue
                rb_b = getattr(b, "rigid_body", None)
                if rb_a is None and rb_b is None:
                    continue

                col_b: Collider3D = b.collider
                hit, nx, ny, nz, pen = col_a.collide(a.transform, col_b, b.transform)
                if not hit:
                    continue

                is_trigger = bool(col_a.is_trigger or col_b.is_trigger)
                is_door_pair = getattr(a, "door_type", None) is not None or getattr(b, "door_type", None) is not None
                if not is_trigger and not is_door_pair and pen > 0.0:
                    self.separate_3d(a, rb_a, b, rb_b, nx, ny, nz, pen)

                self.dispatch_collision(a, b, (nx, ny, nz), pen, is_trigger)

        # 3. Kinematic-vs-kinematic pushable entities
        for i in range(n):
            a = items[i]
            if a.destroyed or a.rigid_body is not None:
                continue
            col_a = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed or b.rigid_body is not None:
                    continue
                col_b = b.collider

                hit, nx, ny, nz, pen = col_a.collide(a.transform, col_b, b.transform)
                if not hit:
                    continue

                is_trigger = bool(col_a.is_trigger or col_b.is_trigger)
                if not is_trigger and pen > 0.0:
                    push_a = bool(a.props.get("pushable", False))
                    push_b = bool(b.props.get("pushable", False))

                    if push_b and not push_a:
                        b.transform.tx -= nx * pen
                        b.transform.ty -= ny * pen
                        b.transform.tz -= nz * pen
                        self.push_entity_out_of_environment(b)
                    elif push_a and not push_b:
                        a.transform.tx += nx * pen
                        a.transform.ty += ny * pen
                        a.transform.tz += nz * pen
                        self.push_entity_out_of_environment(a)
                    else:
                        half = pen * 0.5
                        a.transform.tx += nx * half
                        a.transform.ty += ny * half
                        a.transform.tz += nz * half
                        b.transform.tx -= nx * half
                        b.transform.ty -= ny * half
                        b.transform.tz -= nz * half
                        self.push_entity_out_of_environment(a)
                        self.push_entity_out_of_environment(b)

                self.dispatch_collision(a, b, (nx, ny, nz), pen, is_trigger)

        for entity in items:
            if entity.rigid_body is not None:
                self.push_entity_out_of_environment(entity)

    # ------------------------------------------------------------------ #
    #  3D Raycasting (Entities, Environment AABBs, Terrain Meshes, Doors)
    # ------------------------------------------------------------------ #

    def raycast(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
        *,
        include_triggers: bool = False,
    ) -> tuple[Any, float, tuple[float, float, float]] | None:
        """Cast a 3D ray against all active entities with `Collider3D` and return closest hit."""
        best_hit: tuple[Any, float, tuple[float, float, float]] | None = None
        best_dist = float(max_distance)
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])

        for entity in self.world.entities:
            if entity.destroyed:
                continue
            col = entity.collider
            if not isinstance(col, Collider3D):
                continue
            if col.is_trigger and not include_triggers:
                continue

            hit, dist = col.raycast(ox, oy, oz, dx, dy, dz, entity.transform)
            if hit and best_dist > dist >= 0.0:
                best_dist = dist
                best_hit = (entity, dist, (0.0, 1.0, 0.0))

        return best_hit

    def raycast_environment(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
    ) -> float | None:
        """Return distance to the closest static world AABB hit along ray, or None."""
        best_dist = float(max_distance)
        found = False
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])

        for box in self.static_colliders:
            hit, dist = ray_intersects_aabb3d(ox, oy, oz, dx, dy, dz, *box)
            if hit and best_dist > dist >= 0.0:
                best_dist = dist
                found = True

        return best_dist if found else None

    def raycast_world(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
    ) -> float | None:
        """Unified environment raycast checking static AABBs, terrain mesh colliders, and solid doors."""
        best_dist = float(max_distance)
        found = False
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])

        for box in self.static_colliders:
            hit, dist = ray_intersects_aabb3d(ox, oy, oz, dx, dy, dz, *box)
            if hit and best_dist > dist >= 0.0:
                best_dist = dist
                found = True

        for mesh_col, mesh_tf in self.static_mesh_colliders:
            hit, dist = mesh_col.raycast(ox, oy, oz, dx, dy, dz, mesh_tf)
            if hit and best_dist > dist >= 0.0:
                best_dist = dist
                found = True

        for entity in self.world.entities:
            if entity.destroyed or getattr(entity, "door_type", None) is None:
                continue
            col = getattr(entity, "collider", None)
            if not isinstance(col, Collider3D) or col.is_trigger:
                continue
            hit, dist = col.raycast(ox, oy, oz, dx, dy, dz, entity.transform)
            if hit and best_dist > dist >= 0.0:
                best_dist = dist
                found = True

        return best_dist if found else None


__all__ = [
    "AABB3D",
    "CollisionResolver3D",
]
