"""Declarative 3D scene viewport widget binding `World3D` to `Scene3DRenderer`, `Engine.loop`, and post-process overlays."""

from __future__ import annotations

from typing import Any

from kivy.core.window import Window
from kivy.graphics import (
    Color,
    Rectangle,
    RenderContext,
    StencilPop,
    StencilPush,
    StencilUnUse,
    StencilUse,
)
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.widget import Widget

from asset_kit.manager.asset_manager import AssetManager
from di.engine import Engine
from game_kit.worlds.world3d.world3d import World3D
from game_kit.worlds.world3d.world_builder import World3DBuilder
from game_kit.worlds.world3d.input_controller import Player3DInputController
from graphic_kit.g3d.renderers.scene3d_renderer import Scene3DRenderer
from input_kit.state import InputState

from ...mixins.auto_size_mixin import AutoSizeMixin


class Scene3dView(AutoSizeMixin, Widget):
    """Reusable 3D viewport widget with stencil clipping, `Engine.loop` integration, camera controls, and overlays."""

    # World & manifest properties
    world = ObjectProperty(None, allownone=True)
    manifest = StringProperty('')
    background_color = ListProperty([0.08, 0.10, 0.14, 1.0])

    # 3D shaders
    lit_shader = StringProperty('lit3d')
    skinned_shader = StringProperty('skinned3d')

    # Post-process / camera / visor overlays
    overlay_shader = StringProperty('')
    overlay_color = ListProperty([0.0, 0.0, 0.0, 0.0])

    # Camera properties
    follow_entity_id = ObjectProperty(None, allownone=True)
    camera_mode = OptionProperty('third_person', options=('first_person', 'third_person', 'orbit', 'free'))
    camera_controls = BooleanProperty(True)
    camera_speed = NumericProperty(4.5)
    mouse_sensitivity = NumericProperty(0.25)
    rotate_button = NumericProperty(0)  # 0 = left mouse / primary touch, 1 = right, 2 = middle

    # Simulation loop & hooks
    auto_tick = BooleanProperty(True)
    auto_step = BooleanProperty(True)
    target_fps = NumericProperty(60.0)
    input_handler = ObjectProperty(None, allownone=True)

    # Camera & controller properties
    follow_entity_id = ObjectProperty(None, allownone=True)
    camera_mode = OptionProperty('third_person', options=('first_person', 'third_person', 'orbit', 'free'))
    control_preset = OptionProperty('character', options=('character', 'spectator', 'camera_view', 'locked'))
    camera_controls = BooleanProperty(True)
    camera_speed = NumericProperty(6.0)
    mouse_sensitivity = NumericProperty(0.25)
    invert_y = BooleanProperty(False)
    invert_x = BooleanProperty(False)
    fp_mouse_sensitivity = NumericProperty(0.05)



    def __init__(self, **kwargs: Any) -> None:
        self._active_pointer_id: int | None = None
        self._last_pointer_pos: tuple[float, float] | None = None
        self._attached_world_id: int | None = None

        self._overlay_ctx: RenderContext | None = None
        self._overlay_shader_rect: Rectangle | None = None
        self._overlay_shader_color: Color | None = None
        self._active_overlay_shader_name: str = ''
        self._overlay_time: float = 0.0

        self.assets = AssetManager.default()
        self.g3d = Engine.create_graphic3d()
        self.renderer = Scene3DRenderer(
            self.g3d,
            self.assets,
            lit_shader=str(kwargs.get('lit_shader', 'lit3d')),
            skinned_shader=str(kwargs.get('skinned_shader', 'skinned3d')),
        )

        self.controller = Player3DInputController(
            preset=str(kwargs.get('control_preset', 'character')),
            fly_speed=float(kwargs.get('camera_speed', 6.0)),
            mouse_sensitivity=float(kwargs.get('mouse_sensitivity', 0.25)),
            invert_y=bool(kwargs.get('invert_y', False)),
            invert_x=bool(kwargs.get('invert_x', False)),
        )

        super().__init__(**kwargs)

        with self.canvas.before:
            self._bg_color_instr = Color(*self.background_color)
            self._bg_rect_instr = Rectangle(pos=self.pos, size=self.size)
            StencilPush()
            self._stencil_rect = Rectangle(pos=self.pos, size=self.size)
            StencilUse()

        self.canvas.add(self.renderer.canvas)

        with self.canvas.after:
            # Tint / hit-flash rectangle over 3D view (clipped by viewport stencil)
            self._flash_color_instr = Color(*self.overlay_color)
            self._flash_rect_instr = Rectangle(pos=self.pos, size=self.size)
            StencilUnUse()
            self._stencil_unuse_rect = Rectangle(pos=self.pos, size=self.size)
            StencilPop()

        Window.bind(mouse_pos=self._on_window_mouse_pos)

        self.bind(
            pos=self._sync_viewport,
            size=self._sync_viewport,
            background_color=self._sync_bg_color,
            overlay_shader=self._on_overlay_prop_changed,
            overlay_color=self._sync_overlay_visuals,
            world=self._on_world_changed,
            manifest=self._on_manifest_changed,
            follow_entity_id=self._sync_camera_target,
            camera_mode=self._sync_camera_mode,
            auto_tick=self._sync_tick_timer,
            target_fps=self._sync_tick_timer,
            control_preset=self._sync_controller_props,
            camera_speed=self._sync_controller_props,
            mouse_sensitivity=self._sync_controller_props,
            invert_y=self._sync_controller_props,
            invert_x=self._sync_controller_props,
        )


        if self.manifest and self.world is None:
            self.load_manifest(self.manifest)
        elif self.world is not None:
            self._attach_world_instance(self.world)

        self._rebuild_overlay_shader(str(self.overlay_shader or '').strip())
        self._sync_viewport()
        self._sync_tick_timer()

    # ------------------------------------------------------------------ #
    #  World & Manifest Loading
    # ------------------------------------------------------------------ #

    def load_manifest(self, manifest_name: str) -> World3D:
        """Load a 3D world bundle from `AssetManager` and attach it to the viewport."""
        world_spec = self.assets.load_world_bundle(str(manifest_name))
        w = World3D()
        World3DBuilder.build(w, world_spec)
        if w.gravity == 0.0:
            w.gravity = -18.0
        self.world = w
        return w

    def _on_manifest_changed(self, *_args: Any) -> None:
        name = str(self.manifest or '').strip()
        if name:
            self.load_manifest(name)

    def _on_world_changed(self, *_args: Any) -> None:
        self._attach_world_instance(self.world)

    def _attach_world_instance(self, world: Any) -> None:
        if world is None:
            self._attached_world_id = None
            return
        if id(world) == self._attached_world_id:
            return
        self._attached_world_id = id(world)
        world.update(0.0)
        self.renderer.attach_world(world)
        self._sync_camera_target()
        self._sync_viewport()
        self.renderer.sync()

    # ------------------------------------------------------------------ #
    #  Viewport, Stencil & Camera Sync
    # ------------------------------------------------------------------ #
    def _sync_controller_props(self, *_args: Any) -> None:
        self.controller.set_preset(str(self.control_preset))
        self.controller.fly_speed = float(self.camera_speed)
        self.controller.mouse_sensitivity = float(self.mouse_sensitivity)
        self.controller.invert_y = bool(self.invert_y)
        self.controller.invert_x = bool(self.invert_x)

    def _sync_bg_color(self, *_args: Any) -> None:
        self._bg_color_instr.rgba = tuple(self.background_color)

    def _sync_viewport(self, *_args: Any) -> None:
        self._bg_rect_instr.pos = self.pos
        self._bg_rect_instr.size = self.size
        self._stencil_rect.pos = self.pos
        self._stencil_rect.size = self.size
        self._stencil_unuse_rect.pos = self.pos
        self._stencil_unuse_rect.size = self.size
        self._flash_rect_instr.pos = self.pos
        self._flash_rect_instr.size = self.size

        w = float(self.width) if self.width > 1 else float(Window.width)
        h = float(self.height) if self.height > 1 else float(Window.height)
        self.renderer.set_viewport(w, h)

        if self._overlay_shader_rect is not None and self._overlay_ctx is not None:
            self._overlay_shader_rect.pos = self.pos
            self._overlay_shader_rect.size = self.size
            self._overlay_ctx['u_resolution'] = (max(1.0, float(self.width)), max(1.0, float(self.height)))

    def _sync_camera_target(self, *_args: Any) -> None:
        w = self.world
        if w is None or self.follow_entity_id is None:
            return
        if hasattr(w, 'watch'):
            w.watch(self.follow_entity_id, mode=str(self.camera_mode))

    def _sync_camera_mode(self, *_args: Any) -> None:
        w = self.world
        cam = getattr(w, 'active_camera', None) if w is not None else None
        if cam is not None and hasattr(cam, 'set_mode'):
            cam.set_mode(str(self.camera_mode))


    # ------------------------------------------------------------------ #
    #  Post-Process / Camera / Visor Overlays
    # ------------------------------------------------------------------ #

    def _on_overlay_prop_changed(self, *_args: Any) -> None:
        self._sync_overlay_visuals()

    def _resolve_active_overlay(self) -> tuple[str, tuple[float, float, float, float], dict[str, Any]]:
        """Combine widget, world screen-effect, and active camera overlay settings."""
        shader_name = str(self.overlay_shader or '').strip()
        base_col = tuple(float(v) for v in self.overlay_color[:4]) if len(self.overlay_color) >= 4 else (0.0, 0.0, 0.0, 0.0)
        extra_uniforms: dict[str, Any] = {}

        w = self.world
        if w is not None:
            cam = getattr(w, 'active_camera', None)
            if cam is not None:
                cam_sh = str(getattr(cam, 'overlay_shader', '') or '').strip()
                if cam_sh:
                    shader_name = cam_sh
                cam_col = getattr(cam, 'overlay_color', None)
                if isinstance(cam_col, (list, tuple)) and len(cam_col) >= 4 and cam_col[3] > 0.001:
                    base_col = (float(cam_col[0]), float(cam_col[1]), float(cam_col[2]), float(cam_col[3]))
                cam_uni = getattr(cam, 'overlay_uniforms', None)
                if isinstance(cam_uni, dict):
                    extra_uniforms.update(cam_uni)

            w_sh = str(getattr(w, 'screen_overlay_shader', '') or '').strip()
            if w_sh:
                shader_name = w_sh
            w_col = getattr(w, 'screen_overlay_color', None)
            if isinstance(w_col, (list, tuple)) and len(w_col) >= 4 and w_col[3] > 0.001:
                base_col = (float(w_col[0]), float(w_col[1]), float(w_col[2]), float(w_col[3]))
            w_uni = getattr(w, 'screen_overlay_uniforms', None)
            if isinstance(w_uni, dict):
                extra_uniforms.update(w_uni)

            flash = getattr(w, 'screen_flash_color', None)
            if isinstance(flash, (list, tuple)) and len(flash) >= 4 and flash[3] > 0.001:
                fa = float(flash[3])
                ba = base_col[3]
                out_a = fa + ba * (1.0 - fa)
                if out_a > 1e-5:
                    base_col = (
                        (float(flash[0]) * fa + base_col[0] * ba * (1.0 - fa)) / out_a,
                        (float(flash[1]) * fa + base_col[1] * ba * (1.0 - fa)) / out_a,
                        (float(flash[2]) * fa + base_col[2] * ba * (1.0 - fa)) / out_a,
                        out_a,
                    )

        return shader_name, base_col, extra_uniforms

    def _rebuild_overlay_shader(self, shader_name: str) -> None:
        if shader_name == self._active_overlay_shader_name:
            return

        if self._overlay_ctx is not None:
            if self._overlay_ctx in self.canvas.after.children:
                self.canvas.after.remove(self._overlay_ctx)
            self._overlay_ctx = None
            self._overlay_shader_rect = None
            self._overlay_shader_color = None

        self._active_overlay_shader_name = shader_name
        if not shader_name:
            return

        try:
            shader = self.assets.load_shader(shader_name)
        except Exception as exc:
            print(f'[Scene3dView] Не удалось загрузить оверлей-шейдер {shader_name!r}: {exc}')
            self._active_overlay_shader_name = ''
            return

        ctx = RenderContext(
            use_parent_projection=True,
            use_parent_modelview=True,
            vs=shader.vertex_source,
            fs=shader.fragment_source,
        )
        if not ctx.shader.success:
            print(f'[Scene3dView] Ошибка компиляции оверлей-шейдера {shader_name!r}: {ctx.shader.log}')
            self._active_overlay_shader_name = ''
            return

        with ctx:
            self._overlay_shader_color = Color(1.0, 1.0, 1.0, 1.0)
            self._overlay_shader_rect = Rectangle(pos=self.pos, size=self.size)

        for k, v in shader.uniforms.items():
            ctx[k] = v
        ctx['u_time'] = self._overlay_time
        ctx['u_resolution'] = (max(1.0, float(self.width)), max(1.0, float(self.height)))

        self._overlay_ctx = ctx
        # Insert inside canvas.after right before StencilUnUse (index 2 after _flash_color_instr & _flash_rect_instr)
        self.canvas.after.insert(2, ctx)

    def _sync_overlay_visuals(self, dt: float = 0.0) -> None:
        shader_name, rgba, extra_uniforms = self._resolve_active_overlay()
        if shader_name != self._active_overlay_shader_name:
            self._rebuild_overlay_shader(shader_name)

        self._flash_color_instr.rgba = rgba

        if self._overlay_ctx is not None:
            if dt > 0.0:
                self._overlay_time += dt
            self._overlay_ctx['u_time'] = self._overlay_time
            self._overlay_ctx['u_resolution'] = (max(1.0, float(self.width)), max(1.0, float(self.height)))
            for k, v in extra_uniforms.items():
                self._overlay_ctx[k] = v
            self._overlay_ctx.ask_update()

    # ------------------------------------------------------------------ #
    #  Simulation Loop & Input
    # ------------------------------------------------------------------ #

    def _sync_tick_timer(self, *_args: Any) -> None:
        if self.auto_tick:
            Engine.loop.target_fps = max(1.0, float(self.target_fps))
            Engine.loop.set_tick_callback(self._on_frame_tick)
            Engine.loop.start()
        elif Engine.loop.is_running:
            Engine.loop.stop()

    def _on_frame_tick(self, dt: float, state: InputState) -> None:
        clamped_dt = min(dt, 0.1)
        if callable(self.input_handler):
            self.input_handler(clamped_dt, state)
        self.update(clamped_dt, state)

    def on_touch_down(self, touch: Any) -> bool:
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        touch.grab(self)
        self._active_pointer_id = getattr(touch, 'uid', None)
        Engine.inputs.feed_touch_down(touch)
        return True

    def on_touch_move(self, touch: Any) -> bool:
        if touch.grab_current is self or self.collide_point(*touch.pos):
            Engine.inputs.feed_touch_move(touch)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch: Any) -> bool:
        if touch.grab_current is self:
            touch.ungrab(self)
            self._active_pointer_id = None
            Engine.inputs.feed_touch_up(touch)
            return True
        if self.collide_point(*touch.pos):
            Engine.inputs.feed_touch_up(touch)
            return True
        return super().on_touch_up(touch)

    @staticmethod
    def _warp_cursor_to_window_center() -> tuple[float, float] | None:
        cx = int(Window.width * 0.5)
        cy = int(Window.height * 0.5)
        try:
            import ctypes
            if hasattr(ctypes, 'windll'):
                # Window.left / Window.top are top-left screen coordinates in Windows
                sx = int(getattr(Window, 'left', 0)) + cx
                sy = int(getattr(Window, 'top', 0)) + cy
                ctypes.windll.user32.SetCursorPos(sx, sy)
                return (float(cx), float(cy))
        except Exception:
            pass
        return None

    def _set_pointer_lock(self, locked: bool) -> None:
        if getattr(self, '_pointer_locked', False) == locked:
            return
        self._pointer_locked = locked
        self._last_fp_pos: tuple[float, float] | None = None
        self._skip_warp_event: bool = False
        Window.show_cursor = not locked
        try:
            if locked and hasattr(Window, 'grab_mouse'):
                Window.grab_mouse()
            elif not locked and hasattr(Window, 'ungrab_mouse'):
                Window.ungrab_mouse()
        except Exception:
            pass
        if locked:
            warped = self._warp_cursor_to_window_center()
            if warped is not None:
                self._skip_warp_event = True
                self._last_fp_pos = warped

    def _on_window_mouse_pos(self, _window: Any, pos: tuple[float, float]) -> None:
        if not Window.focus or not self.camera_controls:
            self._last_fp_pos = None
            return
        cam = getattr(self.world, 'active_camera', None) if self.world is not None else None
        is_fp = getattr(cam, 'mode', 'third_person') == 'first_person'
        if is_fp and getattr(self.controller, 'mouse_look_fp', True):
            px, py = float(pos[0]), float(pos[1])
            if getattr(self, '_skip_warp_event', False):
                self._skip_warp_event = False
                self._last_fp_pos = (px, py)
                return

            if self._last_fp_pos is None:
                self._last_fp_pos = (px, py)
                return

            dx = px - self._last_fp_pos[0]
            dy = py - self._last_fp_pos[1]
            self._last_fp_pos = (px, py)

            if abs(dx) > 0.0 or abs(dy) > 0.0:
                sens = float(self.fp_mouse_sensitivity)
                sx = -1.0 if self.controller.invert_x else 1.0
                sy = -1.0 if self.controller.invert_y else 1.0
                cam.rotate(dx * sens * sx, dy * sens * sy)

            # When cursor approaches within 80px of any window edge, warp it back to center seamlessly
            margin = 80.0
            if px < margin or px > (Window.width - margin) or py < margin or py > (Window.height - margin):
                warped = self._warp_cursor_to_window_center()
                if warped is not None:
                    self._skip_warp_event = True
                    self._last_fp_pos = warped
            return

        self._last_fp_pos = None
        if self.collide_point(*pos):
            self.controller.feed_mouse_pos(float(pos[0]), float(Window.height) - float(pos[1]))            

    def _update_camera_controls(self, dt: float, state: InputState) -> None:
        if not self.camera_controls or self.world is None:
            return
        cam = getattr(self.world, 'active_camera', None)
        if cam is None:
            return

        # 1. Pointer drag rotation
        btn = int(self.rotate_button)
        if self._active_pointer_id is None:
            for ptr in state.pointers.values():
                if ptr.active and ptr.button == btn and self.collide_point(ptr.x, ptr.y):
                    self._active_pointer_id = ptr.id
                    self._last_pointer_pos = (ptr.x, ptr.y)
                    break
        else:
            ptr = state.pointers.get(self._active_pointer_id)
            if ptr is None or not ptr.active or ptr.just_released:
                self._active_pointer_id = None
                self._last_pointer_pos = None
            elif self._last_pointer_pos is not None:
                dx = ptr.x - self._last_pointer_pos[0]
                dy = ptr.y - self._last_pointer_pos[1]
                if dx != 0.0 or dy != 0.0:
                    sens = float(self.mouse_sensitivity)
                    cam.rotate(dx * sens, dy * sens)
                self._last_pointer_pos = (ptr.x, ptr.y)

        # 2. Free-camera WASD / EQ flight when in 'free' mode (target is None)
        if getattr(cam, 'mode', 'free') == 'free' and getattr(cam, 'target', None) is None:
            step = float(self.camera_speed) * dt
            fx, fz = cam.forward_xz
            rx, rz = cam.right_xz
            if state.is_key_down('w') or state.is_key_down('up'):
                cam.x += fx * step
                cam.z += fz * step
            if state.is_key_down('s') or state.is_key_down('down'):
                cam.x -= fx * step
                cam.z -= fz * step
            if state.is_key_down('a') or state.is_key_down('left'):
                cam.x -= rx * step
                cam.z -= rz * step
            if state.is_key_down('d') or state.is_key_down('right'):
                cam.x += rx * step
                cam.z += rz * step
            if state.is_key_down('e'):
                cam.y += step
            if state.is_key_down('q'):
                cam.y -= step

    def _resolve_target_entity(self) -> Any:
        if self.world is None or self.follow_entity_id is None:
            return None
        entities = getattr(self.world, 'entities', None)
        if entities is None:
            return None
        getter = getattr(entities, 'get', None)
        if callable(getter):
            return getter(self.follow_entity_id)
        for ent in entities:
            if getattr(ent, 'entity_id', None) == self.follow_entity_id:
                return ent
        return None


    def update(self, dt: float, input_state: InputState | None = None) -> None:
        """Advance world simulation, controller input, overlay effects, and sync 3D renderer."""
        state = input_state if input_state is not None else Engine.inputs.poll_state()

        if self.world is not None and self.auto_step:
            self.world.update(dt)

        if self.camera_controls and self.world is not None:
            cam = getattr(self.world, 'active_camera', None)
            want_lock = (
                bool(Window.focus)
                and getattr(cam, 'mode', 'third_person') == 'first_person'
                and getattr(self.controller, 'mouse_look_fp', True)
                and self.controller.preset != 'locked'
            )
            self._set_pointer_lock(want_lock)

            target = self._resolve_target_entity()
            self.controller.update(
                dt,
                self.world,
                state,
                target,
                in_focus=bool(Window.focus),
            )
        else:
            self._set_pointer_lock(False)

        if self.world is not None:
            self.renderer.sync()
        self._sync_overlay_visuals(dt)

from kivy.factory import Factory
Factory.register('Scene3dView', cls=Scene3dView)
