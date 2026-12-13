"""
StyledHorizontalRecycleView — horizontally virtualized list with view pooling,
inertial multi-item snapping, infinite loop mode, and single-page mode.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
import time
from typing import Any
import weakref

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.effects.scroll import ScrollEffect
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from asset_kit.screen_metrics import resolve_relative_metric
from ...mixins.styled_widget_mixin import StyledWidgetMixin

_LOOP_MULTIPLIER = 1000


class _HorizontalScrollView(ScrollView):
    """ScrollView that disables arrow-key scrolling and notifies only on owned touch up."""

    def __init__(self, on_touch_release=None, **kwargs):
        kwargs.setdefault('effect_cls', ScrollEffect)
        kwargs.setdefault('bar_width', 0)
        super().__init__(**kwargs)
        self._on_touch_release = on_touch_release
        self._touch_start_x = 0.0
        self._touch_start_t = 0.0
        self._last_x = 0.0
        self._last_t = 0.0
        self._instant_vx = 0.0
        self._tracking_touch = None

    def on_key_down(self, window, keycode, text, modifiers):
        if keycode in (273, 274, 275, 276):
            return False
        return super().on_key_down(window, keycode, text, modifiers)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and not getattr(touch, 'is_mouse_scrolling', False):
            Animation.cancel_all(self, 'scroll_x')
            now = time.monotonic()
            self._touch_start_x = touch.x
            self._touch_start_t = now
            self._last_x = touch.x
            self._last_t = now
            self._instant_vx = 0.0
            self._tracking_touch = touch.uid
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self._tracking_touch == touch.uid:
            now = time.monotonic()
            dt = now - self._last_t
            if dt > 1e-4:
                vx = (touch.x - self._last_x) / dt
                self._instant_vx = 0.65 * vx + 0.35 * self._instant_vx
                self._last_x = touch.x
                self._last_t = now
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        is_tracked = (self._tracking_touch == touch.uid)
        res = super().on_touch_up(touch)
        if is_tracked:
            self._tracking_touch = None
            if self.effect_x:
                self.effect_x.velocity = 0.0
            if callable(self._on_touch_release):
                now = time.monotonic()
                if (now - self._last_t) > 0.08:
                    velocity_x = 0.0
                else:
                    total_dt = max(1e-4, now - self._touch_start_t)
                    avg_vx = (touch.x - self._touch_start_x) / total_dt
                    velocity_x = self._instant_vx if abs(self._instant_vx) > abs(avg_vx) else avg_vx
                self._on_touch_release(velocity_x)
        return res


class StyledHorizontalRecycleView(StyledWidgetMixin, BoxLayout):
    """Virtualized horizontal list with item pooling, inertia, and infinite loop."""

    adapter = ObjectProperty(None, allownone=True)
    spacing = NumericProperty(0)
    padding_left = NumericProperty(0)
    padding_right = NumericProperty(0)
    padding_y = NumericProperty(0)
    overscan = NumericProperty(0)

    item_width = ObjectProperty(0)
    item_width_ratio = NumericProperty(0.0)

    snap_to = OptionProperty('start', options=('start', 'center', 'none'))
    paging_mode = BooleanProperty(False)
    loop = BooleanProperty(False)

    current_index = NumericProperty(0)
    focus = BooleanProperty(False)

    def __init__(self, adapter=None, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('padding', 0)
        kwargs.setdefault('spacing', dp(12))
        kwargs.setdefault('padding_left', dp(12))
        kwargs.setdefault('padding_right', dp(12))
        kwargs.setdefault('padding_y', dp(8))
        kwargs.setdefault('overscan', dp(300))

        self._scroll = None
        super().__init__(**kwargs)

        self._scroll = _HorizontalScrollView(
            do_scroll_x=True,
            do_scroll_y=False,
            size_hint=(1, 1),
            on_touch_release=self._handle_scroll_release,
        )
        self.add_widget(self._scroll)

        self._container = Widget(size_hint=(None, 1), width=0)
        self._scroll.add_widget(self._container)

        self._widths: list[float] = []
        self._offsets: list[float] = []
        self._active: dict[int, tuple[str, Widget]] = {}
        self._pools: dict[str, list[Widget]] = {}

        self._virtual_index: int = 0
        self._layout_scheduled = False
        self._last_viewport_size: tuple[float, float] = (-1.0, -1.0)

        self.bind(
            adapter=self._on_adapter_changed,
            spacing=self._on_metrics_changed,
            padding_left=self._on_metrics_changed,
            padding_right=self._on_metrics_changed,
            padding_y=self._on_metrics_changed,
            item_width=self._on_metrics_changed,
            item_width_ratio=self._on_metrics_changed,
            snap_to=self._on_metrics_changed,
            loop=self._on_metrics_changed,
            size=self._on_self_resized,
        )
        self._scroll.bind(
            size=self._on_viewport_resized,
            scroll_x=lambda *a: self._schedule_layout(),
        )
        Window.bind(on_touch_down=self._on_window_touch)

        self._init_style(theme, explicit)
        Clock.schedule_once(lambda dt: self._force_relayout(), 0)

        if adapter is not None:
            self.adapter = adapter
    # ------------------------------------------------------------------ #
    #  Loop Helpers & Adapter Notifications
    # ------------------------------------------------------------------ #

    def _real_count(self) -> int:
        if self.adapter is None:
            return 0
        return self.adapter.get_count()

    def _is_loop_active(self) -> bool:
        return bool(self.loop and self._real_count() > 1)

    def _virtual_count(self) -> int:
        rc = self._real_count()
        if rc <= 0:
            return 0
        return rc * _LOOP_MULTIPLIER if self._is_loop_active() else rc

    def _to_real_index(self, virtual_idx: int) -> int:
        rc = self._real_count()
        if rc <= 0:
            return 0
        return int(virtual_idx) % rc

    def _center_virtual_index(self, real_idx: int) -> int:
        rc = self._real_count()
        if rc <= 0:
            return 0
        r = int(real_idx) % rc
        if not self._is_loop_active():
            return r
        mid_block = _LOOP_MULTIPLIER // 2
        return mid_block * rc + r

    def _on_adapter_changed(self, instance, adapter):
        if adapter is not None:
            adapter._rv_ref = weakref.ref(self)
        self.notify_data_changed()

    def _resolve_item_width(self, real_index: int, item: Any, vtype: str) -> float:
        vp_w = max(0.0, self._scroll.width)
        base_w = (
            vp_w
            if self.snap_to == 'center'
            else max(0.0, vp_w - float(self.padding_left) - float(self.padding_right))
        )

        if self.item_width_ratio > 0 and vp_w > 0:
            return base_w * float(self.item_width_ratio)

        w_px = resolve_relative_metric(
            self.item_width,
            base_size=base_w,
            viewport_size=(self._scroll.width, self._scroll.height),
        )
        if w_px is not None and w_px > 0:
            return w_px

        if self.adapter is not None and hasattr(self.adapter, 'estimate_width'):
            return float(self.adapter.estimate_width(real_index, item, vtype))
        if vp_w <= 0:
            return 0.0
        return float(dp(220))

    def _build_widths_list(self) -> list[float]:
        rc = self._real_count()
        if rc <= 0 or self.adapter is None:
            return []
        base_widths = [
            self._resolve_item_width(
                i,
                self.adapter.items[i],
                self.adapter.get_view_type(i, self.adapter.items[i]),
            )
            for i in range(rc)
        ]
        if self._is_loop_active():
            return base_widths * _LOOP_MULTIPLIER
        return base_widths

    def notify_data_changed(self):
        for idx in list(self._active.keys()):
            self._recycle_index(idx)

        if self.adapter is None or self._real_count() <= 0:
            self._widths.clear()
            self._offsets.clear()
            self._container.width = 0
            self._virtual_index = 0
            return

        self._widths = self._build_widths_list()
        self._rebuild_offsets()
        self._virtual_index = self._center_virtual_index(int(self.current_index))
        if self.snap_to != 'none' and self._offsets:
            self._scroll_to_virtual_index(self._virtual_index, animate=False)
        self._layout_visible()

    def notify_item_changed(self, index: int):
        rc = self._real_count()
        if self.adapter is None or not (0 <= index < rc):
            return
        item = self.adapter.items[index]
        new_type = self.adapter.get_view_type(index, item)

        for v_idx in list(self._active.keys()):
            if (v_idx % rc) == index:
                old_type, view = self._active[v_idx]
                if old_type == new_type:
                    self.adapter.bind_view(view, index, item)
                else:
                    self._recycle_index(v_idx)

        new_w = self._resolve_item_width(index, item, new_type)
        for v_idx in range(index, len(self._widths), rc):
            self._widths[v_idx] = new_w
        self._rebuild_offsets()
        self._schedule_layout()

    # ------------------------------------------------------------------ #
    #  Geometry & Metrics
    # ------------------------------------------------------------------ #

    def _effective_paddings(self) -> tuple[float, float]:
        pad_l = float(self.padding_left)
        pad_r = float(self.padding_right)
        if self.snap_to == 'center' and self._widths and self._scroll.width > 0:
            first_pad = max(0.0, (self._scroll.width - self._widths[0]) / 2.0)
            last_pad = max(0.0, (self._scroll.width - self._widths[-1]) / 2.0)
            pad_l = max(pad_l, first_pad)
            pad_r = max(pad_r, last_pad)
        return pad_l, pad_r

    def _on_metrics_changed(self, *a):
        self._widths = self._build_widths_list()
        self._rebuild_offsets()
        self._schedule_layout()

    def _on_self_resized(self, *a):
        Clock.schedule_once(self._force_relayout, 0)

    def _force_relayout(self, dt=0):
        if self._scroll.width <= 0 or self._scroll.height <= 0:
            return
        self._last_viewport_size = (-1.0, -1.0)
        self._on_metrics_changed()
        if self.snap_to != 'none' and self._offsets:
            self._virtual_index = self._center_virtual_index(int(self.current_index))
            self._scroll_to_virtual_index(self._virtual_index, animate=False)

    def _on_viewport_resized(self, *a):
        cur_size = (self._scroll.width, self._scroll.height)
        if cur_size[0] <= 0 or cur_size[1] <= 0:
            return
        changed = (
            abs(cur_size[0] - self._last_viewport_size[0]) > 0.5
            or abs(cur_size[1] - self._last_viewport_size[1]) > 0.5
        )
        if not changed:
            return
        self._last_viewport_size = cur_size
        self._on_metrics_changed()
        if self.snap_to != 'none' and self._offsets:
            self._virtual_index = self._center_virtual_index(int(self.current_index))
            self._scroll_to_virtual_index(self._virtual_index, animate=False)

    def _rebuild_offsets(self):
        count = len(self._widths)
        self._offsets = [0.0] * count
        pad_l, pad_r = self._effective_paddings()
        x = pad_l
        sp = float(self.spacing)
        for i in range(count):
            self._offsets[i] = x
            x += self._widths[i] + (sp if i < count - 1 else 0.0)
        total_w = (x + pad_r) if count > 0 else 0.0
        self._container.width = max(total_w, self._scroll.width)

    # ------------------------------------------------------------------ #
    #  Snapping, Inertia & Loop Recentering
    # ------------------------------------------------------------------ #

    def _target_scroll_x_for_virtual_index(self, v_index: int) -> float:
        total_w = self._container.width
        scrollable = max(0.0, total_w - self._scroll.width)
        if scrollable <= 0 or not self._offsets:
            return 0.0

        idx = max(0, min(len(self._offsets) - 1, v_index))
        item_left = self._offsets[idx]
        item_w = self._widths[idx]

        if self.snap_to == 'center':
            target_left = item_left + (item_w - self._scroll.width) / 2.0
        else:
            target_left = item_left - float(self.padding_left)

        target_left = max(0.0, min(scrollable, target_left))
        return target_left / scrollable

    def _recenter_loop_if_needed(self, *a):
        """Незаметно возвращает позицию в центральный блок после завершения анимации."""
        if not self._is_loop_active() or not self._offsets:
            return
        rc = self._real_count()
        centered = self._center_virtual_index(self._virtual_index)
        if abs(self._virtual_index - centered) >= rc:
            self._virtual_index = centered
            self._scroll.scroll_x = self._target_scroll_x_for_virtual_index(centered)
            self._layout_visible()

    def _scroll_to_virtual_index(self, v_index: int, animate: bool = True, duration: float = 0.28):
        if not self._offsets:
            return
        v_idx = max(0, min(len(self._offsets) - 1, int(v_index)))
        self._virtual_index = v_idx
        self.current_index = self._to_real_index(v_idx)
        target_x = self._target_scroll_x_for_virtual_index(v_idx)

        Animation.cancel_all(self._scroll, 'scroll_x')
        if animate:
            anim = Animation(scroll_x=target_x, duration=duration, t='out_cubic')
            anim.bind(on_complete=self._recenter_loop_if_needed)
            anim.start(self._scroll)
        else:
            self._scroll.scroll_x = target_x
            self._recenter_loop_if_needed()

    def scroll_to_index(self, index: int, animate: bool = True, duration: float = 0.28):
        rc = self._real_count()
        if rc <= 0 or not self._offsets:
            return
        target_real = int(index) % rc

        if not self._is_loop_active():
            self._scroll_to_virtual_index(target_real, animate=animate, duration=duration)
            return

        cur_v = self._virtual_index
        cur_real = cur_v % rc
        diff = target_real - cur_real
        if diff > rc / 2.0:
            diff -= rc
        elif diff < -rc / 2.0:
            diff += rc
        self._scroll_to_virtual_index(cur_v + diff, animate=animate, duration=duration)

    def scroll_by_steps(self, delta: int, animate: bool = True, duration: float = 0.28):
        """Сдвигает карусель на заданное число шагов (удобно для кнопок Next/Prev по кругу)."""
        if not self._offsets:
            return
        target_v = self._virtual_index + int(delta)
        if not self._is_loop_active():
            target_v = max(0, min(len(self._offsets) - 1, target_v))
        self._scroll_to_virtual_index(target_v, animate=animate, duration=duration)

    def _nearest_virtual_index_to_anchor(self, anchor_x: float) -> int:
        if not self._offsets:
            return 0
        pos = bisect_left(self._offsets, anchor_x)
        candidates = (max(0, pos - 1), min(len(self._offsets) - 1, pos))
        best_idx = candidates[0]
        best_dist = float('inf')
        for i in candidates:
            item_anchor = self._offsets[i] + (
                self._widths[i] / 2.0 if self.snap_to == 'center' else 0.0
            )
            dist = abs(item_anchor - anchor_x)
            if dist < best_dist:
                best_dist = dist
                best_idx = i
        return best_idx

    def _handle_scroll_release(self, velocity_x: float):
        if self.snap_to == 'none' or not self._offsets:
            return

        total_w = self._container.width
        scrollable = max(0.0, total_w - self._scroll.width)
        if scrollable <= 0:
            return

        view_left = self._scroll.scroll_x * scrollable
        anchor_x = (
            view_left + self._scroll.width / 2.0
            if self.snap_to == 'center'
            else view_left + float(self.padding_left)
        )

        if self.paging_mode:
            best_idx = self._nearest_virtual_index_to_anchor(anchor_x)
            fling_threshold = dp(300)
            cur = self._virtual_index
            if velocity_x < -fling_threshold and best_idx <= cur:
                best_idx = min(len(self._offsets) - 1, cur + 1)
            elif velocity_x > fling_threshold and best_idx >= cur:
                best_idx = max(0, cur - 1)
            self._scroll_to_virtual_index(best_idx, animate=True, duration=0.25)
            return

        fling_threshold = dp(220)
        if abs(velocity_x) > fling_threshold:
            projected_anchor = anchor_x - velocity_x * 0.38
            best_idx = self._nearest_virtual_index_to_anchor(projected_anchor)
            cur = self._virtual_index
            if velocity_x < 0 and best_idx <= cur:
                best_idx = min(len(self._offsets) - 1, cur + 1)
            elif velocity_x > 0 and best_idx >= cur:
                best_idx = max(0, cur - 1)

            steps = abs(best_idx - self._virtual_index)
            duration = min(0.65, max(0.28, 0.22 + steps * 0.045))
            self._scroll_to_virtual_index(best_idx, animate=True, duration=duration)
        else:
            best_idx = self._nearest_virtual_index_to_anchor(anchor_x)
            self._scroll_to_virtual_index(best_idx, animate=True, duration=0.25)

    # ------------------------------------------------------------------ #
    #  Virtualization & Pool
    # ------------------------------------------------------------------ #

    def _schedule_layout(self, *a):
        if not self._layout_scheduled:
            self._layout_scheduled = True
            Clock.schedule_once(self._do_scheduled_layout, 0)

    def _do_scheduled_layout(self, dt):
        self._layout_scheduled = False
        self._layout_visible()

    def _visible_range(self) -> tuple[int, int]:
        count = len(self._widths)
        if count == 0 or self._scroll.width <= 0:
            return (0, -1)

        scrollable = max(0.0, self._container.width - self._scroll.width)
        left_x = self._scroll.scroll_x * scrollable
        right_x = left_x + self._scroll.width

        vis_left = max(0.0, left_x - float(self.overscan))
        vis_right = right_x + float(self.overscan)

        idx = bisect_right(self._offsets, vis_left)
        first = max(0, idx - 1)
        if first < count - 1 and (self._offsets[first] + self._widths[first]) <= vis_left:
            first += 1

        last = min(count - 1, bisect_left(self._offsets, vis_right))
        return (first, last)

    def _layout_visible(self):
        rc = self._real_count()
        if self.adapter is None or rc <= 0:
            return
        if self._scroll.width <= 0 or self._scroll.height <= 0:
            return

        first, last = self._visible_range()
        wanted = set(range(first, last + 1)) if last >= first else set()

        for v_idx in list(self._active.keys()):
            if v_idx not in wanted:
                self._recycle_index(v_idx)

        if last < first:
            return

        pad_y = float(self.padding_y)
        card_h = max(0.0, self._scroll.height - pad_y * 2)

        for v_idx in range(first, last + 1):
            if v_idx not in self._active:
                real_idx = v_idx % rc
                item = self.adapter.items[real_idx]
                vtype = self.adapter.get_view_type(real_idx, item)
                view = self._acquire_view(vtype)
                view.size_hint = (None, None)
                self.adapter.bind_view(view, real_idx, item)
                self._active[v_idx] = (vtype, view)
                self._container.add_widget(view)

            _, view = self._active[v_idx]
            view.width = self._widths[v_idx]
            view.height = card_h
            view.x = self._offsets[v_idx]
            view.y = pad_y

    def _acquire_view(self, vtype: str) -> Widget:
        pool = self._pools.get(vtype)
        if pool:
            return pool.pop()
        return self.adapter.create_view(vtype)

    def _recycle_index(self, v_idx: int):
        entry = self._active.pop(v_idx, None)
        if entry is None:
            return
        vtype, view = entry
        if self.adapter is not None:
            self.adapter.unbind_view(view)
        self._container.remove_widget(view)
        self._pools.setdefault(vtype, []).append(view)

    def _on_window_touch(self, window, touch):
        if getattr(touch, 'is_mouse_scrolling', False):
            return False
        if self.get_root_window() is None or self.disabled or self.opacity <= 0.01:
            return False
        if self.collide_point(*touch.pos):
            self.focus = True
        return False


Factory.register('StyledHorizontalRecycleView', cls=StyledHorizontalRecycleView)

