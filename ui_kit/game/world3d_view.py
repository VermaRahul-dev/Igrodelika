from __future__ import annotations

import math
from typing import Any

from kivy.core.window import Window
from kivy.uix.widget import Widget

from asset_kit.manager.asset_manager import AssetManager
from di.engine import Engine
from graphic_kit.renderer.kivy_3d_renderer import Kivy3DRenderer
from input_kit.state import InputState


class World3DView(Widget):
    """Reusable 3D viewport widget binding a `World3D` simulation to `Kivy3DRenderer`."""

    def __init__(
        self,
        world: Any = None,
        *,
        assets: AssetManager | None = None,
        renderer: Kivy3DRenderer | None = None,
        camera_controls: bool = True,
        camera_speed: float = 4.0,
        mouse_sensitivity: float = 0.25,
        auto_step: bool = True,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self.assets = assets or AssetManager.default()
        self.renderer = renderer or Kivy3DRenderer(assets=self.assets)
        self.canvas = self.renderer.canvas

        self.camera_controls: bool = bool(camera_controls)
        self.camera_speed: float = float(camera_speed)
        self.mouse_sensitivity: float = float(mouse_sensitivity)
        self.auto_step: bool = bool(auto_step)

        self._active_pointer_id: int | None = None
        self._last_pointer_pos: tuple[float, float] | None = None
        self._world: Any = None

        self.bind(size=self._on_viewport_changed, pos=self._on_viewport_changed)

        if world is not None:
            self.set_world(world)
        self._on_viewport_changed()

    @property
    def world(self) -> Any:
        return self._world

    def set_world(self, world: Any) -> None:
        """Attach a `World3D` instance and rebuild the 3D scene."""
        self._world = world
        self.renderer.attach_world(world)
        self._on_viewport_changed()

    def _on_viewport_changed(self, *_args: Any) -> None:
        w = self.width if self.width > 1 else Window.width
        h = self.height if self.height > 1 else Window.height
        self.renderer.set_viewport(w, h)

    # --- Мост для проброса тачей Kivy в Engine.inputs ---

    def on_touch_down(self, touch: Any) -> bool:
        if self.collide_point(*touch.pos):
            if hasattr(Engine.inputs, "feed_touch_down"):
                Engine.inputs.feed_touch_down(touch)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch: Any) -> bool:
        if hasattr(Engine.inputs, "feed_touch_move"):
            Engine.inputs.feed_touch_move(touch)
        return True if self._active_pointer_id == touch.uid else super().on_touch_move(touch)

    def on_touch_up(self, touch: Any) -> bool:
        if hasattr(Engine.inputs, "feed_touch_up"):
            Engine.inputs.feed_touch_up(touch)
        return True if self._active_pointer_id == touch.uid else super().on_touch_up(touch)

    # --- Управление камерой через чистый InputState ---

    def _update_camera_controls(self, dt: float, state: InputState) -> None:
        if not self.camera_controls:
            return

        # 1. Вращение камеры по активному указателю (мышью или пальцем)
        if self._active_pointer_id is None:
            # Ищем новое касание в этом кадре
            for ptr in state.pointers.values():
                if ptr.just_pressed and ptr.button == 0:
                    self._active_pointer_id = ptr.id
                    self._last_pointer_pos = (ptr.x, ptr.y)
                    break
        else:
            ptr = state.pointers.get(self._active_pointer_id)
            if ptr is None or ptr.just_released:
                self._active_pointer_id = None
                self._last_pointer_pos = None
            elif self._last_pointer_pos is not None:
                dx = ptr.x - self._last_pointer_pos[0]
                dy = ptr.y - self._last_pointer_pos[1]
                self.renderer.yaw += dx * self.mouse_sensitivity
                # Так как в InputState Y растет вниз, движение вверх дает отрицательный dy
                self.renderer.pitch = max(
                    -85.0, min(85.0, self.renderer.pitch + dy * self.mouse_sensitivity)
                )
                self._last_pointer_pos = (ptr.x, ptr.y)

        # 2. Перемещение камеры по WASD / стрелкам
        if not state.pressed_keys:
            return

        step = self.camera_speed * dt
        rad = math.radians(self.renderer.yaw)
        forward_x = math.sin(rad)
        forward_z = -math.cos(rad)
        right_x = math.cos(rad)
        right_z = math.sin(rad)

        cam = self.renderer.cam_pos
        if state.is_key_down("w") or state.is_key_down("up"):
            cam[0] += forward_x * step
            cam[2] += forward_z * step
        if state.is_key_down("s") or state.is_key_down("down"):
            cam[0] -= forward_x * step
            cam[2] -= forward_z * step
        if state.is_key_down("a") or state.is_key_down("left"):
            cam[0] -= right_x * step
            cam[2] -= right_z * step
        if state.is_key_down("d") or state.is_key_down("right"):
            cam[0] += right_x * step
            cam[2] += right_z * step

    def update(self, dt: float, input_state: InputState | None = None) -> None:
        """Advance world simulation, move camera, and sync renderer."""
        # Если input_state не передали снаружи, забираем его сами (удобно для обратной совместимости)
        state = input_state if input_state is not None else Engine.inputs.poll_state()

        if self._world is not None and self.auto_step:
            self._world.update(dt)

        self._update_camera_controls(dt, state)
        self.renderer.sync()
