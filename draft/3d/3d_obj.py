from __future__ import annotations

import math
from typing import Any

from kivy.app import App
from kivy.core.window import Window
from kivy.uix.widget import Widget

from asset_kit.manager.asset_manager import AssetManager
from backend.kivy.kivy_impl import get_kivy_engine
from di.engine import Engine
from game_kit.worlds.world3d.object3d import GameObject3D
from game_kit.worlds.world3d.world3d import World3D
from graphic_kit.renderers.scene3d_renderer import Scene3DRenderer
from input_kit.state import InputState

SHADER_LIT3D = 'lit3d'
SHADER_SKINNED3D = 'skinned3d'
MANIFEST_NAME = 'scene_3d'
VIEW_MODES = ('first_person', 'third_person', 'orbit')


class Room3DWidget(Widget):
    def __init__(self, manifest_name: str = MANIFEST_NAME, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.assets = AssetManager.default()
        self.g3d = Engine.create_graphic3d()
        self.renderer = Scene3DRenderer(
            self.g3d,
            self.assets,
            lit_shader=SHADER_LIT3D,
            skinned_shader=SHADER_SKINNED3D,
        )
        self.canvas = self.renderer.canvas

        self.world = World3D()
        self.is_running: bool = False
        self.is_crouching: bool = False

        self._active_pointer_id: int | None = None
        self._last_pointer_pos: tuple[float, float] | None = None
        self._watch_targets: list[str | None] = ['player', 'hero', None]
        self._watch_idx: int = 0

        self.player: GameObject3D | None = None
        self.npc: GameObject3D | None = None

        Window.bind(on_resize=self._update_projection)

        self._build_scene(manifest_name)
        self._update_projection()

        Engine.loop.set_tick_callback(self.on_tick)
        Engine.loop.start()

    def _update_projection(self, *_args: Any) -> None:
        self.renderer.set_viewport(Window.width, Window.height)

    def _build_scene(self, manifest_name: str = MANIFEST_NAME) -> None:
        world_spec = self.assets.load_world_bundle(manifest_name)
        self.world.build(world_spec)

        self.npc = self.world.entities.get('hero')
        self.player = self.world.entities.get('player')

        print('[3D Demo] WASD — шаг, Shift — бег, Space — присесть, V — режим камеры, Tab — смена персонажа/камеры, 1..0 — клипы NPC')
        self.world.update(0.016)
        self.renderer.attach_world(self.world)
        self.renderer.sync()
        print("ENTITIES:", [(e.entity_id, e.visible, e.is_skinned_gpu, (e.x, e.y, e.z), e.ry) for e in self.world.entities])
        print("CAM:", self.world.active_camera.mode, self.world.active_camera.target, self.world.active_camera.position, self.world.active_camera.yaw)
        print("NODES:", len(self.renderer._regular_nodes), len(self.renderer._skinned_nodes))

    def on_touch_down(self, touch: Any) -> bool:
        Engine.inputs.feed_touch_down(touch)
        return True

    def on_touch_move(self, touch: Any) -> bool:
        Engine.inputs.feed_touch_move(touch)
        return True

    def on_touch_up(self, touch: Any) -> bool:
        Engine.inputs.feed_touch_up(touch)
        return True

    def _update_player_animation(self, moving: bool) -> None:
        if self.player is None:
            return

        if self.is_crouching:
            desired = 'crouch'
        elif moving:
            desired = 'run' if self.is_running else 'walk'
        else:
            desired = 'idle'

        if self.player.state != desired:
            self.player.state = desired

    def _process_input(self, dt: float, inp: InputState) -> None:
        cam = self.world.active_camera

        # 1. Вращение активной камеры мышью / тачем
        active_ptr = None
        if self._active_pointer_id is not None:
            p = inp.pointers.get(self._active_pointer_id)
            if p is not None and p.active and not p.just_released:
                active_ptr = p
            else:
                self._active_pointer_id = None
                self._last_pointer_pos = None

        if active_ptr is None:
            for pid, p in inp.pointers.items():
                if p.active and not p.just_released:
                    self._active_pointer_id = pid
                    self._last_pointer_pos = (p.x, p.y)
                    active_ptr = p
                    break

        if active_ptr is not None and self._last_pointer_pos is not None:
            dx = active_ptr.x - self._last_pointer_pos[0]
            dy = active_ptr.y - self._last_pointer_pos[1]
            cam.rotate(dx * 0.25, dy * 0.25)
            self._last_pointer_pos = (active_ptr.x, active_ptr.y)

        # 2. V — цикл режимов камеры (first_person -> third_person -> orbit)
        if inp.is_key_just_pressed('v') and cam.target is not None:
            cur_idx = VIEW_MODES.index(cam.mode) if cam.mode in VIEW_MODES else 0
            next_mode = VIEW_MODES[(cur_idx + 1) % len(VIEW_MODES)]
            cam.set_mode(next_mode)
            print(f'[3D Demo] Режим камеры: {next_mode}')

        # 3. Tab — переключение обзора между player, hero и свободной god_camera
        if inp.is_key_just_pressed('tab'):
            self._watch_idx = (self._watch_idx + 1) % len(self._watch_targets)
            target_id = self._watch_targets[self._watch_idx]
            self.world.watch(target_id)
            print(f'[3D Demo] Активная камера: {target_id or "god_camera (free)"}')

        # 4. 1..0 — переключение клипов NPC
        if self.npc is not None and self.npc.clip_names:
            for idx, key_name in enumerate(('1', '2', '3', '4', '5', '6', '7', '8', '9', '0')):
                if len(self.npc.clip_names) > idx and inp.is_key_just_pressed(key_name):
                    self.npc.play_clip(self.npc.clip_names[idx])

        if self.player is None:
            return

        # 5. Shift — бег/ходьба, Space — присесть/встать
        if inp.is_key_just_pressed('shift'):
            self.is_running = not self.is_running
            print(f'[3D Demo] Режим передвижения: {"Бег" if self.is_running else "Ходьба"}')

        if inp.is_key_just_pressed('space'):
            self.is_crouching = not self.is_crouching
            print(f'[3D Demo] Стойка: {"Присев" if self.is_crouching else "Стоя"}')

        # 6. Передвижение игрока относительно направления камеры
        fx, fz = cam.forward_xz
        rx, rz = cam.right_xz

        move_x = 0.0
        move_z = 0.0
        if inp.is_key_down('w') or inp.is_key_down('up'):
            move_x += fx
            move_z += fz
        if inp.is_key_down('s') or inp.is_key_down('down'):
            move_x -= fx
            move_z -= fz
        if inp.is_key_down('a') or inp.is_key_down('left'):
            move_x -= rx
            move_z -= rz
        if inp.is_key_down('d') or inp.is_key_down('right'):
            move_x += rx
            move_z += rz

        length = math.hypot(move_x, move_z)
        moving = length > 1e-5
        target_speed = 1.6 if self.is_crouching else (6.0 if self.is_running else 3.2)

        rb = self.player.rigid_body
        if rb is not None:
            if moving:
                rb.set_velocity_along_axis(move_x, 0.0, move_z, target_speed, normalize=True)
            else:
                rb.speed_x = 0.0
                rb.speed_z = 0.0
        elif moving:
            self.player.x += (move_x / length) * target_speed * dt
            self.player.z += (move_z / length) * target_speed * dt

        self._update_player_animation(moving)

    def on_tick(self, dt: float, input_state: InputState) -> None:
        self._process_input(dt, input_state)
        self.world.update(dt)
        self.renderer.sync()


class Demo3DApp(App):
    def build(self) -> Room3DWidget:
        get_kivy_engine()
        return Room3DWidget()


if __name__ == '__main__':
    Demo3DApp().run()
