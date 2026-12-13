"""Thin Kivy Widget wrapper over `World3D` and `Kivy3DRenderer`."""

from __future__ import annotations

import math
from typing import Any

from kivy.core.window import Window
from kivy.uix.widget import Widget

from asset_kit.manager.asset_manager import AssetManager
from graphic_kit.renderer.kivy_3d_renderer import Kivy3DRenderer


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

        self._keys: set[int] = set()
        self._last_touch: tuple[float, float] | None = None
        self._world: Any = None

        self.bind(size=self._on_viewport_changed, pos=self._on_viewport_changed)
        Window.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)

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

    def _on_key_down(self, _window: Any, key: int, *_args: Any) -> None:
        self._keys.add(key)

    def _on_key_up(self, _window: Any, key: int, *_args: Any) -> None:
        self._keys.discard(key)

    def on_touch_down(self, touch: Any) -> bool:
        if self.collide_point(*touch.pos):
            self._last_touch = (float(touch.x), float(touch.y))
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch: Any) -> bool:
        if self.camera_controls and self._last_touch is not None:
            dx = float(touch.x) - self._last_touch[0]
            dy = float(touch.y) - self._last_touch[1]
            self.renderer.yaw += dx * self.mouse_sensitivity
            self.renderer.pitch = max(
                -85.0, min(85.0, self.renderer.pitch - dy * self.mouse_sensitivity)
            )
            self._last_touch = (float(touch.x), float(touch.y))
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch: Any) -> bool:
        self._last_touch = None
        return super().on_touch_up(touch)

    def _update_camera_controls(self, dt: float) -> None:
        if not self.camera_controls or not self._keys:
            return
        step = self.camera_speed * dt
        rad = math.radians(self.renderer.yaw)
        forward_x = math.sin(rad)
        forward_z = -math.cos(rad)
        right_x = math.cos(rad)
        right_z = math.sin(rad)

        cam = self.renderer.cam_pos
        if 119 in self._keys or 273 in self._keys:  # W / Up
            cam[0] += forward_x * step
            cam[2] += forward_z * step
        if 115 in self._keys or 274 in self._keys:  # S / Down
            cam[0] -= forward_x * step
            cam[2] -= forward_z * step
        if 97 in self._keys or 276 in self._keys:  # A / Left
            cam[0] -= right_x * step
            cam[2] -= right_z * step
        if 100 in self._keys or 275 in self._keys:  # D / Right
            cam[0] += right_x * step
            cam[2] += right_z * step

    def update(self, dt: float) -> None:
        """Advance world simulation (if `auto_step` is enabled), move camera, and sync renderer."""
        if self._world is not None and self.auto_step:
            self._world.update(dt)
        self._update_camera_controls(dt)
        self.renderer.sync()

    def unbind_window(self) -> None:
        """Detach global Window keyboard listeners when disposing the view."""
        Window.unbind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)
