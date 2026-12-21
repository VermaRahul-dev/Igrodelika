from __future__ import annotations

import math
from typing import Any

_DIR_TO_DEG: dict[str, float] = {
    "right": 0.0,
    "up_right": 45.0,
    "up": 90.0,
    "up_left": 135.0,
    "left": 180.0,
    "down_left": -135.0,
    "down": -90.0,
    "down_right": -45.0,
}

class FacingController:
    """Updates entity orientation (flip_x, rotation, or 8-dir clip state) from movement delta."""

    __slots__ = (
        "mode",
        'angle_offset',
        "anim_prefix",
        "idle_prefix",
        "_last_x",
        "_last_y",
        "_last_dir",
        "_initialized",
    )

    def __init__(
        self,
        mode: str = "flip_x",
        *,
        angle_offset: float = 0.0,
        anim_prefix: str = "walk",
        idle_prefix: str = "idle",
        initial_dir: str = "down",
    ) -> None:
        self.mode: str = str(mode).strip().lower()
        self.angle_offset: float = float(angle_offset)
        self.anim_prefix: str = str(anim_prefix)
        self.idle_prefix: str = str(idle_prefix)
        self._last_x: float = 0.0
        self._last_y: float = 0.0
        self._last_dir: str = str(initial_dir)
        self._initialized: bool = False

    def on_attach(self, owner: Any) -> None:
        self._last_x = owner.transform.tx
        self._last_y = owner.transform.ty
        self._initialized = True

        if self.mode == "rotate":
            base_deg = _DIR_TO_DEG.get(self._last_dir, -90.0)
            owner.transform.rz = base_deg + self.angle_offset

    def update(self, owner: Any, dt: float, world: Any = None) -> None:
        if self.mode == "none":
            return

        cur_x = owner.transform.tx
        cur_y = owner.transform.ty
        if not self._initialized:
            self._last_x, self._last_y = cur_x, cur_y
            self._initialized = True
            return

        dx = cur_x - self._last_x
        raw_dy = cur_y - self._last_y
        self._last_x, self._last_y = cur_x, cur_y

        # В TileGameObject ось row (ty) направлена вниз, а угол поворота в рендере считается против часовой (вверх = +90°)
        dy = -raw_dy if hasattr(owner, "row") else raw_dy
        moving = abs(dx) > 1e-5 or abs(dy) > 1e-5

        if self.mode == "flip_x":
            if moving and abs(dx) > 1e-5:
                owner.flip_x = dx < 0.0
            return

        if self.mode in ("rotate", "flip_tilt") and moving:
            deg = math.degrees(math.atan2(dy, dx))
            if self.mode == "flip_tilt":
                if dx < -1e-5:
                    owner.flip_x = True
                elif dx > 1e-5:
                    owner.flip_x = False
                if owner.flip_x:
                    mirrored = (180.0 - deg) if deg >= 0.0 else (-180.0 - deg)
                    owner.transform.rz = -mirrored
                else:
                    owner.transform.rz = deg
            else:
                owner.transform.rz = deg + self.angle_offset
            return

        if self.mode == "directional_clips" and getattr(owner, "visuals", None):
            self._apply_directional_clip(owner, dx, dy, moving)

    def _apply_directional_clip(self, owner: Any, dx: float, dy: float, moving: bool) -> None:
        if moving:
            deg = math.degrees(math.atan2(dy, dx))
            if -22.5 <= deg < 22.5:
                d8 = "right"
            elif 22.5 <= deg < 67.5:
                d8 = "up_right"
            elif 67.5 <= deg < 112.5:
                d8 = "up"
            elif 112.5 <= deg < 157.5:
                d8 = "up_left"
            elif deg >= 157.5 or deg < -157.5:
                d8 = "left"
            elif -157.5 <= deg < -112.5:
                d8 = "down_left"
            elif -112.5 <= deg < -67.5:
                d8 = "down"
            else:
                d8 = "down_right"
            self._last_dir = d8
        else:
            d8 = self._last_dir

        prefix = self.anim_prefix if moving else self.idle_prefix
        cands = [f"{prefix}_{d8}"]
        if "_" in d8:
            v, h = d8.split("_", 1)
            cands.extend([f"{prefix}_{h}", f"{prefix}_{v}"])

        for key in cands:
            if key in owner.visuals:
                owner.flip_x = False
                owner.state = key
                owner.playing = True
                return

        if "left" in d8:
            for key in cands:
                alt = key.replace("left", "right")
                if alt in owner.visuals:
                    owner.flip_x = True
                    owner.state = alt
                    owner.playing = True
                    return

        if not moving:
            owner.playing = False
