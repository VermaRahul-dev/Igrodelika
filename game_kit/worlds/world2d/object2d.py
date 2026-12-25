"""2D & 2.5D simulation entity backed by `GameObject`, `Camera2D`, and per-state `Collider2D`."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from game_kit.go.game_object import DIRTY_POS, DIRTY_VISUAL, GameObject
from math_kit import Collider2D
from .camera2d import Camera2D


@dataclass(slots=True, kw_only=True)
class GameObject2D(GameObject):
    """
    2D / 2.5D world entity with `Camera2D` attachment, sprite bounds, jump elevation, and per-state `Collider2D`.

    Supports both:
    - **Pure 2D mode** (platformers, shooters, Duck Hunt, fighting games): uses `(x, y)` directly.
    - **2.5D Beat 'em up mode** (Golden Axe / Streets of Rage): `(x, ground_y)` defines position on the
      street floor for depth sorting and lane collision, while `jump_z` + `vz` handle vertical jumps.
    """

    # --- Sprite dimensions & anchor ---
    width: float = 32.0
    height: float = 32.0
    anchor: str = "bottom_center"  # 'bottom_center' | 'center' | 'bottom_left'
    has_shadow: bool = False

    # --- 2.5D Jump axis (used in beat-'em-up / isometric-like depth games) ---
    jump_z: float = 0.0
    vz: float = 0.0
    jump_gravity: float = -980.0

    # --- 2D Camera & Per-State Colliders ---
    camera: Any = None
    default_collider: Collider2D | None = None
    colliders_by_state: dict[str, Collider2D] = field(default_factory=dict)

    _last_synced_state: str = field(default="", init=False, repr=False)

    def __post_init__(self) -> None:
        self.is_3d = False
        GameObject.__post_init__(self)

        if isinstance(self.camera, dict):
            self.camera = Camera2D(**self.camera)
        if isinstance(self.camera, Camera2D):
            self.camera.attach(self)

        if self.default_collider is None:
            self.default_collider = self.collider if isinstance(self.collider, Collider2D) else None

        self._last_synced_state = self.state
        if self.colliders_by_state and self.state in self.colliders_by_state:
            self.collider = self.colliders_by_state[self.state]

    def _sync_state_collider(self) -> None:
        cur_state = self.state
        if cur_state == self._last_synced_state:
            return
        self._last_synced_state = cur_state
        if self.colliders_by_state:
            target = self.colliders_by_state.get(cur_state, self.default_collider)
            if target is not None:
                self.collider = target

    def update(self, dt: float, world: Any = None) -> None:
        GameObject.update(self, dt, world)
        if self.destroyed:
            return

        # Синхронизация боевого/составного коллайдера при смене анимации (удар, прыжок, присед)
        self._sync_state_collider()

        # Вертикальная физика прыжка в 2.5D-режиме (Golden Axe)
        if self.jump_z > 0.0 or self.vz != 0.0:
            self.vz += self.jump_gravity * dt
            self.jump_z += self.vz * dt
            if self.jump_z <= 0.0:
                self.jump_z = 0.0
                self.vz = 0.0
            self._mark_dirty(DIRTY_POS)

    # --- 2D & 2.5D Transform convenience properties ---

    @property
    def x(self) -> float:
        return self.transform.tx

    @x.setter
    def x(self, value: float) -> None:
        self.transform.tx = float(value)

    @property
    def y(self) -> float:
        return self.transform.ty

    @y.setter
    def y(self, value: float) -> None:
        self.transform.ty = float(value)

    @property
    def ground_y(self) -> float:
        """Floor Y coordinate used for 2.5D depth sorting and beat-'em-up lane checks."""
        return self.transform.ty

    @ground_y.setter
    def ground_y(self, value: float) -> None:
        self.transform.ty = float(value)

    @property
    def draw_y(self) -> float:
        """Total visual Y coordinate (`ground_y + jump_z`)."""
        return self.transform.ty + self.jump_z

    def jump_25d(self, impulse: float = 360.0) -> bool:
        """Launch a 2.5D vertical hop along `jump_z` if currently on the floor."""
        if self.jump_z <= 0.0:
            self.vz = float(impulse)
            self._mark_dirty(DIRTY_POS)
            return True
        return False
