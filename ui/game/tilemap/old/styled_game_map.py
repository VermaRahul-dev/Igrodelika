"""
StyledGameMap — Virtualized 2D tile/grid map widget with pinch/wheel zoom,
Warcraft-style box selection, object/cell hit-testing, and pooled views.
"""
from __future__ import annotations

import math
import weakref
from kivy.effects.scroll import ScrollEffect
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.graphics import Color, InstructionGroup, Line, Rectangle
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
    VariableListProperty,
)
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from ....mixins.auto_size_mixin import AutoSizeMixin
from ....mixins.styled_widget_mixin import StyledWidgetMixin
from .map_pooling_mixin import MapPoolingMixin
from .map_viewport_mixin import MapViewportMixin
from .styled_game_map_adapter import StyledGameMapAdapter


class _MapScrollView(ScrollView):
    """ScrollView separating Warcraft-style box selection from map pan/zoom."""

    def __init__(self, map_widget: StyledGameMap, **kwargs):
        self._map_ref = weakref.ref(map_widget)
        self._touches: list = []
        self._pinch_start_dist: float = 0.0
        self._pinch_start_cell: float = 0.0
        self._pinch_center_win: tuple[float, float] = (0.0, 0.0)
        self._pinching: bool = False

        self._tap_uid: int | None = None
        self._tap_start: tuple[float, float] = (0.0, 0.0)
        self._tap_cell: tuple[int, int] | None = None
        self._tap_obj: object | None = None
        self._lp_ev = None
        self._lp_fired: bool = False

        self._box_uid: int | None = None
        self._box_start_win: tuple[float, float] = (0.0, 0.0)
        self._box_active: bool = False
        self._pan_uid: int | None = None
        self._pan_last: tuple[float, float] = (0.0, 0.0)
        super().__init__(**kwargs)


    def _cancel_lp(self) -> None:
        if self._lp_ev is not None:
            self._lp_ev.cancel()
            self._lp_ev = None

    def _fire_lp(self, _dt: float) -> None:
        self._lp_ev = None
        gm = self._map_ref()
        if gm is None or self._tap_cell is None:
            return
        self._lp_fired = True
        r, c = self._tap_cell
        if callable(gm.cell_long_press):
            gm.cell_long_press(gm, r, c)

    @staticmethod
    def _has_shift() -> bool:
        mods = getattr(Window, 'modifiers', ()) or ()
        return 'shift' in mods

    @staticmethod
    def _has_space() -> bool:
        keys = getattr(Window, '_pressed_keys', set()) or set()
        return 32 in keys

    def _should_start_box(self, gm: StyledGameMap, btn: str) -> bool:
        if gm.selection_mode != 'multiple' or btn != 'left':
            return False
        mode = (gm.box_select_button or 'left').lower()
        if mode == 'none':
            return False
        if mode == 'shift_left':
            return self._has_shift()
        return not self._has_space()

    def _pan_by_pixels(self, dx: float, dy: float) -> None:
        max_dx = float(self._viewport.width) - float(self.width) if self._viewport else 0.0
        max_dy = float(self._viewport.height) - float(self.height) if self._viewport else 0.0
        if max_dx > 0:
            self.scroll_x = max(0.0, min(1.0, float(self.scroll_x) - dx / max_dx))
        if max_dy > 0:
            self.scroll_y = max(0.0, min(1.0, float(self.scroll_y) - dy / max_dy))

    def on_touch_down(self, touch):
        gm = self._map_ref()
        if gm is None or not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)

        if getattr(touch, 'is_mouse_scrolling', False):
            btn = getattr(touch, 'button', '')
            if btn in ('scrolldown', 'scrollup'):
                factor = 1.12 if btn == 'scrolldown' else (1.0 / 1.12)
                gm.zoom_at(gm.cell_size * factor, touch.pos)
                return True

        if self._is_on_scrollbar(touch.pos):
            return super().on_touch_down(touch)

        hit_obj = gm.object_at_win_pos(*touch.pos)
        cell = gm.cell_at_win_pos(*touch.pos)
        btn = getattr(touch, 'button', 'left')

        if btn == 'middle':
            self._pan_uid = touch.uid
            self._pan_last = (float(touch.x), float(touch.y))
            touch.grab(self)
            return True

        if btn == 'right':
            touch.multitouch_sim = False
            if hit_obj is not None:
                if callable(gm.object_right_click):
                    gm.object_right_click(gm, hit_obj)
                return True
            if cell is not None:
                r, c = cell
                if callable(gm.cell_right_click):
                    gm.cell_right_click(gm, r, c)
                return True

        if touch not in self._touches:
            self._touches.append(touch)

        if len(self._touches) >= 2:
            self._cancel_lp()
            self._tap_uid = None
            self._tap_cell = None
            self._tap_obj = None
            if self._box_active:
                gm._clear_selection_box()
            self._box_uid = None
            self._box_active = False
            self.do_scroll_x = True
            self.do_scroll_y = True

            it = iter(self._touches)
            t1, t2 = next(it), next(it)
            dist = math.hypot(t2.x - t1.x, t2.y - t1.y)
            if dist > 4.0:
                self._pinching = True
                self._pinch_start_dist = dist
                self._pinch_start_cell = float(gm.cell_size)
                self._pinch_center_win = ((t1.x + t2.x) * 0.5, (t1.y + t2.y) * 0.5)
                return True

        elif btn in ('left', None):
            self._tap_uid = touch.uid
            self._tap_start = (float(touch.x), float(touch.y))
            self._tap_obj = hit_obj
            self._tap_cell = cell
            self._lp_fired = False
            self._cancel_lp()
            if float(gm.long_press_delay) > 0 and cell is not None:
                self._lp_ev = Clock.schedule_once(self._fire_lp, float(gm.long_press_delay))

            if self._should_start_box(gm, btn or 'left'):
                self._box_uid = touch.uid
                self._box_start_win = (float(touch.x), float(touch.y))
                self._box_active = False
                self.do_scroll_x = False
                self.do_scroll_y = False

        return super().on_touch_down(touch)

    def _is_on_scrollbar(self, pos: tuple[float, float]) -> bool:
        x, y = pos
        bw = max(float(self.bar_width), float(dp(10)))
        if self.do_scroll_y and self._viewport and self._viewport.height > self.height:
            if (self.right - bw) <= x <= self.right and self.y <= y <= self.top:
                return True
        if self.do_scroll_x and self._viewport and self._viewport.width > self.width:
            if self.x <= x <= self.right and self.y <= y <= (self.y + bw):
                return True
        return False
    
    def on_touch_move(self, touch):
        gm = self._map_ref()

        if touch.uid == self._pan_uid and touch.grab_current is self:
            nx, ny = float(touch.x), float(touch.y)
            lx, ly = self._pan_last
            self._pan_last = (nx, ny)
            self._pan_by_pixels(nx - lx, ny - ly)
            return True

        if touch.uid == self._tap_uid and (self._tap_cell is not None or self._tap_obj is not None) and gm is not None:
            sx, sy = self._tap_start
            if math.hypot(float(touch.x) - sx, float(touch.y) - sy) > float(gm.tap_slop):
                self._cancel_lp()
                self._tap_cell = None
                self._tap_obj = None

        if touch.uid == self._box_uid and gm is not None:
            sx, sy = self._box_start_win
            if not self._box_active and math.hypot(float(touch.x) - sx, float(touch.y) - sy) > float(gm.tap_slop):
                self._box_active = True
                self._cancel_lp()
            if self._box_active:
                gm._update_selection_box(self._box_start_win, (float(touch.x), float(touch.y)))
                return True

        if self._pinching and gm is not None and len(self._touches) >= 2:
            it = iter(self._touches)
            t1, t2 = next(it), next(it)
            dist = math.hypot(t2.x - t1.x, t2.y - t1.y)
            if self._pinch_start_dist > 4.0 and dist > 4.0:
                new_size = self._pinch_start_cell * (dist / self._pinch_start_dist)
                gm.zoom_at(new_size, self._pinch_center_win)
            return True

        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.uid == self._pan_uid and touch.grab_current is self:
            touch.ungrab(self)
            self._pan_uid = None
            return True

        if touch.grab_current is not None and touch.grab_current is not self:
            return super().on_touch_up(touch)

        if touch in self._touches:
            self._touches.remove(touch)
        if len(self._touches) < 2:
            self._pinching = False

        gm = self._map_ref()

        if touch.uid == self._box_uid:
            was_box = self._box_active
            start_win = self._box_start_win
            self._box_uid = None
            self._box_active = False
            self.do_scroll_x = True
            self.do_scroll_y = True

            if was_box and gm is not None:
                gm._clear_selection_box()
                self._tap_uid = None
                self._tap_obj = None
                self._tap_cell = None
                objs = gm.objects_in_win_rect(start_win, (float(touch.x), float(touch.y)))
                gm._handle_box_select(objs, additive=self._has_shift())
                return True

        if touch.uid == self._tap_uid:
            self._cancel_lp()
            hit_obj = self._tap_obj
            cell = self._tap_cell
            fired_lp = self._lp_fired
            sx, sy = self._tap_start
            self._tap_uid = None
            self._tap_obj = None
            self._tap_cell = None
            self._lp_fired = False

            moved = math.hypot(float(touch.x) - sx, float(touch.y) - sy)
            if gm is not None and not fired_lp and moved <= float(gm.tap_slop):
                if hit_obj is not None:
                    gm._handle_object_tap(hit_obj, additive=self._has_shift())
                elif cell is not None:
                    r, c = cell
                    if callable(gm.cell_tap):
                        gm.cell_tap(gm, r, c)

        return super().on_touch_up(touch)

class StyledGameMap(MapViewportMixin, MapPoolingMixin, StyledWidgetMixin, FloatLayout):
    """Virtualized 2D tile map with zoom/pan, optional box selection, and pooled views."""

    adapter = ObjectProperty(None, allownone=True)

    cell_size = NumericProperty(dp(48))
    min_cell_size = NumericProperty(dp(16))
    max_cell_size = NumericProperty(dp(128))
    spacing = NumericProperty(dp(1))
    padding = VariableListProperty((0, 0, 0, 0), length=4)
    viewport_margin = NumericProperty(3)

    long_press_delay = NumericProperty(0.45)
    tap_slop = NumericProperty(dp(10))

    selection_mode = OptionProperty('multiple', options=('none', 'single', 'multiple'))
    box_select_button = StringProperty('left')  # 'left' | 'shift_left' | 'none'
    auto_select_on_tap = BooleanProperty(True)
    box_select_color = ColorProperty((0.20, 0.85, 0.35, 0.16))
    box_select_border_color = ColorProperty((0.20, 0.85, 0.35, 0.92))

    cell_tap = ObjectProperty(None, allownone=True)
    cell_long_press = ObjectProperty(None, allownone=True)
    cell_right_click = ObjectProperty(None, allownone=True)
    object_tap = ObjectProperty(None, allownone=True)
    object_right_click = ObjectProperty(None, allownone=True)
    box_select = ObjectProperty(None, allownone=True)

    auto_fit = BooleanProperty(False)
    auto_tick = BooleanProperty(False)
    scale_on_resize = BooleanProperty(True)

    def __init__(self, adapter: StyledGameMapAdapter | None = None, **kwargs):
        kwargs.setdefault('style', '')
        kwargs.setdefault('track_hover', False)
        kwargs.setdefault('allow_ripple', False)

        self._active: dict[tuple[int, int], tuple[str, Widget]] = {}
        self._pools: dict[str, list[Widget]] = {}
        self._active_objects: dict[str, tuple[str, Widget, object]] = {}
        self._object_pools: dict[str, list[Widget]] = {}

        self._layout_scheduled: bool = False
        self._pending_cells: set[tuple[int, int]] = set()
        self._pending_ev: object | None = None
        self._prev_vp_size: tuple[float, float] | None = None
        self._tick_ev = None

        self._sel_box_group = InstructionGroup()
        self._sel_box_fill_color: Color | None = None
        self._sel_box_fill_rect: Rectangle | None = None
        self._sel_box_line_color: Color | None = None
        self._sel_box_line: Line | None = None

        super().__init__(**kwargs)

        self._scroll = _MapScrollView(
            self,
            do_scroll_x=True,
            do_scroll_y=True,
            bar_width=dp(6),
            effect_cls=ScrollEffect,
            scroll_type=['bars', 'content'],
            size_hint=(1, 1),
            pos_hint={'x': 0, 'y': 0},
        )
        self._world = FloatLayout(size_hint=(None, None))
        self.tile_layer = FloatLayout(size_hint=(1, 1), pos_hint={'x': 0, 'y': 0})
        self.overlay_layer = FloatLayout(size_hint=(1, 1), pos_hint={'x': 0, 'y': 0})

        self._world.add_widget(self.tile_layer)
        self._world.add_widget(self.overlay_layer)
        self._scroll.add_widget(self._world)
        super().add_widget(self._scroll)

        if self.canvas is not None:
            self.canvas.after.add(self._sel_box_group)

        self._world.bind(pos=self._on_scroll)
        self._scroll.bind(
            scroll_x=self._on_scroll,
            scroll_y=self._on_scroll,
            size=self._on_viewport_resized,
        )

        self.bind(parent=self._sync_auto_tick)
        if self.auto_tick:
            self._sync_auto_tick()

        self.bind(
            adapter=self._on_adapter_changed,
            cell_size=self._on_geometry_changed,
            spacing=self._on_geometry_changed,
            padding=self._on_geometry_changed,
            auto_fit=self._on_viewport_resized,
            auto_tick=self._sync_auto_tick,
        )

        if adapter is not None:
            self.adapter = adapter
        else:
            self._schedule_layout()
        if self.auto_tick:
            self._sync_auto_tick()

    def _update_selection_box(self, p1_win: tuple[float, float], p2_win: tuple[float, float]) -> None:
        lx1, ly1 = self.to_widget(*p1_win)
        lx2, ly2 = self.to_widget(*p2_win)
        x = max(float(self.x), min(lx1, lx2))
        y = max(float(self.y), min(ly1, ly2))
        x2 = min(float(self.right), max(lx1, lx2))
        y2 = min(float(self.top), max(ly1, ly2))
        w = max(1.0, x2 - x)
        h = max(1.0, y2 - y)

        if self._sel_box_fill_rect is None:
            self._sel_box_group.clear()
            self._sel_box_fill_color = Color(*self.box_select_color)
            self._sel_box_fill_rect = Rectangle(pos=(x, y), size=(w, h))
            self._sel_box_line_color = Color(*self.box_select_border_color)
            self._sel_box_line = Line(rectangle=[x, y, w, h], width=1.2)
            self._sel_box_group.add(self._sel_box_fill_color)
            self._sel_box_group.add(self._sel_box_fill_rect)
            self._sel_box_group.add(self._sel_box_line_color)
            self._sel_box_group.add(self._sel_box_line)
        else:
            self._sel_box_fill_color.rgba = tuple(self.box_select_color)
            self._sel_box_fill_rect.pos = (x, y)
            self._sel_box_fill_rect.size = (w, h)
            self._sel_box_line_color.rgba = tuple(self.box_select_border_color)
            self._sel_box_line.rectangle = [x, y, w, h]

    def _clear_selection_box(self) -> None:
        self._sel_box_group.clear()
        self._sel_box_fill_color = None
        self._sel_box_fill_rect = None
        self._sel_box_line_color = None
        self._sel_box_line = None

    def _handle_object_tap(self, obj, *, additive: bool = False) -> None:
        if self.auto_select_on_tap and self.selection_mode != 'none' and self.adapter is not None:
            sel_fn = getattr(self.adapter, 'select_object', None)
            if callable(sel_fn):
                use_add = additive and (self.selection_mode == 'multiple')
                try:
                    sel_fn(obj, additive=use_add)
                except TypeError:
                    sel_fn(obj)

        if callable(self.object_tap):
            self.object_tap(self, obj)

    def _handle_box_select(self, objs: list, *, additive: bool = False) -> None:
        if self.auto_select_on_tap and self.selection_mode == 'multiple' and self.adapter is not None:
            box_fn = getattr(self.adapter, 'select_in_box', None)
            if callable(box_fn):
                box_fn(objs, additive=additive)

        if callable(self.box_select):
            self.box_select(self, objs)

    def on_parent(self, instance, parent) -> None:
        try:
            self._sync_auto_tick()
        finally:
            super().on_parent(instance, parent)

    def _on_scroll(self, *a) -> None:
        self._layout_visible()

    def _on_adapter_changed(self, _inst, new_adapter: StyledGameMapAdapter | None) -> None:
        if new_adapter is not None:
            new_adapter._map_ref = weakref.ref(self)
        self.notify_data_changed()

    def notify_data_changed(self) -> None:
        for key in list(self._active.keys()):
            self._recycle_cell(key)
        for eid in list(self._active_objects.keys()):
            self._recycle_object(eid)
        self._update_world_size()
        self._scroll.scroll_x = 0.0
        self._scroll.scroll_y = 1.0
        self._layout_visible()
        self._sync_visible_objects(0.0)

    def notify_viewport_changed(self) -> None:
        self._schedule_layout()

    def notify_cell_changed(self, row: int, col: int) -> None:
        self.notify_cells_changed(((row, col),))

    def notify_cells_changed(self, cells) -> None:
        self._pending_cells.update(cells)
        if self._pending_ev is None:
            self._pending_ev = Clock.schedule_once(self._flush_pending_cells, 0)

    def _flush_pending_cells(self, _dt: float) -> None:
        self._pending_ev = None
        if not self._pending_cells or self.adapter is None:
            self._pending_cells.clear()
            return

        csize = float(self.cell_size)
        for key in list(self._pending_cells):
            entry = self._active.get(key)
            if entry is None:
                continue
            r, c = key
            old_type, view = entry
            new_type = self.adapter.get_cell_type(r, c)
            if new_type != old_type:
                self._recycle_cell(key)
                self._acquire_and_place_cell(r, c, new_type, csize)
            else:
                self.adapter.bind_cell(view, r, c, csize)

        self._pending_cells.clear()


Factory.register('StyledGameMap', cls=StyledGameMap)
