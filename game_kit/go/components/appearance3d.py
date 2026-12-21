from __future__ import annotations

from collections.abc import Callable
from typing import Any

from graphic_kit.g3d.m3d.animation3d import ModelAnimator

from .appearance import DIRTY_VISUAL, Appearance

DIRTY_TRANSFORM: int = 2


class Appearance3D(Appearance):
    """3D Model, skeletal `ModelAnimator`, shadow flags, and extra 3D model layers."""

    __slots__ = (
        "model",
        "render_model",
        "animator",
        "gpu_skinning",
        "model_offset",
        "anim_speed",
        "loop_anim",
        "cast_shadow",
        "receive_shadow",
        "layers",
        "on_clip_changed",
    )

    def __init__(
        self,
        *,
        model: Any = None,
        gpu_skinning: bool = True,
        model_offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
        anim_speed: float = 1.0,
        loop_anim: bool | None = None,
        cast_shadow: bool = True,
        receive_shadow: bool = True,
        layers: dict[str, Any] | None = None,
        on_clip_changed: Callable[[str], None] | None = None,
        state: str = "idle",
        tint_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        visible: bool = True,
        playing: bool = True,
        on_dirty: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(
            state=state,
            tint_color=tint_color,
            visible=visible,
            playing=playing,
            on_dirty=on_dirty,
        )
        self.model: Any = model
        self.render_model: Any = model
        self.animator: ModelAnimator | None = None
        self.gpu_skinning: bool = bool(gpu_skinning)
        self.model_offset: tuple[float, float, float] = (
            float(model_offset[0]),
            float(model_offset[1]),
            float(model_offset[2]),
        )
        self.anim_speed: float = float(anim_speed)
        self.loop_anim: bool | None = bool(loop_anim) if loop_anim is not None else None
        self.cast_shadow: bool = bool(cast_shadow)
        self.receive_shadow: bool = bool(receive_shadow)
        self.layers: dict[str, Any] = dict(layers) if layers else {}
        self.on_clip_changed: Callable[[str], None] | None = on_clip_changed

        if model is not None and (
            getattr(model, "animations", None) or getattr(model, "skeleton", None)
        ):
            self.animator = ModelAnimator(model, gpu_skinning=self.gpu_skinning)
            self.render_model = self.animator.posed
            if self.animator.clip_names:
                default_anim = getattr(model, "default_animation", None)
                if self._state in self.animator.clip_names:
                    initial_clip = self._state
                elif default_anim in self.animator.clip_names:
                    initial_clip = default_anim
                else:
                    initial_clip = self.animator.clip_names[0]
                self._state = initial_clip
                self.animator.play(initial_clip, loop=self.loop_anim)

    @property
    def is_skinned_gpu(self) -> bool:
        return bool(self.animator is not None and self.animator.gpu_skinning)

    @property
    def clip_names(self) -> list[str]:
        return list(self.animator.clip_names) if self.animator is not None else []

    def fit_height(self, target_height: float, transform: Any) -> None:
        """Scale `transform` uniformly and center `model_offset` so mesh stands on Y=0."""
        m = self.render_model
        if getattr(m, "bounding_type", None) == "aabb3d" and getattr(m, "bounding", None) is not None:
            min_x, min_y, min_z, max_x, max_y, max_z = m.bounding
            max_dim = max(max_x - min_x, max_y - min_y, max_z - min_z) or 1.0
            s = float(target_height) / max_dim
            transform.set_scale(s, s, s)
            cx = (min_x + max_x) * 0.5
            cz = (min_z + max_z) * 0.5
            self.model_offset = (-cx, -min_y, -cz)

    def _on_state_changed(self) -> None:
        if self.animator is not None and self._state in self.animator.clip_names:
            self.animator.play(self._state, loop=self.loop_anim)
            self._mark_dirty(DIRTY_TRANSFORM)
        if self.on_clip_changed is not None:
            self.on_clip_changed(self._state)

    def play_clip(self, name: str, *, loop: bool | None = None) -> None:
        """Switch active animation clip by name and update `state`."""
        normalized = str(name).lower()
        effective_loop = bool(loop) if loop is not None else self.loop_anim
        if self._state == normalized:
            if self.animator is not None and normalized in self.animator.clip_names:
                self.animator.play(normalized, loop=effective_loop)
                self._mark_dirty(DIRTY_TRANSFORM)
        else:
            self._state = normalized
            if self.animator is not None and normalized in self.animator.clip_names:
                self.animator.play(normalized, loop=effective_loop)
                self._mark_dirty(DIRTY_TRANSFORM)
            if self.on_clip_changed is not None:
                self.on_clip_changed(self._state)

    # --- Extra 3D model layers (selection rings, shields, aura models) ---

    def set_layer(self, name: str, layer_model: Any) -> None:
        self.layers[str(name)] = layer_model
        self._mark_dirty(DIRTY_VISUAL)

    def remove_layer(self, name: str) -> bool:
        if self.layers.pop(str(name), None) is not None:
            self._mark_dirty(DIRTY_VISUAL)
            return True
        return False

    def update(self, dt: float) -> None:
        """Advance `ModelAnimator` playback when `playing` is enabled."""
        if self.animator is None or not self._playing or dt <= 0.0:
            return
        if self.animator.update(dt * self.anim_speed):
            self._mark_dirty(DIRTY_TRANSFORM)
            cur_clip = getattr(self.animator, "current_clip", None)
            if cur_clip and cur_clip != self._state:
                self._state = cur_clip
                if self.on_clip_changed is not None:
                    self.on_clip_changed(self._state)
