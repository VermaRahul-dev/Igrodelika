"""3D simulation world with Model catalog, cameras, declarative 3D geometry, and delegated collision resolution."""

from __future__ import annotations

import math
from typing import Any

from game_kit.world import World
from game_kit.worlds.world3d.camera3d import Camera3D
from game_kit.worlds.world3d.collision_resolver3d import AABB3D, CollisionResolver3D
from game_kit.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D, Transform


class World3D(World):
    """Headless 3D simulation world built on top of `World`, `GameObject3D`, `Camera3D`, and `CollisionResolver3D`."""

    collision_resolver: CollisionResolver3D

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
        self.static_models: list[
            tuple[Any, tuple[float, float, float], float, float, tuple[float, float, float]]
        ] = []

        self.god_camera: Camera3D = Camera3D(mode="free")
        self.active_camera: Camera3D = self.god_camera

    def _create_collision_resolver(self) -> CollisionResolver3D:
        return CollisionResolver3D(self)

    @property
    def static_colliders(self) -> list[AABB3D]:
        return self.collision_resolver.static_colliders

    @property
    def static_mesh_colliders(self) -> list[tuple[Collider3D, Transform]]:
        return self.collision_resolver.static_mesh_colliders

    @property
    def max_slope_angle(self) -> float:
        return self.collision_resolver.max_slope_angle

    @max_slope_angle.setter
    def max_slope_angle(self, value: float) -> None:
        self.collision_resolver.max_slope_angle = float(value)

    @property
    def step_height(self) -> float:
        return self.collision_resolver.step_height

    @step_height.setter
    def step_height(self, value: float) -> None:
        self.collision_resolver.step_height = float(value)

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
        return self.collision_resolver.add_static_collider(min_x, min_y, min_z, max_x, max_y, max_z)

    def add_static_mesh_collider(self, model: Any, transform: Transform) -> Collider3D:
        return self.collision_resolver.add_static_mesh_collider(model, transform)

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
    #  3D Raycasting & Interactions (Delegated to `collision_resolver`)
    # ------------------------------------------------------------------ #

    def raycast(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
        *,
        include_triggers: bool = False,
    ) -> tuple[GameObject3D, float, tuple[float, float, float]] | None:
        return self.collision_resolver.raycast(
            origin,
            direction,
            max_distance=max_distance,
            include_triggers=include_triggers,
        )

    def raycast_environment(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
    ) -> float | None:
        return self.collision_resolver.raycast_environment(origin, direction, max_distance=max_distance)

    def raycast_world(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
    ) -> float | None:
        return self.collision_resolver.raycast_world(origin, direction, max_distance=max_distance)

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

    #-------------------------------------------------------------------
    #
    #-------------------------------------------------------------------
    def sample_surface(
        self,
        xs: Any,
        zs: Any,
        *,
        mode: str = "surface",
        max_slope_deg: float = 48.0,
    ) -> tuple[Any, Any]:
        """Sample surface Y heights and valid placement mask for world-space (xs, zs) arrays."""
        from game_kit.worlds.world3d.samplers import SurfaceSampler3D

        return SurfaceSampler3D.sample_heights(
            self,
            xs,
            zs,
            mode=mode,
            max_slope_deg=max_slope_deg,
        )
