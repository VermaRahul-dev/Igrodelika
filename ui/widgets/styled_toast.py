"""
StyledToast — non-blocking Material 3 snackbar/toast notification overlay.

Usage:
    StyledToast.show('common.saved')
    StyledToast.show('file_dialog.msg.deleted', tr_args={'count': 3}, action_text='common.undo', on_action=undo_fn)
"""
from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from .styled_button import StyledButton
from .styled_icon import StyledIcon
from .styled_label import StyledLabel


class StyledToast(StyledWidgetMixin, BoxLayout):
    """Floating bottom notification banner with auto-dismiss and optional action button."""

    _active_toast: StyledToast | None = None

    text = StringProperty('')
    icon = StringProperty('')
    action_text = StringProperty('')
    duration = NumericProperty(3.0)
    on_action = ObjectProperty(None, allownone=True)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        tr_args = dict(kwargs.pop('tr_args', {}) or {})
        tr_count = kwargs.pop('tr_count', None)
        auto_tr = kwargs.pop('auto_translate', True)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', 'snackbar')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('padding', [dp(16), dp(10), dp(12), dp(10)])
        kwargs.setdefault('spacing', dp(12))

        super().__init__(**kwargs)

        self._icon_widget = StyledIcon(
            asset=self.icon,
            icon_size=dp(20),
            size_hint=(None, None),
            size=(dp(20), dp(20)) if self.icon else (0, 0),
            opacity=1.0 if self.icon else 0.0,
            pos_hint={'center_y': 0.5},
        )
        self.add_widget(self._icon_widget)

        self._label = StyledLabel(
            text=self.text,
            style='body-medium',
            auto_translate=auto_tr,
            tr_args=tr_args,
            tr_count=tr_count,
            size_hint=(None, None),
            auto_size=True,
            halign='left',
            valign='middle',
            pos_hint={'center_y': 0.5},
        )
        self.add_widget(self._label)

        self._action_btn = StyledButton(
            text=self.action_text,
            style='text-button',
            auto_translate=auto_tr,
            size_hint=(None, None),
            auto_size=True,
            pos_hint={'center_y': 0.5},
            opacity=1.0 if self.action_text else 0.0,
            disabled=not bool(self.action_text),
        )
        if not self.action_text:
            self._action_btn.width = 0
        self._action_btn.bind(on_release=self._handle_action)
        self.add_widget(self._action_btn)

        self._init_style(theme, explicit)
        self.bind(pos=self._redraw, size=self._redraw)
        Window.bind(size=self._reposition)

        self._dismiss_ev = None
        Clock.schedule_once(self._fit_and_position, 0)

    def _apply_content_color(self):
        palette = self._palette() or {}
        fg = tuple(palette.get('inverse_on_surface', (0.96, 0.96, 0.98, 1.0)))
        accent = tuple(palette.get('inverse_primary', (0.82, 0.74, 1.0, 1.0)))
        self._label.color = fg
        self._icon_widget.icon_color = fg
        self._action_btn.color = accent

    def _fit_and_position(self, *args):
        max_w = min(dp(560), Window.width - dp(32))
        btn_w = (self._action_btn.width + self.spacing) if self.action_text else 0
        icon_w = (dp(20) + self.spacing) if self.icon else 0
        l, t, r, b = self.padding

        avail_text_w = max(dp(120), max_w - l - r - icon_w - btn_w)
        self._label.text_size = (None, None)
        self._label.texture_update()
        if self._label.texture_size[0] > avail_text_w:
            self._label.text_size = (avail_text_w, None)
            self._label.texture_update()

        tw, th = self._label.texture_size
        self._label.size = (tw, max(dp(24), th))

        total_w = min(max_w, l + r + icon_w + tw + btn_w)
        total_h = max(dp(48), t + b + max(dp(24), th))
        self.size = (total_w, total_h)
        self._reposition()
        self._redraw()

    def _reposition(self, *args):
        self.x = (Window.width - self.width) / 2.0
        self.y = dp(24)

    def _handle_action(self, *args):
        if callable(self.on_action):
            self.on_action()
        self.dismiss()

    def open(self) -> StyledToast:
        if StyledToast._active_toast is not None and StyledToast._active_toast is not self:
            StyledToast._active_toast.dismiss(immediate=True)
        StyledToast._active_toast = self

        self.opacity = 0.0
        if self.parent is None:
            Window.add_widget(self)
        self._fit_and_position()

        Animation.cancel_all(self, 'opacity')
        Animation(opacity=1.0, duration=0.16, t='out_cubic').start(self)

        if self._dismiss_ev is not None:
            self._dismiss_ev.cancel()
        if self.duration > 0:
            self._dismiss_ev = Clock.schedule_once(lambda dt: self.dismiss(), float(self.duration))
        return self

    def dismiss(self, immediate: bool = False) -> None:
        if self._dismiss_ev is not None:
            self._dismiss_ev.cancel()
            self._dismiss_ev = None
        Window.unbind(size=self._reposition)
        if StyledToast._active_toast is self:
            StyledToast._active_toast = None

        def _remove(*_a):
            if self.parent is not None:
                Window.remove_widget(self)

        Animation.cancel_all(self, 'opacity')
        if immediate or self.parent is None:
            _remove()
        else:
            anim = Animation(opacity=0.0, duration=0.14, t='in_cubic')
            anim.bind(on_complete=_remove)
            anim.start(self)

    @classmethod
    def show(
        cls,
        text: str,
        *,
        icon: str = '',
        action_text: str = '',
        on_action=None,
        duration: float = 3.0,
        auto_translate: bool = True,
        tr_args: dict | None = None,
        tr_count: int | float | None = None,
        theme=None,
    ) -> StyledToast:
        toast = cls(
            theme=theme,
            text=text,
            icon=icon,
            action_text=action_text,
            on_action=on_action,
            duration=duration,
            auto_translate=auto_translate,
            tr_args=tr_args or {},
            tr_count=tr_count,
        )
        return toast.open()


Factory.register('StyledToast', cls=StyledToast)
