"""
StyledTooltip — Material 3 hover tooltip for desktop/mouse interfaces.

Usage:
    StyledTooltip.attach(save_btn, 'menu.save')
    StyledTooltip.attach(info_btn, 'tooltip.items_count', tr_count=5)
    StyledTooltip.attach(path_lbl, '/home/user/project', auto_translate=False)
"""
from __future__ import annotations

import weakref

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from .styled_label import StyledLabel


class StyledTooltip(StyledWidgetMixin, BoxLayout):
    """Floating Material tooltip shown on mouse hover after a short delay."""

    _active_tooltip: StyledTooltip | None = None
    _attachments: weakref.WeakKeyDictionary[Widget, _TooltipController] = weakref.WeakKeyDictionary()

    text = StringProperty('')
    max_width = NumericProperty(dp(280))

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        tr_args = dict(kwargs.pop('tr_args', {}) or {})
        tr_count = kwargs.pop('tr_count', None)
        auto_tr = kwargs.pop('auto_translate', True)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', 'tooltip')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('padding', [dp(10), dp(6), dp(10), dp(6)])

        super().__init__(**kwargs)

        self._label = StyledLabel(
            text=self.text,
            style='body-small',
            auto_translate=auto_tr,
            tr_args=tr_args,
            tr_count=tr_count,
            size_hint=(None, None),
            auto_size=True,
            halign='left',
            valign='middle',
        )
        self.add_widget(self._label)

        self._init_style(theme, explicit)
        self.bind(pos=self._redraw, size=self._redraw)

    def _apply_content_color(self):
        palette = self._palette() or {}
        fg = tuple(palette.get('inverse_on_surface', (0.96, 0.96, 0.98, 1.0)))
        self._label.color = fg

    def _fit_and_position(self, target: Widget, offset_y: float = dp(6)) -> None:
        l, t, r, b = self.padding
        avail_w = max(dp(80), min(float(self.max_width), Window.width - dp(16)) - l - r)

        self._label.text_size = (None, None)
        self._label.texture_update()
        if self._label.texture_size[0] > avail_w:
            self._label.text_size = (avail_w, None)
            self._label.texture_update()

        tw, th = self._label.texture_size
        self._label.size = (tw, th)
        self.size = (tw + l + r, th + t + b)

        tx, ty = target.to_window(target.x, target.y)
        tw_box, th_box = target.width, target.height

        # Центрируем по горизонтали относительно виджета и зажимаем в пределах окна
        x = tx + (tw_box - self.width) / 2.0
        x = max(dp(8), min(Window.width - self.width - dp(8), x))

        # По умолчанию показываем снизу от виджета; если места мало — сверху
        y = ty - self.height - offset_y
        if y < dp(8):
            y = ty + th_box + offset_y
        y = max(dp(8), min(Window.height - self.height - dp(8), y))

        self.pos = (x, y)
        self._redraw()

    def show_for(self, target: Widget) -> None:
        if target.get_root_window() is None or getattr(target, 'opacity', 1.0) <= 0.01:
            return

        if StyledTooltip._active_tooltip is not None and StyledTooltip._active_tooltip is not self:
            StyledTooltip._active_tooltip.hide(immediate=True)
        StyledTooltip._active_tooltip = self

        self.opacity = 0.0
        if self.parent is None:
            Window.add_widget(self)
        self._fit_and_position(target)

        Animation.cancel_all(self, 'opacity')
        Animation(opacity=1.0, duration=0.12, t='out_cubic').start(self)

    def hide(self, immediate: bool = False) -> None:
        if StyledTooltip._active_tooltip is self:
            StyledTooltip._active_tooltip = None

        def _remove(*_a):
            if self.parent is not None:
                Window.remove_widget(self)

        Animation.cancel_all(self, 'opacity')
        if immediate or self.parent is None:
            _remove()
        else:
            anim = Animation(opacity=0.0, duration=0.09, t='in_cubic')
            anim.bind(on_complete=_remove)
            anim.start(self)

    @classmethod
    def attach(
        cls,
        widget: Widget,
        text: str,
        *,
        delay: float = 0.45,
        auto_translate: bool = True,
        tr_args: dict | None = None,
        tr_count: int | float | None = None,
        theme=None,
    ) -> _TooltipController:
        """Attach a hover tooltip to `widget`. Replaces previous tooltip if already attached."""
        old = cls._attachments.get(widget)
        if old is not None:
            old.detach()

        ctrl = _TooltipController(
            widget=widget,
            text=text,
            delay=delay,
            auto_translate=auto_translate,
            tr_args=tr_args or {},
            tr_count=tr_count,
            theme=theme,
        )
        cls._attachments[widget] = ctrl
        return ctrl

    @classmethod
    def detach(cls, widget: Widget) -> None:
        ctrl = cls._attachments.pop(widget, None)
        if ctrl is not None:
            ctrl.detach()


class _TooltipController:
    """Manages hover timers and window mouse events for a single target widget."""

    def __init__(
        self,
        *,
        widget: Widget,
        text: str,
        delay: float,
        auto_translate: bool,
        tr_args: dict,
        tr_count: int | float | None,
        theme=None,
    ):
        self._target_ref = weakref.ref(widget)
        self.text = text
        self.delay = float(delay)
        self.auto_translate = auto_translate
        self.tr_args = dict(tr_args)
        self.tr_count = tr_count
        self.theme = theme

        self._hovered = False
        self._timer_ev = None
        self._tooltip: StyledTooltip | None = None

        Window.bind(mouse_pos=self._on_mouse_pos, on_touch_down=self._on_touch_down)
        widget.bind(parent=self._on_target_parent)

    def _is_clipped_by_scroll(self, target: Widget, win_pos: tuple[float, float]) -> bool:
        mx, my = win_pos
        node = getattr(target, 'parent', None)
        while node is not None and node is not Window:
            if hasattr(node, 'do_scroll_x') or hasattr(node, 'do_scroll_y'):
                px, py = node.to_window(node.x, node.y)
                if not (px <= mx <= px + node.width and py <= my <= py + node.height):
                    return True
            parent = getattr(node, 'parent', None)
            if parent is node:
                break
            node = parent
        return False

    def _on_mouse_pos(self, _window, pos) -> None:
        target = self._target_ref()
        if target is None:
            self.detach()
            return

        if target.get_root_window() is None or getattr(target, 'opacity', 1.0) <= 0.01:
            if self._hovered:
                self._leave()
            return

        local_pos = target.to_widget(*pos)
        inside = target.collide_point(*local_pos) and not self._is_clipped_by_scroll(target, pos)

        if inside and not self._hovered:
            self._hovered = True
            self._cancel_timer()
            self._timer_ev = Clock.schedule_once(self._fire_show, self.delay)
        elif not inside and self._hovered:
            self._leave()

    def _on_touch_down(self, _window, _touch) -> bool:
        if self._hovered or self._tooltip is not None:
            self._leave()
        return False

    def _on_target_parent(self, _instance, parent) -> None:
        if parent is None:
            self._leave()

    def _fire_show(self, _dt) -> None:
        self._timer_ev = None
        target = self._target_ref()
        if target is None or not self._hovered or not self.text:
            return

        if self._tooltip is None:
            self._tooltip = StyledTooltip(
                theme=self.theme,
                text=self.text,
                auto_translate=self.auto_translate,
                tr_args=self.tr_args,
                tr_count=self.tr_count,
            )
        else:
            self._tooltip.tr_args = dict(self.tr_args)
            self._tooltip.tr_count = self.tr_count
            self._tooltip.auto_translate = self.auto_translate
            self._tooltip.text = self.text

        self._tooltip.show_for(target)

    def _cancel_timer(self) -> None:
        if self._timer_ev is not None:
            self._timer_ev.cancel()
            self._timer_ev = None

    def _leave(self) -> None:
        self._hovered = False
        self._cancel_timer()
        if self._tooltip is not None:
            self._tooltip.hide()

    def detach(self) -> None:
        self._leave()
        Window.unbind(mouse_pos=self._on_mouse_pos, on_touch_down=self._on_touch_down)
        target = self._target_ref()
        if target is not None:
            try:
                target.unbind(parent=self._on_target_parent)
            except Exception:
                pass


Factory.register('StyledTooltip', cls=StyledTooltip)
