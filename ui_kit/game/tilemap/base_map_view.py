from __future__ import annotations

from abc import abstractmethod
from typing import Any
import math

from di.engine import Engine
from input_kit.state import InputState

from kivy.graphics import (
    Color, Line, PopMatrix, PushMatrix, Rectangle, Scale,
    StencilPop, StencilPush, StencilUnUse, StencilUse, Translate,
    RenderContext
)
from kivy.properties import (
    BooleanProperty, ListProperty, NumericProperty, 
    StringProperty, ObjectProperty, OptionProperty,
)
from kivy.uix.widget import Widget

from ...mixins.auto_size_mixin import AutoSizeMixin
from asset_kit.manager.asset_manager import AssetManager
from di.engine import Engine



class BaseMapView(AutoSizeMixin, Widget):
    """Abstract single-widget map viewport with camera pan/zoom, culling, and box selection."""

    world = ObjectProperty(None, allownone=True)
    background_color = ListProperty([0.12, 0.14, 0.17, 1.0])
    background_shader = StringProperty('')

    # Camera state in world-pixel coordinates
    camera_x = NumericProperty(0.0)
    camera_y = NumericProperty(0.0)
    zoom = NumericProperty(1.0)
    min_zoom = NumericProperty(0.25)
    max_zoom = NumericProperty(4.0)
    zoom_step = NumericProperty(1.15)

    # Camera follow modes
    follow_entity_id = ObjectProperty(None, allownone=True)
    camera_follow_selection = BooleanProperty(False)
    follow_smooth = BooleanProperty(True)
    follow_lerp = NumericProperty(8.0)
    camera_follow_selection = BooleanProperty(True)

    # Interaction modes
    selection_mode = OptionProperty('box', options=('none', 'single', 'box', 'pan'))
    pan_button = OptionProperty('middle', options=('none','middle', 'right', 'left', 'any'))
    box_select_button = OptionProperty('left', options=('left', 'right', 'none'))
    drag_threshold = NumericProperty(8.0)

    box_fill_color = ListProperty([0.25, 0.65, 1.0, 0.18])
    box_border_color = ListProperty([0.35, 0.78, 1.0, 0.85])

    # Simulation loop
    auto_tick = BooleanProperty(True)
    target_fps = NumericProperty(60.0)

    # Events
    cell_tap = ObjectProperty(None, allownone=True)
    cell_right_click = ObjectProperty(None, allownone=True)
    box_selected = ObjectProperty(None, allownone=True)
    input_handler = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs: Any) -> None:
        self._tick_event = None
        self._dirty_render: bool = True
        self._follow_target = None
        self._follow_last_cell = None

        self._active_touch: Any = None
        self._gesture_kind: str = ''
        self._touch_start_screen: tuple[float, float] = (0.0, 0.0)
        self._touch_last_screen: tuple[float, float] = (0.0, 0.0)
        self._box_current_screen: tuple[float, float] = (0.0, 0.0)

        super().__init__(**kwargs)

        self._bg_shader_ctx: RenderContext | None = None
        self._bg_shader_color: Color | None = None
        self._bg_shader_rect: Rectangle | None = None
        self._bg_shader_time: float = 0.0

        with self.canvas.before:
            self._bg_color_instr = Color(*self.background_color)
            self._bg_rect_instr = Rectangle(pos=self.pos, size=self.size)
            StencilPush()
            self._stencil_rect = Rectangle(pos=self.pos, size=self.size)
            StencilUse()
            PushMatrix()
            self._cam_translate = Translate(self.x - self.camera_x, self.y - self.camera_y, 0.0)
            self._cam_scale = Scale(self.zoom, self.zoom, 1.0)

        with self.canvas.after:
            PopMatrix()
            StencilUnUse()
            self._stencil_unuse_rect = Rectangle(pos=self.pos, size=self.size)
            StencilPop()
            self._box_fill_instr = Color(0.0, 0.0, 0.0, 0.0)
            self._box_fill_rect = Rectangle(pos=(0.0, 0.0), size=(0.0, 0.0))
            self._box_line_instr = Color(0.0, 0.0, 0.0, 0.0)
            self._box_line_instr_geom = Line(rectangle=(0.0, 0.0, 0.0, 0.0), width=1.25)

        self.bind(
            pos=self._sync_camera_transform,
            size=self._sync_camera_transform,
            camera_x=self._sync_camera_transform,
            camera_y=self._sync_camera_transform,
            zoom=self._sync_camera_transform,
            background_color=self._sync_bg_color,
            background_shader=self._rebuild_bg_shader,
            auto_tick=self._sync_tick_timer,
            target_fps=self._sync_tick_timer,
            world=self._on_world_changed,
        )
        self._rebuild_bg_shader()
        self._sync_tick_timer()
        

    # ------------------------------------------------------------------ #
    #  Dirty / redraw API
    # ------------------------------------------------------------------ #

    def request_redraw(self) -> None:
        self._dirty_render = True

    def request_terrain_redraw(self) -> None:
        self._dirty_render = True

    def request_entities_redraw(self) -> None:
        self._dirty_render = True

    def _on_world_changed(self, *_args: Any) -> None:
        self.request_redraw()

    def _sync_bg_color(self, *_args: Any) -> None:
        if self._bg_shader_color is not None:
            self._bg_shader_color.rgba = tuple(self.background_color)
        else:
            self._bg_color_instr.rgba = tuple(self.background_color)

    def _sync_camera_transform(self, *_args: Any) -> None:
        self._bg_rect_instr.pos = self.pos
        self._bg_rect_instr.size = self.size
        self._stencil_rect.pos = self.pos
        self._stencil_rect.size = self.size
        self._stencil_unuse_rect.pos = self.pos
        self._stencil_unuse_rect.size = self.size

        # Округляем экранный сдвиг до целого пикселя, чтобы линии сетки и края тайлов не мерцали
        tx = round(self.x - self.camera_x * self.zoom)
        ty = round(self.y - self.camera_y * self.zoom)
        self._cam_translate.x = tx
        self._cam_translate.y = ty
        self._cam_scale.x = self.zoom
        self._cam_scale.y = self.zoom

        if self._bg_shader_rect is not None and self._bg_shader_ctx is not None:
            self._bg_shader_rect.pos = self.pos
            self._bg_shader_rect.size = self.size
            self._bg_shader_ctx['u_resolution'] = (float(self.width or 1), float(self.height or 1))
            
        self.request_redraw()

    # ------------------------------------------------------------------ #
    #  Simulation loop
    # ------------------------------------------------------------------ #

    def _sync_tick_timer(self, *_args: Any) -> None:
        if self.auto_tick:
            Engine.loop.target_fps = max(1.0, float(self.target_fps))
            Engine.loop.set_tick_callback(self._on_frame_tick)
            Engine.loop.start()
        else:
            if Engine.loop.is_running:
                Engine.loop.stop()

    def _on_frame_tick(self, dt: float, state: InputState) -> None:
        clamped_dt = min(dt, 0.1)
        if callable(self.input_handler):
            self.input_handler(clamped_dt, state)
        self.update(clamped_dt)

    def update(self, dt: float) -> None:
        if self.world is not None and hasattr(self.world, 'tick'):
            self.world.tick(dt)
        elif self.world is not None and hasattr(self.world, 'update'):
            self.world.update(dt)
        self.step_visual_animations(dt)
        if self._bg_shader_ctx is not None:
            self._bg_shader_time += dt
            self._bg_shader_ctx['u_time'] = self._bg_shader_time
            self._bg_shader_ctx.ask_update()
            
        self._step_camera_follow(dt)
        if self._dirty_render:
            self.render_map()
            self._dirty_render = False

    def step_visual_animations(self, dt: float) -> None:
        """Override in subclasses to advance shared tile/entity animation players."""

    @abstractmethod
    def render_map(self) -> None:
        """Render visible map layers and entities inside the transformed world canvas."""

    # ------------------------------------------------------------------ #
    #  Camera follow
    # ------------------------------------------------------------------ #

    def _resolve_follow_entity(self) -> Any:
        if self.follow_entity_id is None or self.world is None:
            return None
        entities = getattr(self.world, 'entities', None)
        if entities is None:
            return None
        getter = getattr(entities, 'get', None)
        if callable(getter):
            try:
                return getter(self.follow_entity_id)
            except Exception:
                return None
        for ent in entities:
            if getattr(ent, 'entity_id', None) == self.follow_entity_id:
                return ent
        return None

    def _compute_selection_center(self) -> Any:
        """Return average (row + 0.5, col + 0.5, elevation) of all alive selected entities."""
        if self.world is None:
            return None
        selection = getattr(self.world, 'selection', None)
        entities = getattr(self.world, 'entities', None)
        selected_ids = getattr(selection, 'selected_ids', None)
        if not selected_ids or entities is None:
            return None

        sum_r = 0.0
        sum_c = 0.0
        count = 0
        last_elev = 0
        tmap = self.active_map

        for eid in selected_ids:
            getter = getattr(entities, 'get', None)
            ent = getter(eid) if callable(getter) else None
            if ent is None or getattr(ent, 'destroyed', False):
                continue
            sum_r += float(getattr(ent, 'row', 0.0)) + 0.5
            sum_c += float(getattr(ent, 'col', 0.0)) + 0.5
            count += 1
            if tmap is not None:
                er, ec = int(ent.row), int(ent.col)
                if tmap.in_bounds(er, ec):
                    last_elev = tmap.get_elevation(er, ec)

        if count == 0:
            return None
        return (sum_r / count, sum_c / count, last_elev)

    def _move_camera_towards(self, target_row: float, target_col: float, elev: int, dt: float) -> None:
        tmap = self.active_map
        if tmap is None or self.width <= 0 or self.height <= 0:
            return

        wx, wy = self.world_to_canvas_px(target_row, target_col, elevation=elev)
        view_w = self.width / self.zoom
        view_h = self.height / self.zoom

        desired_cx = wx - view_w * 0.5
        desired_cy = wy - view_h * 0.5

        # Сначала ограничиваем целевую точку границами карты, а потом делаем lerp!
        # Тогда камера не упирается в стенку и не «отпрыгивает» обратно каждый кадр.
        step = self._step_px()
        if self.projection == 'iso':
            min_wx = -tmap.rows * (step * 0.5)
            max_wx = tmap.cols * (step * 0.5)
            min_wy = -tmap.cols * (step * 0.25)
            max_wy = tmap.rows * (step * 0.25)
        else:
            min_wx, max_wx = 0.0, tmap.cols * step
            min_wy, max_wy = 0.0, tmap.rows * step

        map_w = max_wx - min_wx
        map_h = max_wy - min_wy

        if map_w <= view_w:
            target_cx = min_wx - (view_w - map_w) * 0.5
        else:
            target_cx = max(min_wx, min(max_wx - view_w, desired_cx))

        if map_h <= view_h:
            target_cy = min_wy - (view_h - map_h) * 0.5
        else:
            target_cy = max(min_wy, min(max_wy - view_h, desired_cy))

        if self.follow_smooth:
            # Используем сглаженный коэффициент, устойчивый к скачкам dt
            alpha = 1.0 - math.exp(-max(0.0, float(self.follow_lerp)) * min(dt, 0.033))
            dx = target_cx - self.camera_x
            dy = target_cy - self.camera_y
            # Мёртвая зона 0.15 пикселя, чтобы камера полностью замирала при остановке юнитов
            if abs(dx) > 0.15:
                self.camera_x += dx * alpha
            else:
                self.camera_x = target_cx
            if abs(dy) > 0.15:
                self.camera_y += dy * alpha
            else:
                self.camera_y = target_cy
        else:
            self.camera_x = target_cx
            self.camera_y = target_cy

    def _step_camera_follow(self, dt: float) -> None:
        if getattr(self, '_follow_paused_by_pan', False):
            return

        ent = self._resolve_follow_entity()
        if ent is not None:
            if getattr(ent, 'destroyed', False):
                self.follow_entity_id = None
                self._follow_target = None
                return
            tmap = self.active_map
            er, ec = int(ent.row), int(ent.col)
            elev = tmap.get_elevation(er, ec) if (tmap is not None and tmap.in_bounds(er, ec)) else 0
            self._move_camera_towards(float(ent.row) + 0.5, float(ent.col) + 0.5, elev, dt)
            return

        if self.follow_entity_id is not None:
            self.follow_entity_id = None
            self._follow_target = None

        if self.camera_follow_selection:
            center = self._compute_selection_center()
            if center is not None:
                avg_r, avg_c, elev = center
                self._move_camera_towards(avg_r, avg_c, elev, dt)

    def _cancel_follow(self) -> None:
        self._follow_target = None
        self._follow_last_cell = None
        self._follow_paused_by_pan = True
        if self.follow_entity_id is not None:
            self.follow_entity_id = None

    def resume_follow(self) -> None:
        """Resume camera tracking after a manual pan gesture."""
        self._follow_paused_by_pan = False

    def set_follow_target(self, entity_id: Any) -> None:
        self.follow_entity_id = entity_id
        self._follow_last_cell = None
        self._follow_paused_by_pan = False

    # ------------------------------------------------------------------ #
    #  Coordinate transforms
    # ------------------------------------------------------------------ #

    def screen_to_canvas_space(self, sx: float, sy: float) -> tuple[float, float]:
        wx = (sx - self.x) / self.zoom + self.camera_x
        wy = (sy - self.y) / self.zoom + self.camera_y
        return (wx, wy)

    def canvas_to_screen_space(self, wx: float, wy: float) -> tuple[float, float]:
        sx = self.x + (wx - self.camera_x) * self.zoom
        sy = self.y + (wy - self.camera_y) * self.zoom
        return (sx, sy)

    @abstractmethod
    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        ...

    @abstractmethod
    def world_to_screen(self, row: float, col: float) -> tuple[float, float]:
        ...

    def clamp_camera(self) -> None:
        tmap = self.active_map
        if tmap is None or self.width <= 0 or self.height <= 0:
            return

        step = self._step_px()
        view_w = self.width / self.zoom
        view_h = self.height / self.zoom

        if self.projection == 'iso':
            min_wx = -tmap.rows * (step * 0.5)
            max_wx = tmap.cols * (step * 0.5)
            min_wy = -tmap.cols * (step * 0.25)
            max_wy = tmap.rows * (step * 0.25)
        else:
            min_wx, max_wx = 0.0, tmap.cols * step
            min_wy, max_wy = 0.0, tmap.rows * step

        map_w = max_wx - min_wx
        map_h = max_wy - min_wy

        if map_w <= view_w:
            self.camera_x = min_wx - (view_w - map_w) * 0.5
        else:
            self.camera_x = max(min_wx, min(max_wx - view_w, self.camera_x))

        if map_h <= view_h:
            self.camera_y = min_wy - (view_h - map_h) * 0.5
        else:
            self.camera_y = max(min_wy, min(max_wy - view_h, self.camera_y))

    def center_on(self, row: float, col: float, *, clamp: bool = True) -> None:
        """Center camera on cell center ``(row, col)`` — pass ``r + 0.5, c + 0.5``."""
        tmap = self.active_map
        elev = 0
        if tmap is not None and tmap.in_bounds(int(row), int(col)):
            elev = tmap.get_elevation(int(row), int(col))

        wx, wy = self.world_to_canvas_px(row, col, elevation=elev)
        self.camera_x = wx - (self.width * 0.5) / self.zoom
        self.camera_y = wy - (self.height * 0.5) / self.zoom
        if clamp:
            self.clamp_camera()

    def set_zoom_at(self, new_zoom: float, anchor_sx: float, anchor_sy: float) -> None:
        clamped = max(float(self.min_zoom), min(float(self.max_zoom), float(new_zoom)))
        if abs(clamped - self.zoom) < 1e-6:
            return

        wx_before, wy_before = self.screen_to_canvas_space(anchor_sx, anchor_sy)
        self.zoom = clamped
        self.camera_x = wx_before - (anchor_sx - self.x) / self.zoom
        self.camera_y = wy_before - (anchor_sy - self.y) / self.zoom

    # ------------------------------------------------------------------ #
    #  Pointer input
    # ------------------------------------------------------------------ #

    def _update_box_overlay(self, visible: bool) -> None:
        if not visible:
            self._box_fill_instr.rgba = (0.0, 0.0, 0.0, 0.0)
            self._box_line_instr.rgba = (0.0, 0.0, 0.0, 0.0)
            return

        x0, y0 = self._touch_start_screen
        x1, y1 = self._box_current_screen
        rx, ry = min(x0, x1), min(y0, y1)
        rw, rh = abs(x1 - x0), abs(y1 - y0)

        self._box_fill_instr.rgba = tuple(self.box_fill_color)
        self._box_fill_rect.pos = (rx, ry)
        self._box_fill_rect.size = (rw, rh)

        self._box_line_instr.rgba = tuple(self.box_border_color)
        self._box_line_instr_geom.rectangle = (rx, ry, rw, rh)

    def on_touch_down(self, touch: Any) -> bool:
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)

        Engine.inputs.feed_touch_down(touch)

        btn = getattr(touch, 'button', 'left')
        if btn == 'scrollup':
            self.set_zoom_at(self.zoom * self.zoom_step, touch.x, touch.y)
            return True
        if btn == 'scrolldown':
            self.set_zoom_at(self.zoom / self.zoom_step, touch.x, touch.y)
            return True

        touch.grab(self)
        self._active_touch = touch
        self._touch_start_screen = (float(touch.x), float(touch.y))
        self._touch_last_screen = (float(touch.x), float(touch.y))
        self._box_current_screen = (float(touch.x), float(touch.y))

        if btn == self.pan_button or (self.pan_button == 'any' and btn in ('left', 'middle', 'right')):
            self._gesture_kind = 'pan'
        elif btn == 'right':
            self._gesture_kind = 'right_click'
        elif self.selection_mode == 'pan' and btn == 'left':
            self._gesture_kind = 'pan'
        else:
            self._gesture_kind = 'click'

        return True


    def on_touch_move(self, touch: Any) -> bool:
        if touch.grab_current is not self or touch is not self._active_touch:
            return super().on_touch_move(touch)

        Engine.inputs.feed_touch_move(touch)

        sx, sy = float(touch.x), float(touch.y)
        lx, ly = self._touch_last_screen
        dx, dy = sx - lx, sy - ly
        self._touch_last_screen = (sx, sy)

        if self._gesture_kind == 'pan':
            self._cancel_follow()
            self.camera_x -= dx / self.zoom
            self.camera_y -= dy / self.zoom
            return True

        start_x, start_y = self._touch_start_screen
        dist = ((sx - start_x) ** 2 + (sy - start_y) ** 2) ** 0.5
        if self._gesture_kind == 'click' and dist >= self.drag_threshold:
            if self.selection_mode == 'box' and getattr(touch, 'button', 'left') == self.box_select_button:
                self._gesture_kind = 'box'
            elif self.pan_button != 'none':
                self._gesture_kind = 'pan'
                self._cancel_follow()

        if self._gesture_kind == 'box':
            self._box_current_screen = (sx, sy)
            self._update_box_overlay(True)
            return True

        return True


    def on_touch_up(self, touch: Any) -> bool:
        if touch.grab_current is not self or touch is not self._active_touch:
            return super().on_touch_up(touch)

        Engine.inputs.feed_touch_up(touch)

        touch.ungrab(self)
        self._active_touch = None
        sx, sy = float(touch.x), float(touch.y)

        if self._gesture_kind == 'box':
            self.resume_follow()
            self._update_box_overlay(False)
            x0, y0 = self._touch_start_screen
            if abs(sx - x0) < 12.0 and abs(sy - y0) < 12.0:
                r, c = self.screen_to_world(sx, sy)
                if callable(self.cell_tap):
                    self.cell_tap(self, math.floor(r), math.floor(c))
            else:
                r0, c0 = self.screen_to_world(x0, y0)
                r1, c1 = self.screen_to_world(sx, sy)
                if callable(self.box_selected):
                    self.box_selected(self, r0, c0, r1, c1)
        elif self._gesture_kind == 'click':
            self.resume_follow()
            r, c = self.screen_to_world(sx, sy)
            if callable(self.cell_tap):
                self.cell_tap(self, math.floor(r), math.floor(c))
        elif self._gesture_kind == 'right_click':
            self.resume_follow()
            r, c = self.screen_to_world(sx, sy)
            if callable(self.cell_right_click):
                self.cell_right_click(self, math.floor(r), math.floor(c))

        self._gesture_kind = ''
        return True



    def _rebuild_bg_shader(self, *_args: Any) -> None:
        if self._bg_shader_ctx is not None:
            if self._bg_shader_ctx in self.canvas.before.children:
                self.canvas.before.remove(self._bg_shader_ctx)
            self._bg_shader_ctx = None
            self._bg_shader_color = None
            self._bg_shader_rect = None

        name = str(self.background_shader or '').strip()
        if not name:
            self._bg_color_instr.rgba = tuple(self.background_color)
            return

        try:
            shader = AssetManager.default().load_shader(name)
        except Exception as exc:
            print(f'[BaseMapView] Не удалось загрузить шейдер {name!r}: {exc}')
            self._bg_color_instr.rgba = tuple(self.background_color)
            return

        ctx = RenderContext(
            use_parent_projection=True,
            use_parent_modelview=True,
            vs=shader.vertex_source,
            fs=shader.fragment_source,
        )
        if not ctx.shader.success:
            print(f'[BaseMapView] Ошибка компиляции шейдера {name!r}: {ctx.shader.log}')
            self._bg_color_instr.rgba = tuple(self.background_color)
            return

        with ctx:
            self._bg_shader_color = Color(*self.background_color)
            self._bg_shader_rect = Rectangle(pos=self.pos, size=self.size)

        for k, v in shader.uniforms.items():
            ctx[k] = v
        ctx['u_time'] = self._bg_shader_time
        ctx['u_resolution'] = (float(self.width or 1), float(self.height or 1))

        # Прячем сплошной фоновый прямоугольник и вставляем RenderContext в начало canvas.before
        self._bg_color_instr.rgba = (0.0, 0.0, 0.0, 0.0)
        self._bg_shader_ctx = ctx
        self.canvas.before.insert(0, ctx)