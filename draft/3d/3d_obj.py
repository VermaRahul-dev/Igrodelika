from __future__ import annotations

import math
from typing import Any

from kivy.app import App
from kivy.core.window import Window
from kivy.uix.widget import Widget
from game_kit.worlds.world3d.world_builder import World3DBuilder
from asset_kit.manager.asset_manager import AssetManager
from backend.kivy.kivy_impl import get_kivy_engine
from di.engine import Engine
from game_kit.worlds.world3d.object3d import GameObject3D
from game_kit.worlds.world3d.world3d import World3D
from graphic_kit.g3d.renderers.scene3d_renderer import Scene3DRenderer
from input_kit.state import InputState

SHADER_LIT3D = 'lit3d'
SHADER_SKINNED3D = 'skinned3d'
MANIFEST_NAME = 'scene_3d'
VIEW_MODES = ('first_person', 'third_person', 'orbit')
CLIP_HOTKEYS = ('1', '2', '3', '4', '5', '6', '7', '8', '9', '0')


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
        World3DBuilder.build(self.world, world_spec)
        if self.world.gravity == 0.0:
            self.world.gravity = -18.0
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

     anim = self.player.animator
     if anim is not None and anim.current_clip == 'jump' and not anim.finished:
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
        if cam is None:
            return

        # Вращение камеры через InputState.pointers при удержании левой кнопки мыши (button == 0)
        active_ptr = next((p for p in inp.pointers.values() if p.active and p.button == 0), None)
        if active_ptr is not None:
            if not active_ptr.just_pressed and getattr(self, '_last_ptr_pos', None) is not None:
                lx, ly = self._last_ptr_pos
                dx = active_ptr.x - lx
                dy = active_ptr.y - ly
                if dx != 0.0 or dy != 0.0:
                    cam.rotate(dx * 0.25, dy * 0.25)
            self._last_ptr_pos = (active_ptr.x, active_ptr.y)
        else:
            self._last_ptr_pos = None

        # Переключение режимов камеры (first_person -> third_person -> orbit)
        if inp.is_key_just_pressed('v') and cam.target is not None:
            cur_idx = VIEW_MODES.index(cam.mode) if cam.mode in VIEW_MODES else 0
            next_mode = VIEW_MODES[(cur_idx + 1) % len(VIEW_MODES)]
            cam.set_mode(next_mode)
            print(f'[3D Demo] Режим камеры: {next_mode}')

        # Переключение цели камеры по Tab (игрок -> NPC -> свободная камера)
        if inp.is_key_just_pressed('tab'):
            targets = [self.player, self.npc, None]
            cur_target = cam.target
            next_idx = 0
            for idx, t in enumerate(targets):
                if t is cur_target:
                    next_idx = (idx + 1) % len(targets)
                    break
            next_target = targets[next_idx]
            new_cam = self.world.watch(next_target)
            label = getattr(next_target, 'entity_id', None) or 'god_camera'
            mode_lbl = new_cam.mode if new_cam is not None else 'free'
            print(f'[3D Demo] Активная камера: {label} ({mode_lbl})')

        # Открытие/закрытие ближайшей ручной двери по E
        if inp.is_key_just_pressed('e') and self.player is not None:
            door = self.world.toggle_nearest_door(self.player)
            if door is not None:
                state_str = 'открыта' if door.is_open else 'закрыта'
                print(f'[3D Demo] Дверь "{door.entity_id}" : {state_str}')

        # Тест смены клипов NPC по клавишам 1..0
        if self.npc is not None and self.npc.animator is not None:
            clips = self.npc.animator.clip_names
            total_clips = len(clips)
            for idx, key_name in enumerate(('1', '2', '3', '4', '5', '6', '7', '8', '9', '0')):
                if idx < total_clips and inp.is_key_just_pressed(key_name):
                    self.npc.play_clip(clips[idx])
                    print(f'[3D Demo] NPC клип "{clips[idx]}"')

        if self.player is None:
            return

        # Приседание по Space
        if inp.is_key_just_pressed('space'):
            self.is_crouching = not self.is_crouching
            if self.is_crouching:
                self.is_running = False

        # Бег по Shift
        shift_held = (
            inp.is_key_down('shift')
            or inp.is_key_down('lshift')
            or inp.is_key_down('rshift')
        )
        self.is_running = bool(shift_held) and not self.is_crouching

        # Направление движения по WASD относительно горизонтального взгляда камеры
        fx, fz = cam.forward_xz
        rx, rz = cam.right_xz
        move_x, move_z = 0.0, 0.0
        if inp.is_key_down('w'):
            move_x += fx
            move_z += fz
        if inp.is_key_down('s'):
            move_x -= fx
            move_z -= fz
        if inp.is_key_down('d'):
            move_x += rx
            move_z += rz
        if inp.is_key_down('a'):
            move_x -= rx
            move_z -= rz

        moving = (move_x != 0.0 or move_z != 0.0)
        if self.is_crouching:
            target_speed = 1.6
        elif self.is_running:
            target_speed = 6.2
        else:
            target_speed = 3.2

        rb = self.player.rigid_body
        in_air = rb is not None and abs(rb.speed_y) > 0.05

        # На земле обновляем скорость движения, в воздухе сохраняется полная инерция!
        if rb is not None and not in_air:
            if moving:
                rb.set_velocity_along_axis(move_x, 0.0, move_z, target_speed)
            else:
                rb.set_velocity_along_axis(0.0, 0.0, 0.0, 0.0)

        # Прыжок по F через родной rb.add_impulse (текущая скорость разбега сохраняется сама!)
        if inp.is_key_just_pressed('f') and rb is not None and not in_air:
            length = math.hypot(move_x, move_z) or 1.0
            nx = (move_x / length) if moving else 0.0
            nz = (move_z / length) if moving else 0.0

            if moving and self.is_running:
                rb.add_impulse(nx * rb.mass * 2.2, rb.mass * 7.2, nz * rb.mass * 2.2)
                self.player.anim_speed = 1.25
            elif moving:
                rb.add_impulse(nx * rb.mass * 1.1, rb.mass * 7.8, nz * rb.mass * 1.1)
                self.player.anim_speed = 1.10
            else:
                rb.add_impulse(0.0, rb.mass * 8.4, 0.0)
                self.player.anim_speed = 1.0

            self.player.play_clip('jump')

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
