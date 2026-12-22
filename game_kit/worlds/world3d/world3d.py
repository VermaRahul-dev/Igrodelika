"""3D simulation world with Model catalog, cameras, declarative 3D geometry, collisions, and raycasting."""

from __future__ import annotations

import math
from typing import Any

from game_kit.world import World
from game_kit.worlds.world3d.camera3d import Camera3D
from game_kit.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D, Transform
from math_kit.geometry3d import ray_intersects_aabb3d

AABB3D = tuple[float, float, float, float, float, float]


class World3D(World):
    """Headless 3D simulation world built on top of `World`, `GameObject3D`, `Camera3D`, and `Collider3D`."""

    def __init__(
        self,
        *,
        ground_y: float | None = 0.0,
        gravity: float = 0.0,
        **world_kwargs: Any,
    ) -> None:
        super().__init__(**world_kwargs)
        self.lights: list[Any] = []
        self.ground_y: float | None = float(ground_y) if ground_y is not None else None
        self.gravity: float = float(gravity)
        self.models: dict[str, Any] = {}
        self.camera_config: dict[str, Any] = {}
        self.lighting_config: dict[str, Any] = {}
        self.static_colliders: list[AABB3D] = []
        self.static_models: list[
            tuple[Any, tuple[float, float, float], float, float, tuple[float, float, float]]
        ] = []

        self.god_camera: Camera3D = Camera3D(mode="free")
        self.active_camera: Camera3D = self.god_camera

        self.static_colliders: list[tuple[float, float, float, float, float, float]] = []
        self.static_mesh_colliders: list[tuple[Collider3D, Transform]] = []
        self.max_slope_angle: float = 50.0
        self.step_height: float = 0.45

    # ------------------------------------------------------------------ #
    #  Camera Management
    # ------------------------------------------------------------------ #

    def use_god_camera(self) -> Camera3D:
        """Switch active view back to the world's free god/spectator camera."""
        self.set_active_camera(self.god_camera)
        return self.god_camera

    def set_active_camera(self, camera: Camera3D) -> None:
        """Set active `Camera3D` for rendering."""
        self.active_camera = camera
        camera.update(0.0, self)

    def watch(
        self,
        target: Any,
        *,
        mode: str | None = None,
        align_yaw: bool = True,
    ) -> Camera3D | None:
        """Switch active view to an entity or entity ID (or back to `god_camera` if `None`)."""
        if target is None:
            return self.use_god_camera()

        ent = self.entities.get(target) if isinstance(target, str) else target
        if ent is None:
            return None

        if ent.camera is not None:
            ent.camera.attach(ent, mode=mode, align_yaw=align_yaw)
            self.set_active_camera(ent.camera)
            return ent.camera

        self.god_camera.attach(ent, mode=mode, align_yaw=align_yaw)
        self.set_active_camera(self.god_camera)
        return self.god_camera

    # ------------------------------------------------------------------ #
    #  Environment & Lifecycle
    # ------------------------------------------------------------------ #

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

    def clear(
        self,
        *,
        entities: bool = True,
        queues: bool = True,
        reset_time: bool = True,
    ) -> None:
        super().clear(entities=entities, queues=queues, reset_time=reset_time)
        if entities:
            self.models.clear()
            self.camera_config.clear()
            self.lighting_config.clear()
            self.static_colliders.clear()
            self.static_mesh_colliders.clear()
            self.static_models.clear()
            self.lights.clear()
            self.god_camera.target = None
            self.god_camera.mode = "free"
            self.active_camera = self.god_camera


    # ------------------------------------------------------------------ #
    #  Simulation Loop
    # ------------------------------------------------------------------ #

    def update(self, dt: float) -> None:
        """Advance simulation, physics, collisions, and update active camera."""
        super().update(dt)
        if self.active_camera is not None:
            self.active_camera.update(dt, self)

    def update_world(self, dt: float) -> None:
        """Apply optional world gravity and advance all active 3D entities."""
        for entity in list(self.entities):
            if entity.destroyed:
                continue
            if entity.rigid_body is not None and self.gravity != 0.0:
                entity.rigid_body.add_force(0.0, self.gravity * entity.rigid_body.mass, 0.0)
            entity.update(dt, self)

    # ------------------------------------------------------------------ #
    #  3D Environment Collision Resolution
    # ------------------------------------------------------------------ #

    def _apply_surface_resolution(
        self,
        ent: GameObject3D,
        rb: Any,
        nx: float,
        ny: float,
        nz: float,
        pen: float,
        min_slope_ny: float,
    ) -> None:
        """Separate entity from surface; climb walkable slopes along Y, slide along steep walls."""
        if ny >= min_slope_ny:
            # Walkable floor or gentle slope: push strictly along +Y so entity climbs smoothly
            ent.transform.ty += pen / max(ny, 0.25)
            if rb is not None:
                if rb.speed_y < 0.0:
                    rb.speed_y = 0.0
                # Optional ground state flag for jump/grounded checks
                ent.props["grounded"] = True
        else:
            # Steep wall or ceiling: push along contact normal and strip velocity into wall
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

    def _push_entity_out_of_environment(
        self,
        entity: GameObject3D,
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
        if self.ground_y is not None:
            ent_box = col.get_world_aabb(entity.transform)
            if self.ground_y > ent_box[1]:
                pen = self.ground_y - ent_box[1]
                self._apply_surface_resolution(entity, rb, 0.0, 1.0, 0.0, pen, min_slope_ny)

    def add_static_mesh_collider(self, model: Any, transform: Transform) -> Collider3D:
        """Register a static triangle-mesh collider for terrain, slopes, ramps, or complex geometry."""
        col = Collider3D.from_mesh(model)
        self.static_mesh_colliders.append((col, transform))
        return col

    def _resolve_environment_collisions(self) -> None:
        """Resolve all active entities against static AABB colliders, mesh colliders, and ground_y."""
        for ent in self.entities:
            if getattr(ent, "destroyed", False):
                continue
            col = getattr(ent, "collider", None)
            if not isinstance(col, Collider3D) or col.is_trigger:
                continue
            self._push_entity_out_of_environment(ent, col)

    def _resolve_dynamic_vs_kinematic(
        self,
        dyn: Any,
        kin: Any,
        nx: float,
        ny: float,
        nz: float,
        pen: float,
    ) -> None:
        """Push dynamic entity out of kinematic/static entity along (nx, ny, nz) and cancel inward velocity."""
        if getattr(kin, "door_type", None) is not None:
            # Doors must push actors strictly horizontally so revolving/lift doors never launch actors into upper floors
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

        self._push_entity_out_of_environment(dyn)


    def _resolve_entity_collisions(self) -> None:
        """Resolve doors before mixin so actors aren't launched vertically, then run standard 3D pairs."""
        items = [
            e for e in self.entities
            if not e.destroyed and isinstance(e.collider, Collider3D)
        ]
        n = len(items)

        # Pre-pass: all doors ('slide_up', 'revolving', 'swing', etc.) resolve horizontally before mixin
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
                    self._resolve_dynamic_vs_kinematic(dyn, kin, nx, ny, nz, pen)

        super()._resolve_entity_collisions()

        # Post-pass: kinematic-vs-kinematic pushable entities (where both have rigid_body is None)
        for i in range(n):
            a = items[i]
            if a.destroyed or a.rigid_body is not None:
                continue
            col_a: Collider3D = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed or b.rigid_body is not None:
                    continue
                col_b: Collider3D = b.collider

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
                        self._push_entity_out_of_environment(b)
                    elif push_a and not push_b:
                        a.transform.tx += nx * pen
                        a.transform.ty += ny * pen
                        a.transform.tz += nz * pen
                        self._push_entity_out_of_environment(a)
                    else:
                        half = pen * 0.5
                        a.transform.tx += nx * half
                        a.transform.ty += ny * half
                        a.transform.tz += nz * half
                        b.transform.tx -= nx * half
                        b.transform.ty -= ny * half
                        b.transform.tz -= nz * half
                        self._push_entity_out_of_environment(a)
                        self._push_entity_out_of_environment(b)

                self._dispatch_collision(a, b, (nx, ny, nz), pen, is_trigger)

        for entity in items:
            if entity.rigid_body is not None:
                self._push_entity_out_of_environment(entity)





    # ------------------------------------------------------------------ #
    #  3D Raycasting & Interactions
    # ------------------------------------------------------------------ #

    def raycast(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
        *,
        include_triggers: bool = False,
    ) -> tuple[GameObject3D, float, tuple[float, float, float]] | None:
        """Cast a 3D ray against all active entities with `Collider3D` and return closest hit."""
        best_hit: tuple[GameObject3D, float, tuple[float, float, float]] | None = None
        best_dist = float(max_distance)
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])

        for entity in self.entities:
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

    def toggle_nearest_door(self, actor: Any, max_distance: float = 2.6) -> Any:
        """Toggle the closest `Door3D` entity near `actor`."""
        if actor is None:
            return None
        from game_kit.worlds.world3d.door3d import Door3D

        best_door = None
        best_dist = float(max_distance)
        for ent in self.entities:
            if not isinstance(ent, Door3D) or ent.destroyed or ent.door_type == "revolving":
                continue
            ax, ay, az = ent.anchor_pos
            dist = math.hypot(ax - float(actor.x), az - float(actor.z))
            if abs(ay - float(actor.y)) <= ent.door_height and best_dist >= dist:
                best_dist = dist
                best_door = ent

        if best_door is not None:
            best_door.toggle()
        return best_door

#--------------------------------------------------------------
    