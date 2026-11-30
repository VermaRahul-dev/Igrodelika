"""
StyledSwitch — Material 3 toggle switch built on StyledWidgetMixin.
Supports smooth thumb animation, optional clickable label, and theme palette colors.
"""
from __future__ import annotations

from kivy.animation import Animation
from kivy.factory import Factory
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    StringProperty,
    VariableListProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledSwitch(ButtonBehavior, StyledWidgetMixin, BoxLayout):
    """Material 3 toggle switch with animated thumb and optional text label."""

    checked = BooleanProperty(False)
    text = StringProperty('')
    color = ColorProperty([0, 0, 0, 1])
    font_size = NumericProperty(0)
    spacing = NumericProperty(0)
    padding = VariableListProperty([0, 0, 0, 0])

    # Размеры дорожки тумблера (M3 стандарт: 52dp x 32dp)
    track_width = NumericProperty(0)
    track_height = NumericProperty(0)

    # Внутренний прогресс анимации бегунка (0.0 = выкл, 1.0 = вкл)
    _thumb_progress = NumericProperty(0.0)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'switch')
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('auto_size', True)
        kwargs.setdefault('track_hover', True)
        kwargs.setdefault('allow_ripple', False)
        kwargs.setdefault('track_width', dp(52))
        kwargs.setdefault('track_height', dp(32))

        self._track_widget: Widget | None = None
        self._label: Label | None = None

        super().__init__(**kwargs)

        self._thumb_progress = 1.0 if self.checked else 0.0
        self._build_children()
        self._init_style(theme, explicit)

        self.bind(
            checked=self._on_checked_changed,
            text=self._on_text_changed,
            track_width=self._on_track_size_changed,
            track_height=self._on_track_size_changed,
            font_size=self._on_font_size_changed,
            color=self._sync_visuals,
            disabled=self._sync_visuals,
            hover=self._sync_visuals,
            _thumb_progress=self._redraw_track,
        )

        self._sync_visuals()

    def _build_children(self) -> None:
        self._track_widget = Widget(
            size_hint=(None, None),
            size=(self.track_width, self.track_height),
            pos_hint={'center_y': 0.5},
        )
        self._track_widget.bind(pos=self._redraw_track, size=self._redraw_track)
        self.add_widget(self._track_widget)

        self._label = Label(
            text=self.text,
            font_size=self.font_size,
            halign='left',
            valign='middle',
            size_hint=(None, None),
            pos_hint={'center_y': 0.5},
        )
        self._label.bind(texture_size=self._on_label_texture)
        if self.text:
            self.add_widget(self._label)

    def on_release(self):
        self.checked = not self.checked

    def _on_checked_changed(self, instance, value: bool) -> None:
        target = 1.0 if value else 0.0
        Animation.cancel_all(self, '_thumb_progress')
        Animation(_thumb_progress=target, duration=0.16, t='out_quad').start(self)
        self._sync_visuals()

    # ------------------------------------------------------------------ #
    #  Цвета и отрисовка тумблера (Material 3)
    # ------------------------------------------------------------------ #

    def _resolve_colors(self):
        palette = self._palette()
        disabled = self._is_disabled()

        primary = tuple(palette.get('primary', (0.4, 0.31, 0.64, 1.0)))
        on_primary = tuple(palette.get('on_primary', (1.0, 1.0, 1.0, 1.0)))
        surface_var = tuple(palette.get('surface_container_highest', (0.9, 0.88, 0.93, 1.0)))
        outline = tuple(palette.get('outline', (0.47, 0.45, 0.5, 1.0)))
        on_surface = tuple(palette.get('on_surface', (0.11, 0.11, 0.12, 1.0)))

        if disabled:
            if self.checked:
                track_bg = (on_surface[0], on_surface[1], on_surface[2], 0.12)
                border_col = (0, 0, 0, 0)
                thumb_col = (on_primary[0], on_primary[1], on_primary[2], 0.9)
            else:
                track_bg = (surface_var[0], surface_var[1], surface_var[2], 0.12)
                border_col = (on_surface[0], on_surface[1], on_surface[2], 0.12)
                thumb_col = (on_surface[0], on_surface[1], on_surface[2], 0.38)
            label_col = (on_surface[0], on_surface[1], on_surface[2], 0.38)
        else:
            if self.checked:
                track_bg = primary
                border_col = (0, 0, 0, 0)
                thumb_col = on_primary
            else:
                track_bg = surface_var
                border_col = outline
                thumb_col = outline
            label_col = tuple(palette.get('on_surface', self.color))

        return track_bg, border_col, thumb_col, label_col

    def _redraw_track(self, *a) -> None:
        if self._track_widget is None:
            return
        canvas = self._track_widget.canvas
        canvas.clear()

        x, y = self._track_widget.pos
        w, h = self._track_widget.size
        if w <= 0 or h <= 0:
            return

        radius = h / 2.0
        t = float(self._thumb_progress)
        track_bg, border_col, thumb_col, _ = self._resolve_colors()

        # Диаметр бегунка плавно растёт с 16dp (выкл) до 24dp (вкл) по гайдам M3
        d_off = min(h * 0.5, dp(16))
        d_on = min(h * 0.75, dp(24))
        thumb_d = d_off + (d_on - d_off) * t

        # Позиция центра бегунка по горизонтали
        pad_off = (h - d_off) / 2.0
        pad_on = (h - d_on) / 2.0
        start_cx = x + pad_off + d_off / 2.0
        end_cx = x + w - pad_on - d_on / 2.0
        cx = start_cx + (end_cx - start_cx) * t
        cy = y + h / 2.0

        with canvas:
            # 1. Фон дорожки
            Color(*track_bg)
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[radius])

            # 2. Контур дорожки (в выключенном состоянии)
            if border_col[3] > 0:
                bw = max(1.0, dp(2))
                half = bw / 2.0
                Color(*border_col)
                Line(
                    rounded_rectangle=[
                        x + half, y + half,
                        max(0.0, w - bw), max(0.0, h - bw),
                        max(0.0, radius - half),
                    ],
                    width=bw,
                )

            # 3. M3 hover state-layer вокруг бегунка
            if self.hover and not self._is_disabled():
                palette = self._palette()
                halo_base = palette.get('primary' if self.checked else 'on_surface', (0.4, 0.31, 0.64, 1.0))
                halo_d = h * 1.35
                Color(halo_base[0], halo_base[1], halo_base[2], 0.12)
                Ellipse(
                    pos=(cx - halo_d / 2.0, cy - halo_d / 2.0),
                    size=(halo_d, halo_d),
                )

            # 4. Круглый бегунок
            Color(*thumb_col)
            Ellipse(
                pos=(cx - thumb_d / 2.0, cy - thumb_d / 2.0),
                size=(thumb_d, thumb_d),
            )

    def _sync_visuals(self, *a) -> None:
        self._redraw_track()
        if self._label is not None:
            _, _, _, label_col = self._resolve_colors()
            self._label.color = label_col

    def _apply_content_color(self) -> None:
        self._sync_visuals()

    # ------------------------------------------------------------------ #
    #  Обработчики свойств и AutoSizeMixin
    # ------------------------------------------------------------------ #

    def _on_text_changed(self, instance, value: str) -> None:
        if self._label is None:
            return
        self._label.text = value
        if value and self._label.parent is None:
            self.add_widget(self._label)
        elif not value and self._label.parent is not None:
            self.remove_widget(self._label)

    def _on_label_texture(self, instance, texture_size) -> None:
        instance.size = texture_size

    def _on_track_size_changed(self, *a) -> None:
        if self._track_widget is not None:
            self._track_widget.size = (self.track_width, self.track_height)

    def _on_font_size_changed(self, instance, value: float) -> None:
        if self._label is not None and value > 0:
            self._label.font_size = value
            self._label.texture_update()

    def _measure_content(self):
        l, t, r, b = self.padding
        tw_track = self.track_width
        th_track = self.track_height
        if self.text and self._label is not None:
            tw_lbl, th_lbl = self._label.texture_size
            return (
                l + tw_track + self.spacing + tw_lbl + r,
                t + max(th_track, th_lbl) + b,
            )
        return (l + tw_track + r, t + th_track + b)

    def _subscribe_content(self):
        self.bind(
            padding=self._update_size,
            spacing=self._update_size,
            track_width=self._update_size,
            track_height=self._update_size,
        )
        if self._label is not None:
            self._label.bind(texture_size=self._update_size)

    def _unsubscribe_content(self):
        self.unbind(
            padding=self._update_size,
            spacing=self._update_size,
            track_width=self._update_size,
            track_height=self._update_size,
        )
        if self._label is not None:
            self._label.unbind(texture_size=self._update_size)


Factory.register('StyledSwitch', cls=StyledSwitch)
