from __future__ import annotations

import math

from kivy.factory import Factory
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty
from kivy.uix.textinput import TextInput

from ..mixins.canvas_draw_mixin import _expand_four
from ..mixins.styled_widget_mixin import StyledWidgetMixin

_FONT_REGULAR = 'Roboto'
_FONT_BOLD = 'Roboto-Bold'


class StyledTextInput(StyledWidgetMixin, TextInput):
    """TextInput integrated with StyledWidgetMixin and CanvasDrawMixin."""

    color = ColorProperty([0.1, 0.1, 0.12, 1.0])
    bold = BooleanProperty(False)
    line_color_normal = ColorProperty([0, 0, 0, 0])
    line_color_focus = ColorProperty([0, 0, 0, 0])

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'text-input')
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('background_normal', '')
        kwargs.setdefault('background_active', '')
        kwargs.setdefault('background_disabled_normal', '')

        super().__init__(**kwargs)
        # Ставим группу фона CanvasDrawMixin в САМЫЙ НИЗ canvas.before (индекс 0),
        # чтобы Kivy TextInput рисовал свои буквы и курсор ПОВЕРХ нашего фона!
        if self.canvas is not None and hasattr(self, '_draw_before_group'):
            if self._draw_before_group in self.canvas.before.children:
                self.canvas.before.remove(self._draw_before_group)
            self.canvas.before.insert(0, self._draw_before_group)

        self.bind(
            pos=self._mute_kivy_bg,
            size=self._mute_kivy_bg,
        )

        # Глушим встроенную заливку самого Kivy TextInput (из style.kv)
        self._mute_kivy_bg()

        self._init_style(theme, explicit)
        self._apply_content_color()

        if not self.multiline:
            self.bind(
                height=self._sync_singleline_padding,
                font_size=self._sync_singleline_padding,
                text=self._lock_singleline_scroll,
            )
            self._sync_singleline_padding()

        self._request_redraw()

    def _update_background(self, *largs):
        """Отключаем встроенную перерисовку фона Kivy TextInput."""
        self._mute_kivy_bg()

    def _mute_kivy_bg(self, * args):
        if self.canvas is None:
            return
        from kivy.graphics import BorderImage
        for instr in self.canvas.before.children:
            if instr is getattr(self, '_draw_before_group', None):
                continue
            if isinstance(instr, BorderImage):
                instr.size = (0, 0)
            elif isinstance(instr, Color):
                instr.rgba = (0, 0, 0, 0)
                break

    def _sync_border_padding(self, *a) -> None:
        """Отключаем перезапись padding от CanvasDrawMixin, чтобы не сбивать центрирование текста."""
        pass

    def _lock_singleline_scroll(self, *_args) -> None:
        if not self.multiline and self.scroll_y != 0:
            self.scroll_y = 0

    def _sync_singleline_padding(self, *_args) -> None:
        """Жёстко центрируем текст по вертикали с фиксированной высотой строки без прыжков."""
        if self.multiline or self.height <= 0:
            return
        raw_pad = list(self.padding) if self.padding is not None else [dp(12), dp(6), dp(12), dp(6)]
        pad_l = float(raw_pad[0]) if len(raw_pad) >= 1 else dp(12)
        pad_r = float(raw_pad[2]) if len(raw_pad) >= 3 else pad_l

        # Используем стабильную высоту строки (не зависящую от введённых глифов)
        fixed_line_h = max(float(self.line_height), float(self.font_size) * 1.2)
        v_pad = max(0.0, math.floor((self.height - fixed_line_h) / 2.0))
        new_pad = [pad_l, v_pad, pad_r, v_pad]
        if list(self.padding) != new_pad:
            self.padding = new_pad
        self.scroll_y = 0

    # ------------------------------------------------------------------ #
    #  Content colour per state
    # ------------------------------------------------------------------ #

    def _apply_content_color(self):
        c = self._state_content_color()
        if not c or len(c) < 4 or c[3] <= 0:
            c = (
                tuple(self.color)
                if (self.color and len(self.color) >= 4 and self.color[3] > 0)
                else (0.1, 0.1, 0.12, 1.0)
            )
        self.foreground_color = c
        self.cursor_color = c

        base = self._base_content_color or self.color
        if base and len(base) >= 3:
            self.disabled_foreground_color = (base[0], base[1], base[2], 0.38)

    # ------------------------------------------------------------------ #
    #  AutoSizeMixin contract
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        return (self.width, self.minimum_height)

    def _subscribe_content(self):
        self.bind(
            text=self._update_size,
            minimum_height=self._update_size,
            padding=self._update_size,
            font_size=self._update_size,
        )

    def _unsubscribe_content(self):
        self.unbind(
            text=self._update_size,
            minimum_height=self._update_size,
            padding=self._update_size,
            font_size=self._update_size,
        )

    # ------------------------------------------------------------------ #
    #  CanvasDrawMixin extra hook (нижняя полоса фокуса)
    # ------------------------------------------------------------------ #

    def _draw_after_extra(self) -> None:
        line = self.line_color_focus if self.focus else self.line_color_normal
        if not line or len(line) < 4 or line[3] <= 0:
            return

        _, _, br_bottom_right, br_bottom_left = _expand_four(self.border_radius)
        _, _, _, bw_bottom = _expand_four(self.border_width)

        inset_left = max(br_bottom_left, bw_bottom)
        inset_right = max(br_bottom_right, bw_bottom)
        line_w = max(0.0, self.width - inset_left - inset_right)

        if line_w > 0:
            thickness = dp(2) if self.focus else dp(1)
            Color(*line)
            Rectangle(
                pos=(self.x + inset_left, self.y + bw_bottom),
                size=(line_w, thickness),
            )

    # ------------------------------------------------------------------ #
    #  Hooks
    # ------------------------------------------------------------------ #

    def on_background_color(self, instance, value):
        self._mute_kivy_bg()
        self._request_redraw()

    def on_color(self, instance, value):
        super().on_color(instance, value)
        self._apply_content_color()

    def on_bold(self, instance, value):
        self.font_name = _FONT_BOLD if value else _FONT_REGULAR

    def on_line_color_normal(self, instance, value):
        self._request_redraw()

    def on_line_color_focus(self, instance, value):
        self._request_redraw()

    def on_focus(self, instance, value):
        self._mute_kivy_bg()
        self._request_redraw()


Factory.register('StyledTextInput', cls=StyledTextInput)
