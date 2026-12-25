"""2D simulation camera with target follow, arena lock, dual-fighter framing, auto-scroll, shake, and screen overlays."""

from __future__ import annotations

import math
import random
from typing import Any


class Camera2D:
    """
    2D camera controller supporting `follow`, `arena_lock`, `dual_target`, `auto_scroll`, and `free` modes.

    Can be attached to any `GameObject2D` and registered as `world.active_camera`.
    """

    def __init__(
        self,
        *,
        mode: str = "follow",
        target: Any = None,
        secondary_target: Any = None,
        position: tuple[float, float] = (0.0, 0.0),
        zoom: float = 1.0,
        min_zoom: float = 0.5,
        max_zoom: float = 2.0,
        follow_offset: tuple[float, float] = (0.0, 40.0),
        deadzone: tuple[float, float] = (0.0, 0.0),
        smooth_speed: float = 10.0,
        scroll_speed: tuple[float, float] = (0.0, 0.0),
        world_bounds: tuple[float, float, float, float] | None = None,
        viewport_size: tuple[float, float] = (800.0, 600.0),
        dual_padding: float = 220.0,
        overlay_shader: str = "",
        overlay_color: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
        overlay_uniforms: dict[str, Any] | None = None,
    ) -> None:
        self.mode: str = str(mode).strip().lower()
        self.target: Any = target
        self.secondary_target: Any = secondary_target

        self.x: float = float(position[0])
        self.y: float = float(position[1])
        self.zoom: float = max(0.05, float(zoom))
        self.min_zoom: float = max(0.05, float(min_zoom))
        self.max_zoom: float = max(self.min_zoom, float(max_zoom))

        self.follow_offset: tuple[float, float] = (float(follow_offset[0]), float(follow_offset[1]))
        self.deadzone: tuple[float, float] = (max(0.0, float(deadzone[0])), max(0.0, float(deadzone[1])))
        self.smooth_speed: float = max(0.0, float(smooth_speed))
        self.scroll_speed: tuple[float, float] = (float(scroll_speed[0]), float(scroll_speed[1]))

        # Ограничение границ камеры (min_x, min_y, max_x, max_y) — для arena_lock и краёв уровня
        self.world_bounds: tuple[float, float, float, float] | None = world_bounds
        self.viewport_size: tuple[float, float] = (float(viewport_size[0]), float(viewport_size[1]))
        self.dual_padding: float = max(40.0, float(dual_padding))

        # Тряска камеры при взрывах / сильных ударах
        self._shake_intensity: float = 0.0
        self._shake_duration: float = 0.0
        self._shake_timer: float = 0.0
        self.shake_offset: tuple[float, float] = (0.0, 0.0)

        # Пост-обработка / оверлей (аналогично Camera3D)
        self.overlay_shader: str = str(overlay_shader or "")
        self.overlay_color: tuple[float, float, float, float] = (
            float(overlay_color[0]),
            float(overlay_color[1]),
            float(overlay_color[2]),
            float(overlay_color[3]) if len(overlay_color) >= 4 else 1.0,
        )
        self.overlay_uniforms: dict[str, Any] = dict(overlay_uniforms) if isinstance(overlay_uniforms, dict) else {}

    @property
    def position(self) -> tuple[float, float]:
        return (self.x, self.y)

    @position.setter
    def position(self, value: tuple[float, float] | list[float]) -> None:
        self.x = float(value[0])
        self.y = float(value[1])

    def set_mode(self, mode: str) -> None:
        """Switch camera mode ('follow', 'arena_lock', 'dual_target', 'auto_scroll', 'free')."""
        self.mode = str(mode).strip().lower()

    def attach(self, target: Any, *, mode: str | None = None, snap: bool = True) -> None:
        """Attach camera to a primary target entity (and optionally snap immediately)."""
        self.target = target
        if mode is not None:
            self.mode = str(mode).strip().lower()
        if snap and self.target is not None:
            tx, ty = self._read_entity_pos(self.target)
            self.x = tx + self.follow_offset[0]
            self.y = ty + self.follow_offset[1]

    def lock_arena(self, min_x: float, max_x: float, min_y: float | None = None, max_y: float | None = None) -> None:
        """Lock camera inside a combat arena (e.g. Golden Axe wave encounter or Duck Hunt screen)."""
        cur_bounds = self.world_bounds or (-1e9, -1e9, 1e9, 1e9)
        y0 = float(min_y) if min_y is not None else cur_bounds[1]
        y1 = float(max_y) if max_y is not None else cur_bounds[3]
        self.world_bounds = (float(min_x), y0, float(max_x), y1)
        self.mode = "arena_lock"

    def shake(self, intensity: float = 8.0, duration: float = 0.25) -> None:
        """Trigger a decaying camera shake effect on explosions or heavy hits."""
        self._shake_intensity = max(self._shake_intensity, float(intensity))
        self._shake_duration = max(0.01, float(duration))
        self._shake_timer = self._shake_duration

    # ------------------------------------------------------------------ #
    #  Screen <-> World Coordinate Conversion (for Duck Hunt / Mouse Aim)
    # ------------------------------------------------------------------ #

    def screen_to_world(
        self,
        sx: float,
        sy: float,
        viewport_size: tuple[float, float] | None = None,
    ) -> tuple[float, float]:
        """Convert viewport pixel coordinates (sx, sy) to world coordinates."""
        vw, vh = viewport_size if viewport_size is not None else self.viewport_size
        z = max(0.05, self.zoom)
        wx = self.x + (float(sx) - float(vw) * 0.5) / z
        wy = self.y + (float(sy) - float(vh) * 0.5) / z
        return (wx, wy)

    def world_to_screen(
        self,
        wx: float,
        wy: float,
        viewport_size: tuple[float, float] | None = None,
    ) -> tuple[float, float]:
        """Convert world coordinates (wx, wy) to viewport pixel coordinates."""
        vw, vh = viewport_size if viewport_size is not None else self.viewport_size
        z = max(0.05, self.zoom)
        sx = (float(wx) - self.x) * z + float(vw) * 0.5
        sy = (float(wy) - self.y) * z + float(vh) * 0.5
        return (sx, sy)

    # ------------------------------------------------------------------ #
    #  Simulation Update
    # ------------------------------------------------------------------ #

    @staticmethod
    def _read_entity_pos(entity: Any) -> tuple[float, float]:
        tr = getattr(entity, "transform", None)
        if tr is not None:
            return float(getattr(tr, "tx", 0.0)), float(getattr(entity, "ground_y", getattr(tr, "ty", 0.0)))
        return float(getattr(entity, "x", 0.0)), float(getattr(entity, "ground_y", getattr(entity, "y", 0.0)))

    def _update_shake(self, dt: float) -> None:
        if self._shake_timer > 0.0:
            self._shake_timer = max(0.0, self._shake_timer - dt)
            factor = self._shake_timer / max(self._shake_duration, 1e-4)
            mag = self._shake_intensity * factor
            self.shake_offset = (random.uniform(-mag, mag), random.uniform(-mag, mag))
            if self._shake_timer <= 0.0:
                self._shake_intensity = 0.0
                self.shake_offset = (0.0, 0.0)

    def _clamp_to_bounds(self) -> None:
        if self.world_bounds is None:
            return
        min_x, min_y, max_x, max_y = self.world_bounds
        half_w = (self.viewport_size[0] * 0.5) / max(0.05, self.zoom)
        half_h = (self.viewport_size[1] * 0.5) / max(0.05, self.zoom)

        if max_x - min_x <= half_w * 2.0:
            self.x = 0.5 * (min_x + max_x)
        else:
            self.x = max(min_x + half_w, min(max_x - half_w, self.x))

        if max_y - min_y <= half_h * 2.0:
            self.y = 0.5 * (min_y + max_y)
        else:
            self.y = max(min_y + half_h, min(max_y - half_h, self.y))

    def update(self, dt: float, world: Any = None) -> None:
        """Advance camera position, zoom, auto-scroll, and shake damping."""
        dt_val = max(0.0, float(dt))
        self._update_shake(dt_val)

        if self.target is not None and getattr(self.target, "destroyed", False):
            self.target = None
        if self.secondary_target is not None and getattr(self.secondary_target, "destroyed", False):
            self.secondary_target = None

        if self.mode == "free":
            self._clamp_to_bounds()
            return

        if self.mode == "auto_scroll":
            self.x += self.scroll_speed[0] * dt_val
            self.y += self.scroll_speed[1] * dt_val
            self._clamp_to_bounds()
            return

        if self.mode == "dual_target" and self.target is not None and self.secondary_target is not None:
            x1, y1 = self._read_entity_pos(self.target)
            x2, y2 = self._read_entity_pos(self.secondary_target)
            goal_x = 0.5 * (x1 + x2) + self.follow_offset[0]
            goal_y = 0.5 * (y1 + y2) + self.follow_offset[1]

            span_x = abs(x2 - x1) + self.dual_padding
            span_y = abs(y2 - y1) + self.dual_padding
            zx = self.viewport_size[0] / max(span_x, 1.0)
            zy = self.viewport_size[1] / max(span_y, 1.0)
            goal_zoom = max(self.min_zoom, min(self.max_zoom, min(zx, zy)))

            alpha = 1.0 if (dt_val <= 0.0 or self.smooth_speed <= 0.0) else min(1.0, self.smooth_speed * dt_val)
            self.x += (goal_x - self.x) * alpha
            self.y += (goal_y - self.y) * alpha
            self.zoom += (goal_zoom - self.zoom) * alpha
            self._clamp_to_bounds()
            return

        if self.target is not None and self.mode in ("follow", "arena_lock", "dual_target"):
            tx, ty = self._read_entity_pos(self.target)
            goal_x = tx + self.follow_offset[0]
            goal_y = ty + self.follow_offset[1]

            dz_x, dz_y = self.deadzone
            dx = goal_x - self.x
            dy = goal_y - self.y
            if abs(dx) <= dz_x:
                goal_x = self.x
            else:
                goal_x = self.x + (dx - math.copysign(dz_x, dx))

            if abs(dy) <= dz_y:
                goal_y = self.y
            else:
                goal_y = self.y + (dy - math.copysign(dz_y, dy))

            alpha = 1.0 if (dt_val <= 0.0 or self.smooth_speed <= 0.0) else min(1.0, self.smooth_speed * dt_val)
            self.x += (goal_x - self.x) * alpha
            self.y += (goal_y - self.y) * alpha

        self._clamp_to_bounds()
