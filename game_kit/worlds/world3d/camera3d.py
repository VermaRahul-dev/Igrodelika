"""3D simulation camera with entity attachment, view modes, smooth follow, and obstacle avoidance."""

from __future__ import annotations

import math
from typing import Any


class Camera3D:
    """
    3D camera controller supporting `first_person`, `third_person`, `orbit`, and `free` modes.
    Can be attached to any `GameObject3D` and registered as `world.active_camera`.
    """

    def __init__(
        self,
        *,
        mode: str = "third_person",
        target: Any = None,
        position: tuple[float, float, float] = (0.0, 1.6, 4.0),
        yaw: float = 0.0,
        pitch: float = 0.0,
        eye_height_ratio: float = 0.90,
        eye_forward_offset: float = 0.25,
        distance: float = 2.6,
        shoulder_offset: float = 0.35,
        min_distance: float = 0.75,
        wall_margin: float = 0.25,
        smooth_speed: float = 12.0,
        sync_target_yaw: bool | None = None,
        min_pitch: float = -85.0,
        max_pitch: float = 85.0,
    ) -> None:
        self.mode: str = str(mode).strip().lower()
        self.target: Any = target

        self.x: float = float(position[0])
        self.y: float = float(position[1])
        self.z: float = float(position[2])
        self.yaw: float = float(yaw)
        self.pitch: float = float(pitch)

        self.eye_height_ratio: float = float(eye_height_ratio)
        self.eye_forward_offset: float = float(eye_forward_offset)
        self.distance: float = max(0.2, float(distance))
        self.shoulder_offset: float = float(shoulder_offset)
        self.min_distance: float = max(0.1, float(min_distance))
        self.wall_margin: float = max(0.0, float(wall_margin))
        self.smooth_speed: float = max(0.0, float(smooth_speed))
        self.sync_target_yaw: bool | None = sync_target_yaw
        self.min_pitch: float = float(min_pitch)
        self.max_pitch: float = float(max_pitch)

        self._smooth_pos: list[float] | None = None

    @property
    def position(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)

    @position.setter
    def position(self, value: tuple[float, float, float] | list[float]) -> None:
        self.x = float(value[0])
        self.y = float(value[1])
        self.z = float(value[2])
        self._smooth_pos = None

    @property
    def forward_xz(self) -> tuple[float, float]:
        """Horizontal forward direction (dx, dz) on the XZ plane based on camera yaw."""
        rad = math.radians(self.yaw)
        return (math.sin(rad), -math.cos(rad))

    @property
    def right_xz(self) -> tuple[float, float]:
        """Horizontal right direction (dx, dz) on the XZ plane based on camera yaw."""
        rad = math.radians(self.yaw)
        return (math.cos(rad), math.sin(rad))

    def rotate(self, delta_yaw: float, delta_pitch: float = 0.0) -> None:
        """Adjust camera yaw and clamped pitch by delta degrees."""
        self.yaw = (self.yaw + float(delta_yaw)) % 360.0
        self.pitch = max(self.min_pitch, min(self.max_pitch, self.pitch + float(delta_pitch)))

    def set_mode(self, mode: str) -> None:
        """Switch camera mode ('first_person', 'third_person', 'orbit', 'free')."""
        self.mode = str(mode).strip().lower()
        self._smooth_pos = None

    def attach(self, target: Any, *, mode: str | None = None, align_yaw: bool = True) -> None:
        """Attach camera to a target entity and optionally align yaw with the entity's facing."""
        self.target = target
        self._smooth_pos = None
        if mode is not None:
            self.mode = str(mode).strip().lower()

        if self.target is not None and align_yaw:
            self.yaw = (180.0 - float(self.target.ry)) % 360.0

    def _compute_target_heights(self) -> tuple[float, float]:
        """Estimate eye height and shoulder pivot height from target's active collider."""
        col = self.target.collider
        if col is not None:
            _x0, y0, _z0, _x1, y1, _z1 = col.get_world_aabb(self.target.transform)
            h = max(0.4, y1 - y0)
            return h * self.eye_height_ratio, h * 0.68
        return 1.55, 1.15

    def update(self, dt: float, world: Any = None) -> None:
        """Recompute camera world position from target transform, mode, smooth damping, and world obstacles."""
        if self.target is None or self.mode == "free":
            return

        if self.target.destroyed:
            self.target = None
            self._smooth_pos = None
            return

        should_sync = (
            self.sync_target_yaw
            if self.sync_target_yaw is not None
            else (self.mode in ("first_person", "third_person"))
        )
        if should_sync:
            self.target.ry = 180.0 - self.yaw

        fx, fz = self.forward_xz
        rx, rz = self.right_xz
        eye_h, pivot_h = self._compute_target_heights()
        tx = float(self.target.x)
        ty = float(self.target.y)
        tz = float(self.target.z)

        if self.mode == "first_person":
            self.x = tx + fx * self.eye_forward_offset
            self.y = ty + eye_h
            self.z = tz + fz * self.eye_forward_offset
            return

        raw_origin = (tx, ty + pivot_h, tz)
        if self._smooth_pos is None or dt <= 0.0 or self.smooth_speed <= 0.0:
            self._smooth_pos = [raw_origin[0], raw_origin[1], raw_origin[2]]
        else:
            alpha_xz = min(1.0, self.smooth_speed * dt)
            alpha_y = min(1.0, (self.smooth_speed * 0.45) * dt)
            self._smooth_pos[0] += (raw_origin[0] - self._smooth_pos[0]) * alpha_xz
            self._smooth_pos[1] += (raw_origin[1] - self._smooth_pos[1]) * alpha_y
            self._smooth_pos[2] += (raw_origin[2] - self._smooth_pos[2]) * alpha_xz

        origin = (self._smooth_pos[0], self._smooth_pos[1], self._smooth_pos[2])

        pitch_rad = math.radians(self.pitch)
        shoulder = self.shoulder_offset if self.mode == "third_person" else 0.0

        dir_x = -fx * math.cos(pitch_rad) + rx * (shoulder / self.distance)
        dir_y = -math.sin(pitch_rad)
        dir_z = -fz * math.cos(pitch_rad) + rz * (shoulder / self.distance)
        d_len = math.hypot(dir_x, dir_y, dir_z) or 1.0
        dir_x /= d_len
        dir_y /= d_len
        dir_z /= d_len

        safe_dist = self.distance
        if world is not None:
            wall_dist = world.raycast_environment(origin, (dir_x, dir_y, dir_z), max_distance=self.distance)
            if wall_dist is not None:
                safe_dist = max(self.min_distance, wall_dist - self.wall_margin)

        self.x = origin[0] + dir_x * safe_dist
        self.y = origin[1] + dir_y * safe_dist
        self.z = origin[2] + dir_z * safe_dist
