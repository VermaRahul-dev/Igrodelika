"""Modular headless 2D & 2.5D simulation world composed of Environment2D, Camera2D, and CollisionResolver2D."""

from __future__ import annotations

from typing import Any

from game_kit.world.world import World
from game_kit.worlds.world2d.camera2d import Camera2D
from game_kit.worlds.world2d.collision_resolver import CollisionResolver2D
from game_kit.worlds.world2d.environment2d import Environment2D


class World2D(World):
    """
    Lightweight coordinator for 2D / 2.5D simulation worlds.

    Delegates specialized responsibilities to composable modules:
    - `self.environment`: gravity, wind, ambient light, parallax layers, optional `TileMap`.
    - `self.collision_resolver`: `CollisionResolver2D` (AABBs, 2.5D lane depth, `point_cast`).
    - `self.active_camera`: `Camera2D` (follow, arena_lock, dual_target, auto_scroll, shake).
    """

    def __init__(
        self,
        *,
        mode: str = "platformer",
        gravity: tuple[float, float] = (0.0, -980.0),
        ground_y: float | None = None,
        lane_tolerance: float | None = None,
        team_count: int = 2,
        selection_enabled: bool = False,
        time_scale: float = 1.0,
        paused: bool = False,
    ) -> None:
        self.environment = Environment2D(
            mode=mode,
            gravity=gravity,
            ground_y=ground_y,
            lane_tolerance=lane_tolerance,
        )
        self.active_camera: Camera2D | None = Camera2D()
        self.debug_colliders: bool = False

        super().__init__(
            team_count=team_count,
            selection_enabled=selection_enabled,
            time_scale=time_scale,
            paused=paused,
        )

    def _create_collision_resolver(self) -> CollisionResolver2D:
        return CollisionResolver2D(self, lane_tolerance=self.environment.lane_tolerance)

    # --- Convenient proxies for Scene2DRenderer & CollisionResolver2D ---

    @property
    def camera(self) -> Camera2D | None:
        return self.active_camera

    @camera.setter
    def camera(self, value: Camera2D | None) -> None:
        self.active_camera = value

    @property
    def parallax_layers(self) -> list[Any]:
        return self.environment.parallax_layers

    @property
    def tile_map(self) -> Any:
        return self.environment.tile_map

    @tile_map.setter
    def tile_map(self, value: Any) -> None:
        self.environment.tile_map = value

    @property
    def ground_y(self) -> float | None:
        return self.environment.ground_y

    @ground_y.setter
    def ground_y(self, value: float | None) -> None:
        self.environment.ground_y = value

    @property
    def floor_bounds(self) -> tuple[float, float] | None:
        return self.environment.floor_bounds

    @floor_bounds.setter
    def floor_bounds(self, value: tuple[float, float] | None) -> None:
        self.environment.floor_bounds = value

    @property
    def lane_tolerance(self) -> float | None:
        return self.environment.lane_tolerance

    @property
    def debug_rects(self) -> list[tuple[float, float, float, float, tuple[float, float, float, float]]]:
        """Supply wireframe collider rectangles to `Scene2DRenderer` when `debug_colliders` is enabled."""
        if not self.debug_colliders:
            return []
        if isinstance(self.collision_resolver, CollisionResolver2D):
            return self.collision_resolver.get_debug_rects()
        return []

    def clear(
        self,
        *,
        entities: bool = True,
        queues: bool = True,
        reset_time: bool = True,
    ) -> None:
        super().clear(entities=entities, queues=queues, reset_time=reset_time)
        self.environment.clear()

    def update_world(self, dt: float) -> None:
        """Advance environment forces, entity simulation, and active 2D camera."""
        self.environment.apply_forces(self.entities, dt)

        for entity in list(self.entities):
            if not getattr(entity, "destroyed", False):
                entity.update(dt, self)

        if self.active_camera is not None:
            self.active_camera.update(dt, self)

    def shoot_at_screen(self, sx: float, sy: float, *, tag: str | None = None) -> list[Any]:
        """Helper for shooter / Duck Hunt games: convert screen click to world point and query hit entities."""
        if self.active_camera is not None:
            wx, wy = self.active_camera.screen_to_world(sx, sy)
        else:
            wx, wy = float(sx), float(sy)

        if isinstance(self.collision_resolver, CollisionResolver2D):
            return self.collision_resolver.point_cast(wx, wy, tag=tag)
        return []
