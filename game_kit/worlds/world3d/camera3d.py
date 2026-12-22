"""3D simulation camera with entity attachment, view modes, smooth follow, obstacle avoidance, and screen overlays."""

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
        fov: float = 65.0,
        eye_height_ratio: float = 0.93,
        eye_forward_offset: float = 0.0,
        hide_target_in_fp: bool = True,
        distance: float = 2.6,
        shoulder_offset: float = 0.35,
        min_distance: float = 0.45,
        wall_margin: float = 0.25,
        floor_margin: float = 0.25,
        smooth_speed: float = 12.0,
        sync_target_yaw: bool | None = None,
        min_pitch: float = -80.0,
        max_pitch: float = 85.0,
        overlay_shader: str = "",
        overlay_color: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
        overlay_uniforms: dict[str, Any] | None = None,
    ) -> None:
        self.mode: str = str(mode).strip().lower()
        self.target: Any = target

        self.x: float = float(position[0])
        self.y: float = float(position[1])
        self.z: float = float(position[2])
        self.yaw: float = float(yaw)
        self.pitch: float = float(pitch)
        self.fov: float = float(fov)

        self.eye_height_ratio: float = float(eye_height_ratio)
        self.eye_forward_offset: float = float(eye_forward_offset)
        self.hide_target_in_fp: bool = bool(hide_target_in_fp)
        self.distance: float = max(0.2, float(distance))
        self.shoulder_offset: float = float(shoulder_offset)
        self.min_distance: float = max(0.1, float(min_distance))
        self.wall_margin: float = max(0.0, float(wall_margin))
        self.floor_margin: float = max(0.05, float(floor_margin))
        self.smooth_speed: float = max(0.0, float(smooth_speed))
        self.sync_target_yaw: bool | None = sync_target_yaw
        self.min_pitch: float = float(min_pitch)
        self.max_pitch: float = float(max_pitch)

        # Post-process overlay settings (e.g. security camera scanlines, sniper scope, visor tint)
        self.overlay_shader: str = str(overlay_shader or "")
        self.overlay_color: tuple[float, float, float, float] = (
            float(overlay_color[0]),
            float(overlay_color[1]),
            float(overlay_color[2]),
            float(overlay_color[3]) if len(overlay_color) >= 4 else 1.0,
        )
        self.overlay_uniforms: dict[str, Any] = dict(overlay_uniforms) if isinstance(overlay_uniforms, dict) else {}

        self._smooth_pos: list[float] | None = None
        self._hidden_target: Any = None

    def _restore_hidden_target(self) -> None:
        if self._hidden_target is not None:
            if not getattr(self._hidden_target, "destroyed", False):
                self._hidden_target.visible = True
            self._hidden_target = None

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

    @property
    def forward_vector(self) -> tuple[float, float, float]:
        """3D unit look direction vector (dx, dy, dz) incorporating both yaw and pitch."""
        yaw_rad = math.radians(self.yaw)
        pitch_rad = math.radians(self.pitch)
        cp = math.cos(pitch_rad)
        return (
            math.sin(yaw_rad) * cp,
            math.sin(pitch_rad),
            -math.cos(yaw_rad) * cp,
        )

    def rotate(self, delta_yaw: float, delta_pitch: float = 0.0) -> None:
        """Adjust camera yaw and clamped pitch by delta degrees."""
        self.yaw = (self.yaw + float(delta_yaw)) % 360.0
        self.pitch = max(self.min_pitch, min(self.max_pitch, self.pitch + float(delta_pitch)))

    def set_mode(self, mode: str) -> None:
        """Switch camera mode ('first_person', 'third_person', 'orbit', 'free')."""
        self.mode = str(mode).strip().lower()
        self._smooth_pos = None
        if self.mode != "first_person":
            self._restore_hidden_target()

    def attach(self, target: Any, *, mode: str | None = None, align_yaw: bool = True) -> None:
        """Attach camera to a target entity and optionally align yaw with the entity's facing."""
        if self._hidden_target is not None and self._hidden_target is not target:
            self._restore_hidden_target()
        self.target = target
        self._smooth_pos = None
        if mode is not None:
            self.mode = str(mode).strip().lower()
        if self.mode != "first_person":
            self._restore_hidden_target()

        if self.target is not None and align_yaw:
            self.yaw = (180.0 - float(self.target.ry)) % 360.0

    def _compute_target_heights(self) -> tuple[float, float]:
        """Estimate eye height and shoulder pivot height from target's active collider."""
        col = getattr(self.target, "collider", None)
        if col is not None:
            _x0, y0, _z0, _x1, y1, _z1 = col.get_world_aabb(self.target.transform)
            h = max(0.4, y1 - y0)
            return h * self.eye_height_ratio, h * 0.72
        return 1.58, 1.20

    def _clamp_above_surfaces(self, world: Any, min_base_y: float | None = None) -> None:
        """Ensure camera never dips below ground_y, target floor level, or terrain height."""
        floor_y = -1e9
        if min_base_y is not None:
            floor_y = max(floor_y, float(min_base_y))
        if world is not None:
            gy = getattr(world, "ground_y", None)
            if gy is not None:
                floor_y = max(floor_y, float(gy))
            ray_fn = getattr(world, "raycast_world", None) or getattr(world, "raycast_environment", None)
            if callable(ray_fn):
                hit_down = ray_fn((self.x, self.y + 1.2, self.z), (0.0, -1.0, 0.0), max_distance=1.2 + self.floor_margin)
                if hit_down is not None:
                    surf_y = (self.y + 1.2) - float(hit_down)
                    floor_y = max(floor_y, surf_y)

        if floor_y > -1e8:
            self.y = max(self.y, floor_y + self.floor_margin)

    def update(self, dt: float, world: Any = None) -> None:
        """Recompute camera world position from target transform, mode, smooth damping, and world obstacles."""
        if self.target is None or self.mode == "free":
            self._restore_hidden_target()
            if self.mode == "free" and world is not None:
                gy = getattr(world, "ground_y", None)
                if gy is not None:
                    self.y = max(self.y, float(gy) + 0.15)
            return

        if self.target.destroyed:
            self._restore_hidden_target()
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
            if self.hide_target_in_fp:
                if self._hidden_target is not None and self._hidden_target is not self.target:
                    self._restore_hidden_target()
                if getattr(self.target, "visible", True):
                    self.target.visible = False
                    self._hidden_target = self.target
            else:
                self._restore_hidden_target()

            self.x = tx + fx * self.eye_forward_offset
            self.y = ty + eye_h
            self.z = tz + fz * self.eye_forward_offset
            return

        self._restore_hidden_target()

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
            ray_fn = getattr(world, "raycast_world", None) or getattr(world, "raycast_environment", None)
            wall_dist = ray_fn(origin, (dir_x, dir_y, dir_z), max_distance=self.distance)
            if wall_dist is not None:
                safe_dist = max(self.min_distance, wall_dist - self.wall_margin)

        self.x = origin[0] + dir_x * safe_dist
        self.y = origin[1] + dir_y * safe_dist
        self.z = origin[2] + dir_z * safe_dist
        self._clamp_above_surfaces(world, min_base_y=ty)
