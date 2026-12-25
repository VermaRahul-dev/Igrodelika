"""Kivy viewport widget hosting `World2D`, `Scene2DRenderer`, `Player2DInputController`, and `Engine.input`."""

from __future__ import annotations

from typing import Any, Callable

from kivy.clock import Clock
from kivy.uix.widget import Widget

from asset_kit.manager.asset_manager import AssetManager
from backend.kivy.kivy_graphic2d import KivyGraphic2D
from di.engine import Engine
from game_kit.worlds.world2d.input_controller import Player2DInputController
from game_kit.worlds.world2d.world2d import World2D
from game_kit.worlds.world2d.world_builder import World2DBuilder
from graphic_kit.g2d.renderers.scene2d_renderer import Scene2DRenderer
from input_kit.state import InputState

class Scene2dView(Widget):
    """Interactive 2D / 2.5D game viewport widget matching `Scene3dView` architecture."""

    def __init__(
        self,
        *,
        world: World2D | None = None,
        manifest: str | dict[str, Any] | None = None,
        follow_entity_id: str | None = None,
        control_preset: str = 'shooter',
        on_shoot: Callable[[float, float, list[Any]], None] | None = None,
        input_handler: Callable[[float, InputState], None] | None = None,
        fps: float = 60.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.world: World2D = world if world is not None else World2D()
        self.g2d = KivyGraphic2D(self.canvas)
        self.renderer = Scene2DRenderer(self.g2d, attach_to_root=True)
        self.controller = Player2DInputController(preset=control_preset)

        self.follow_entity_id = follow_entity_id
        self.on_shoot = on_shoot
        self.input_handler = input_handler

        if manifest is not None:
            self.load_manifest(manifest)

        self.bind(pos=self._on_resize, size=self._on_resize)
        self._clock_ev = Clock.schedule_interval(self._on_tick, 1.0 / max(1.0, float(fps)))

    def load_manifest(self, manifest: str | dict[str, Any]) -> None:
        if isinstance(manifest, str):
            data = AssetManager.default().load_world_bundle(manifest)
        else:
            data = manifest
        World2DBuilder.build(self.world, data)

        if self.follow_entity_id:
            target = self.world.entities.get(self.follow_entity_id)
            if target is not None:
                self.controller.possess(self.world, target, attach_camera=False)

        self._sync_viewport()
        self.renderer.render(self.world, viewport_size=(self.width, self.height))

    def _sync_viewport(self) -> None:
        vw = max(1.0, float(self.width))
        vh = max(1.0, float(self.height))
        if self.world.active_camera is not None:
            self.world.active_camera.viewport_size = (vw, vh)

    def _on_resize(self, *_args: Any) -> None:
        self._sync_viewport()
        self.renderer.render(self.world, viewport_size=(self.width, self.height))

    def on_touch_down(self, touch: Any) -> bool:
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        if Engine.inputs is not None:
            Engine.inputs.feed_touch_down(touch)

        lx = float(touch.x - self.x)
        ly = float(touch.y - self.y)
        hits = self.world.shoot_at_screen(lx, ly)
        if callable(self.on_shoot):
            self.on_shoot(lx, ly, hits)
        return True

    def on_touch_move(self, touch: Any) -> bool:
        if Engine.inputs is not None:
            Engine.inputs.feed_touch_move(touch)
        return super().on_touch_move(touch)

    def on_touch_up(self, touch: Any) -> bool:
        if Engine.inputs is not None:
            Engine.inputs.feed_touch_up(touch)
        return super().on_touch_up(touch)

    def _on_tick(self, dt: float) -> None:
        state = Engine.inputs.poll_state() if Engine.inputs is not None else InputState()

        if callable(self.input_handler):
            self.input_handler(dt, state)

        self.controller.update(dt, self.world, state)
        self.world.update(dt)
        self.renderer.step(dt, self.world)
        self.renderer.render(self.world, viewport_size=(self.width, self.height))

    def cleanup(self) -> None:
        Clock.unschedule(self._clock_ev)
