from __future__ import annotations
from bisect import bisect_left, bisect_right
from typing import Any
from kivy.core.window import Window
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import NumericProperty, ObjectProperty,ListProperty, BooleanProperty, AliasProperty
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from ui_kit import *
from kivy.uix.boxlayout import BoxLayout
from ui_kit.widgets import StyledWidgetMixin
import weakref
from .styled_recycle_adapter import StyledRecycleAdapter
from .no_key_scroll import _NoKeyScrollView

class StyledRecycleView(StyledWidgetMixin, BoxLayout):
    """Virtualized list: outer Styled panel + inner ScrollView.

    The view itself knows nothing about items — it only asks the adapter
    for count, view type, estimated height, and delegates rendering
    (create_view / bind_view / unbind_view) to it.

    Item-level events (clicks, selection, item changes) are handled by
    the ADAPTER, not by this view. Configure callbacks on the adapter:

        adapter.on_click_item(view)                    # click on any item
        adapter.on_click_index(index, data, view)      # click + position
        adapter.on_section_click(section)              # click on a section
        adapter.on_select_state_changed(view, bool)    # item.selected changed
        adapter.on_change_selection(selection: list)   # effective selection changed

    For the events to fire, the item view must implement `on_release`
    (i.e. inherit `ButtonBehavior`). For selection to work, the view must
    expose `value`, `selected`, `selectable`, `auto_select_on_click`.

    The view only exposes a handful of "global" controls:
        adapter             — set to provide data (see StyledRecycleAdapter)
        scroll_y            — alias for the internal ScrollView position
        scroll_to_index()   — programmatic scroll to a row
        focus               — whether the list is focused (for styling)

    Data is provided via `adapter.items` — a list of dicts; each dict is
    one row (see `StyledRecycleListAdapter` docstring for the format).
    To rebuild after mutating `adapter.items`, call
    `adapter.notify_data_changed()`.
    """

    ui_items = ListProperty([])
    need_update = BooleanProperty(False, force_dispatch=True)
    adapter = ObjectProperty(None, allownone=True)
    spacing = NumericProperty(dp(8))
    padding_top = NumericProperty(0)
    padding_bottom = NumericProperty(0)
    padding_x = NumericProperty(0)
    overscan = NumericProperty(0)
    focus = BooleanProperty(False)
    

    # ---- публичный алиас для scroll_y (без bind=['_scroll.scroll_y']) ----
    def _get_scroll_y(self):
        return self._scroll.scroll_y if getattr(self, '_scroll', None) else 1.0

    def _set_scroll_y(self, value):
        if getattr(self, '_scroll', None):
            self._scroll.scroll_y = value

    scroll_y = AliasProperty(_get_scroll_y, _set_scroll_y)

    def __init__(self, adapter: 'StyledRecycleAdapter | None' = None,
                 theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('spacing', dp(8))
        # kwargs.setdefault('padding_top', dp(8))
        # kwargs.setdefault('padding_bottom', dp(8))
        # kwargs.setdefault('padding_x', dp(12))
        kwargs.setdefault('overscan', dp(300))
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._scroll = None

        super().__init__(**kwargs)
        
        # Внутренний чистый ScrollView (родной StencilView обрезает карточки)
        self._scroll = _NoKeyScrollView(
            do_scroll_x=False,
            do_scroll_y=True,
            size_hint=(1, 1),
        )
        self.add_widget(self._scroll)

        # Контейнер виртуальной высоты внутри ScrollView
        self._container = Widget(size_hint=(1, None), height=0)
        self._scroll.add_widget(self._container)

        self._heights: list[float] = []
        self._offsets: list[float] = []
        self._measured: list[bool] = []

        self._active: dict[int, tuple[str, Widget, Any]] = {}
        self._pools: dict[str, list[Widget]] = {}

        self._layout_scheduled = False
        self._last_width: float = -1.0

        def _on_inner_scroll_y(inst, val):
            self._schedule_layout()
            self.property('scroll_y').dispatch(self)

        # Внешний BoxLayout отвечает за перерисовку фона и рамки
        self.bind(
            adapter=self._on_adapter_changed,
            pos=self._redraw,
            size=self._redraw,
        )

        # Внутренний ScrollView отвечает за размеры и позицию прокрутки
        self._scroll.bind(
            size=self._on_container_resized,
            scroll_y=_on_inner_scroll_y,
        )

        Window.bind(on_touch_down=self._on_window_touch)
        self.bind(focus=lambda *a: self._redraw())   # перерисовать рамку

        self._init_style(theme, explicit)
        self._sync_border_padding()
        Clock.schedule_once(self._redraw, 0)

        if adapter is not None:
            self.adapter = adapter

    # ------------------------------------------------------------------ #
    #  Публичный API (внутренние методы используют self._scroll.*)
    # ------------------------------------------------------------------ #

    def _on_adapter_changed(self, instance, adapter):
        if adapter is not None:
            adapter._rv_ref = weakref.ref(self)
        self.notify_data_changed()

    def notify_data_changed(self):
        for idx in list(self._active.keys()):
            self._recycle_index(idx)

        if self.adapter is None:
            self._heights.clear()
            self._offsets.clear()
            self._measured.clear()
            self._container.height = 0
            return

        count = self.adapter.get_count()
        self._heights = [
            float(self.adapter.estimate_height(
                i, self.adapter.items[i],
                self.adapter.get_view_type(i, self.adapter.items[i])
            ))
            for i in range(count)
        ]
        self._measured = [False] * count
        self._rebuild_offsets()
        if self._scroll is not None:
            self._scroll.scroll_y = 1.0
        self._layout_visible()

    def notify_item_changed(self, index: int):
        if self.adapter is None or not (0 <= index < self.adapter.get_count()):
            return

        item = self.adapter.items[index]
        new_type = self.adapter.get_view_type(index, item)
        self._measured[index] = False

        if index in self._active:
            old_type, view, _ = self._active[index]
            if old_type == new_type:
                self.adapter.bind_view(view, index, item)
                return
            self._recycle_index(index)

        self._heights[index] = float(
            self.adapter.estimate_height(index, item, new_type)
        )
        self._rebuild_offsets()
        self._schedule_layout()

    def notify_item_inserted(self, index: int):
        if self.adapter is None:
            return
        count = self.adapter.get_count()
        if not (0 <= index <= count - 1):
            self.notify_data_changed()
            return

        for idx in sorted(list(self._active.keys()), reverse=True):
            if idx >= index:
                vtype, view, old_cb = self._active.pop(idx)
                view.unbind(height=old_cb)
                new_cb = self._make_height_listener(idx + 1)
                view.bind(height=new_cb)
                self._active[idx + 1] = (vtype, view, new_cb)

        item = self.adapter.items[index]
        vtype = self.adapter.get_view_type(index, item)
        est_h = float(self.adapter.estimate_height(index, item, vtype))

        self._heights.insert(index, est_h)
        self._measured.insert(index, False)
        self._rebuild_offsets()
        self._schedule_layout()

    def notify_item_removed(self, index: int):
        if self.adapter is None or not (0 <= index < len(self._heights)):
            return

        if index in self._active:
            self._recycle_index(index)

        for idx in sorted(list(self._active.keys())):
            if idx > index:
                vtype, view, old_cb = self._active.pop(idx)
                view.unbind(height=old_cb)
                new_cb = self._make_height_listener(idx - 1)
                view.bind(height=new_cb)
                self._active[idx - 1] = (vtype, view, new_cb)

        self._heights.pop(index)
        self._measured.pop(index)
        self._rebuild_offsets()
        self._schedule_layout()

    def scroll_to_index(self, index: int, animate: bool = True,
                        duration: float = 0.25):
        if not self._offsets or not (0 <= index < len(self._offsets)):
            return

        total_h = self._container.height
        scrollable = max(0.0, total_h - self._scroll.height)
        if scrollable <= 0:
            return

        target_top = max(0.0, self._offsets[index] - self.padding_top)
        target_top = min(scrollable, target_top)
        target_scroll_y = 1.0 - (target_top / scrollable)

        Animation.cancel_all(self._scroll, 'scroll_y')
        if animate:
            Animation(
                scroll_y=target_scroll_y, duration=duration, t='out_cubic',
            ).start(self._scroll)
        else:
            self._scroll.scroll_y = target_scroll_y

    def scroll_to_index_if_needed(self, index: int, animate: bool = True,
                              duration: float = 0.25):
        """Скроллит только если элемент НЕ полностью виден.
        
        Если элемент выше — скроллит к верху.
        Если ниже — скроллит к низу.
        Если уже виден — не трогает scroll_y.
        """
        if not self._offsets or not (0 <= index < len(self._offsets)):
            return

        total_h = self._container.height
        scrollable = max(0.0, total_h - self._scroll.height)
        if scrollable <= 0:
            return

        item_top = self._offsets[index]
        item_bottom = item_top + self._heights[index]

        top_y = (1.0 - self._scroll.scroll_y) * scrollable
        bottom_y = top_y + self._scroll.height

        # Уже виден — не скроллим
        if item_top >= top_y and item_bottom <= bottom_y:
            return

        if item_top < top_y:
            # Выше видимой области → к верху элемента
            target_top = max(0.0, item_top - self.padding_top)
        else:
            # Ниже видимой области → к низу элемента
            target_top = min(scrollable,
                            item_bottom - self._scroll.height + self.padding_bottom)

        target_scroll_y = 1.0 - (target_top / scrollable)

        Animation.cancel_all(self._scroll, 'scroll_y')
        if animate:
            Animation(
                scroll_y=target_scroll_y, duration=duration, t='out_cubic',
            ).start(self._scroll)
        else:
            self._scroll.scroll_y = target_scroll_y


    

    def notify_item_range_inserted(self, start_index: int, count: int):
        """Пакетная вставка `count` элементов начиная с `start_index` за один пересчёт."""
        if self.adapter is None or count <= 0:
            return

        total_items = self.adapter.get_count()
        if not (0 <= start_index <= total_items - count):
            self.notify_data_changed()
            return

        # 1. Если вставка не в самый конец — сдвигаем индексы активных карточек ниже вставки
        if start_index < len(self._heights):
            for idx in sorted(list(self._active.keys()), reverse=True):
                if idx >= start_index:
                    vtype, view, old_cb = self._active.pop(idx)
                    view.unbind(height=old_cb)
                    new_cb = self._make_height_listener(idx + count)
                    view.bind(height=new_cb)
                    self._active[idx + count] = (vtype, view, new_cb)

        # 2. Генерируем примерные высоты только для новых элементов
        new_heights = [
            float(self.adapter.estimate_height(
                i, self.adapter.items[i],
                self.adapter.get_view_type(i, self.adapter.items[i])
            ))
            for i in range(start_index, start_index + count)
        ]

        # 3. Вставляем в массивы срезом за один раз и пересчитываем смещения
        self._heights[start_index:start_index] = new_heights
        self._measured[start_index:start_index] = [False] * count
        self._rebuild_offsets()
        self._schedule_layout()


    def notify_item_range_removed(self, start_index: int, count: int):
        """Пакетное удаление `count` элементов начиная с `start_index` за один пересчёт."""
        if self.adapter is None or count <= 0:
            return

        old_len = len(self._heights)
        if not (0 <= start_index < old_len):
            return

        actual_count = min(count, old_len - start_index)
        end_index = start_index + actual_count

        # 1. Возвращаем в пул активные карточки, попавшие в удаляемый диапазон
        for idx in range(start_index, end_index):
            if idx in self._active:
                self._recycle_index(idx)

        # 2. Сдвигаем индексы активных карточек ниже удалённого блока на -actual_count
        for idx in sorted(list(self._active.keys())):
            if idx >= end_index:
                vtype, view, old_cb = self._active.pop(idx)
                view.unbind(height=old_cb)
                new_cb = self._make_height_listener(idx - actual_count)
                view.bind(height=new_cb)
                self._active[idx - actual_count] = (vtype, view, new_cb)

        # 3. Удаляем срез из массивов высот и пересчитываем смещения
        del self._heights[start_index:end_index]
        del self._measured[start_index:end_index]
        self._rebuild_offsets()
        self._schedule_layout()


    # ------------------------------------------------------------------ #
    #  Внутренняя геометрия
    # ------------------------------------------------------------------ #

    def _rebuild_offsets(self):
        count = len(self._heights)
        self._offsets = [0.0] * count
        y = float(self.padding_top)
        sp = float(self.spacing)
        for i in range(count):
            self._offsets[i] = y
            y += self._heights[i] + (sp if i < count - 1 else 0.0)
        total_h = (y + float(self.padding_bottom)) if count > 0 else 0.0
        self._container.height = max(total_h, self._scroll.height)

    def _on_container_resized(self, *a):
        # Ширина карточек зависит от ширины ScrollView.
        if abs(self._scroll.width - self._last_width) > 0.5:
            self._last_width = self._scroll.width
            if self._measured:
                self._measured = [False] * len(self._measured)
            card_w = max(0.0, self._scroll.width - self.padding_x * 2)
            for idx, (_, view, _) in self._active.items():
                view.width = card_w
        else:
            self._rebuild_offsets()

        self._schedule_layout()

    def _schedule_layout(self, *a):
        if not self._layout_scheduled:
            self._layout_scheduled = True
            Clock.schedule_once(self._do_scheduled_layout, 0)

    def _do_scheduled_layout(self, dt):
        self._layout_scheduled = False
        self._layout_visible()

    def _visible_range(self) -> tuple[int, int]:
        count = len(self._heights)
        if count == 0 or self._scroll.height <= 0:
            return (0, -1)

        total_h = self._container.height
        scrollable = max(0.0, total_h - self._scroll.height)
        top_y = (1.0 - self._scroll.scroll_y) * scrollable
        bottom_y = top_y + self._scroll.height

        vis_top = max(0.0, top_y - self.overscan)
        vis_bottom = bottom_y + self.overscan

        idx = bisect_right(self._offsets, vis_top)
        first = max(0, idx - 1)
        if first < count - 1 and \
                (self._offsets[first] + self._heights[first]) <= vis_top:
            first += 1

        last = bisect_left(self._offsets, vis_bottom)
        last = min(count - 1, last)

        return (first, last)

    def get_fully_visible_range(self) -> tuple[int, int]:
        """Возвращает (first, last) индексов, которые ПОЛНОСТЬЮ видны на экране.

        Без overscan. С допуском eps на субпиксельные погрешности.
        Если ни один элемент не влезает целиком — возвращает (first, first).
        """
        count = min(len(self._heights), len(self._offsets))
        if count == 0 or self._scroll.height <= 0:
            return (0, -1)

        total_h = self._container.height
        scrollable = max(0.0, total_h - self._scroll.height)
        if scrollable <= 0:
            # Весь список помещается на экран целиком
            return (0, count - 1)

        cur_scroll_y = max(0.0, min(1.0, float(self._scroll.scroll_y)))
        view_top = (1.0 - cur_scroll_y) * scrollable
        view_bottom = view_top + self._scroll.height

        eps = dp(2)

        # Первый элемент, чей верх >= view_top - eps
        first = bisect_left(self._offsets, view_top - eps)
        if first >= count:
            return (0, -1)

        # Последний элемент, чей низ <= view_bottom + eps
        last = bisect_right(self._offsets, view_bottom) - 1
        while last >= first and (self._offsets[last] + self._heights[last]) > (view_bottom + eps):
            last -= 1

        if last < first:
            return (first, first)

        return (first, last)

    def _layout_visible(self):
        if self.adapter is None:
            return

        first, last = self._visible_range()
        wanted = set(range(first, last + 1)) if last >= first else set()

        for idx in list(self._active.keys()):
            if idx not in wanted:
                self._recycle_index(idx)

        if last < first:
            return

        card_w = max(0.0, self._scroll.width - self.padding_x * 2)
        heights_changed = False

        # --- Проход 1: создать / bind и собрать реальные высоты ---
        for idx in range(first, last + 1):
            if idx not in self._active:
                item = self.adapter.items[idx]
                vtype = self.adapter.get_view_type(idx, item)
                view = self._acquire_view(vtype)

                view.size_hint = (None, None)
                view.width = card_w
                view.height = self._heights[idx]

                self.adapter.bind_view(view, idx, item)

                if abs(view.height - self._heights[idx]) > 0.5:
                    self._heights[idx] = float(view.height)
                    heights_changed = True

                cb = self._make_height_listener(idx)
                view.bind(height=cb)

                self._active[idx] = (vtype, view, cb)
                self._container.add_widget(view)

        # --- Пересчёт offsets один раз после всех bind_view ---
        if heights_changed:
            self._rebuild_offsets()

        # --- Проход 2: расставить актуальные координаты y для всех активных ---
        total_h = self._container.height
        for idx, (_, view, _) in self._active.items():
            view.width = card_w
            view.x = self.padding_x
            view.y = total_h - self._offsets[idx] - self._heights[idx]


    # ------------------------------------------------------------------ #
    #  Пул и высота
    # ------------------------------------------------------------------ #

    def _acquire_view(self, vtype: str) -> Widget:
        pool = self._pools.get(vtype)
        if pool:
            return pool.pop()
        return self.adapter.create_view(vtype)

    def _recycle_index(self, idx: int):
        entry = self._active.pop(idx, None)
        if entry is None:
            return
        vtype, view, cb = entry
        view.unbind(height=cb)
        if self.adapter is not None:
            self.adapter.unbind_view(view)
        self._container.remove_widget(view)
        self._pools.setdefault(vtype, []).append(view)

    def _make_height_listener(self, index: int):
        def _on_height(view, new_height):
            if index >= len(self._heights):
                return

            old_height = self._heights[index]
            if abs(new_height - old_height) < 0.5:
                self._measured[index] = True
                return

            old_total = self._container.height
            old_scrollable = max(0.0, old_total - self._scroll.height)
            old_top_y = (1.0 - self._scroll.scroll_y) * old_scrollable

            self._heights[index] = float(new_height)
            self._measured[index] = True
            self._rebuild_offsets()

            new_total = self._container.height
            new_scrollable = max(0.0, new_total - self._scroll.height)
            if new_scrollable > 0 and self._offsets[index] < old_top_y:
                delta = new_height - old_height
                new_top_y = max(0.0, min(new_scrollable, old_top_y + delta))
                self._scroll.scroll_y = 1.0 - (new_top_y / new_scrollable)

            # Мгновенно сдвигаем активные карточки под новые offsets
            card_w = max(0.0, self._scroll.width - self.padding_x * 2)
            for act_idx, (_, act_view, _) in self._active.items():
                if act_idx < len(self._offsets):
                    act_view.width = card_w
                    act_view.x = self.padding_x
                    act_view.y = (
                        new_total - self._offsets[act_idx] - self._heights[act_idx]
                    )

            self._schedule_layout()

        return _on_height

    #----------------------------------------------------------
    def _on_window_touch(self, window, touch):
        if getattr(touch, 'is_mouse_scrolling', False):
            return False
        if self.get_root_window() is None or self.disabled or self.opacity <= 0.01:
            return False
        if self.collide_point(*touch.pos):
            self.focus = True
        return False


from kivy.factory import Factory
Factory.register('StyledRecycleView', cls=StyledRecycleView)