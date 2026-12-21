"""3D simulation entity backed by `Appearance3D`, `Camera3D`, and `Collider3D`."""

from __future__ import annotations

from dataclasses import InitVar, dataclass, field
from typing import Any

from game_kit.go.components.appearance3d import Appearance3D
from game_kit.go.game_object import GameObject
from math_kit import Collider3D
from .camera3d import Camera3D

@dataclass(slots=True, kw_only=True)
class GameObject3D(GameObject):
    """3D world entity with `Appearance3D`, optional `Camera3D`, and per-state `Collider3D`."""

    # --- Init-only spatial helpers ---
    fit_height: InitVar[float | None] = None

    # --- 3D specific modules ---
    camera: Any = None
    default_collider: Collider3D | None = None
    colliders_by_state: dict[str, Collider3D] = field(default_factory=dict)

    def __post_init__(self, fit_height: float | None) -> None:
        self.is_3d = True

        if self.appearance is None:
            self.appearance = Appearance3D()

        if isinstance(self.appearance, Appearance3D):
            self.appearance.on_clip_changed = self._on_clip_changed

        GameObject.__post_init__(self)

        if isinstance(self.camera, dict):
            self.camera = Camera3D(**self.camera)
        if isinstance(self.camera, Camera3D):
            self.camera.attach(self)

        if fit_height is not None and isinstance(self.appearance, Appearance3D):
            self.appearance.fit_height(float(fit_height), self.transform)
            if self.transform_start is not None:
                self.transform_start.set_scale(*self.transform.scale)

        if self.default_collider is None:
            self.default_collider = self.collider if isinstance(self.collider, Collider3D) else None

    def _on_clip_changed(self, clip_name: str) -> None:
        if self.colliders_by_state:
            target = self.colliders_by_state.get(clip_name, self.default_collider)
            if target is not None:
                self.collider = target

    # --- Convenience proxies to `Appearance3D` ---

    @property
    def model(self) -> Any:
        return getattr(self.appearance, "model", None)

    @property
    def render_model(self) -> Any:
        return getattr(self.appearance, "render_model", None)

    @property
    def animator(self) -> Any:
        return getattr(self.appearance, "animator", None)

    @property
    def model_offset(self) -> tuple[float, float, float]:
        return getattr(self.appearance, "model_offset", (0.0, 0.0, 0.0))

    @model_offset.setter
    def model_offset(self, value: tuple[float, float, float]) -> None:
        if isinstance(self.appearance, Appearance3D):
            self.appearance.model_offset = (float(value[0]), float(value[1]), float(value[2]))

    @property
    def anim_speed(self) -> float:
        return float(getattr(self.appearance, "anim_speed", 1.0))

    @anim_speed.setter
    def anim_speed(self, value: float) -> None:
        if isinstance(self.appearance, Appearance3D):
            self.appearance.anim_speed = float(value)

    @property
    def cast_shadow(self) -> bool:
        return bool(getattr(self.appearance, "cast_shadow", True))

    @cast_shadow.setter
    def cast_shadow(self, value: bool) -> None:
        if isinstance(self.appearance, Appearance3D):
            self.appearance.cast_shadow = bool(value)

    @property
    def receive_shadow(self) -> bool:
        return bool(getattr(self.appearance, "receive_shadow", True))

    @receive_shadow.setter
    def receive_shadow(self, value: bool) -> None:
        if isinstance(self.appearance, Appearance3D):
            self.appearance.receive_shadow = bool(value)

    @property
    def is_skinned_gpu(self) -> bool:
        return bool(getattr(self.appearance, "is_skinned_gpu", False))

    @property
    def clip_names(self) -> list[str]:
        return list(getattr(self.appearance, "clip_names", ()))

    def play_clip(self, name: str, *, loop: bool | None = None) -> None:
        if isinstance(self.appearance, Appearance3D):
            self.appearance.play_clip(name, loop=loop)

    # --- 3D Transform convenience properties ---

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
    def z(self) -> float:
        return self.transform.tz

    @z.setter
    def z(self, value: float) -> None:
        self.transform.tz = float(value)

    @property
    def rx(self) -> float:
        return self.transform.rx

    @rx.setter
    def rx(self, value: float) -> None:
        self.transform.rx = float(value)

    @property
    def ry(self) -> float:
        return self.transform.ry

    @ry.setter
    def ry(self, value: float) -> None:
        self.transform.ry = float(value)

    @property
    def rz(self) -> float:
        return self.transform.rz

    @rz.setter
    def rz(self, value: float) -> None:
        self.transform.rz = float(value)
