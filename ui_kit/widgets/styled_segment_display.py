from __future__ import annotations

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.graphics import Color, Mesh, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    OptionProperty,
    StringProperty,
    ObjectProperty,
)

from ui_kit.widgets.styled_label import StyledLabel

# Раскладка 7 сегментов:
#   -0-
#  |   |
#  5   1
#  |   |
#   -6-
#  |   |
#  4   2
#  |   |
#   -3-
_SEGMENT_MAP: dict[str, tuple[int, ...]] = {
    '0': (0, 1, 2, 3, 4, 5),
    '1': (1, 2),
    '2': (0, 1, 6, 4, 3),
    '3': (0, 1, 6, 2, 3),
    '4': (5, 6, 1, 2),
    '5': (0, 5, 6, 2, 3),
    '6': (0, 5, 4, 3, 2, 6),
    '7': (0, 1, 2),
    '8': (0, 1, 2, 3, 4, 5, 6),
    '9': (0, 1, 2, 3, 5, 6),
    '-': (6,),
    '_': (3,),
    ' ': (),
    'A': (0, 1, 2, 4, 5, 6),
    'B': (2, 3, 4, 5, 6),
    'C': (0, 3, 4, 5),
    'D': (1, 2, 3, 4, 6),
    'E': (0, 3, 4, 5, 6),
    'F': (0, 4, 5, 6),
    'H': (1, 2, 4, 5, 6),
    'L': (3, 4, 5),
    'O': (0, 1, 2, 3, 4, 5),
    'P': (0, 1, 4, 5, 6),
    'R': (4, 6),
    'S': (0, 2, 3, 5, 6),
    'U': (1, 2, 3, 4, 5),
}

_RETRO_PRESETS = {
    'led_red': {
        'bg': (0.09, 0.03, 0.03, 1.0),
        'border': (0.28, 0.08, 0.08, 1.0),
        'on': (1.0, 0.16, 0.12, 1.0),
        'off': (0.24, 0.05, 0.05, 0.28),
        'glow': (1.0, 0.10, 0.05, 0.20),
    },
    'vfd_green': {
        'bg': (0.02, 0.10, 0.08, 1.0),
        'border': (0.08, 0.30, 0.24, 1.0),
        'on': (0.18, 1.0, 0.62, 1.0),
        'off': (0.05, 0.22, 0.17, 0.24),
        'glow': (0.15, 1.0, 0.58, 0.22),
    },
}


class StyledSegmentDisplay(StyledLabel):
    """
    Display / indicator widget based on StyledLabel with retro 7-segment modes and blinking support:
      - 'label'     : standard StyledLabel text rendering
      - 'led_red'   : industrial red 7-segment LED bars
      - 'vfd_green' : vintage calculator plump green-cyan VFD digits with glow
    """

    display_text = StringProperty('')
    render_mode = OptionProperty('label', options=['label', 'led_red', 'vfd_green'])

    blinking = BooleanProperty(False)
    blink_interval = NumericProperty(0.45)

    segment_on_color = ColorProperty(None, allownone=True)
    segment_off_color = ColorProperty(None, allownone=True)
    segment_bg_color = ColorProperty(None, allownone=True)

    def __init__(self, theme=None, **kwargs):
        kwargs.setdefault('halign', 'center')
        kwargs.setdefault('valign', 'middle')
        if 'text' in kwargs and 'display_text' not in kwargs:
            kwargs['display_text'] = kwargs['text']

        self._blink_visible = True
        self._blink_ev = None
        self._saved_label_alpha: float | None = None

        super().__init__(theme=theme, **kwargs)

        self.bind(
            display_text=self._sync_display,
            render_mode=self._on_render_mode_changed,
            blinking=self._on_blinking_changed,
            blink_interval=self._on_blinking_changed,
            pos=self._redraw_segments,
            size=self._redraw_segments,
            segment_on_color=self._redraw_segments,
            segment_off_color=self._redraw_segments,
            segment_bg_color=self._redraw_segments,
        )

        self._on_render_mode_changed()
        self._sync_display()
        if self.blinking:
            self._start_blink()

    # ------------------------------------------------------------------ #
    #  Blinking & Display Sync
    # ------------------------------------------------------------------ #

    def _on_blinking_changed(self, *_args) -> None:
        if self.blinking:
            self._start_blink()
        else:
            self._stop_blink()

    def _start_blink(self) -> None:
        self._stop_blink_event_only()
        interval = max(0.08, float(self.blink_interval))
        self._blink_ev = Clock.schedule_interval(self._toggle_blink, interval)

    def _stop_blink_event_only(self) -> None:
        if self._blink_ev is not None:
            self._blink_ev.cancel()
            self._blink_ev = None

    def _stop_blink(self) -> None:
        self._stop_blink_event_only()
        self._blink_visible = True
        self._apply_blink_visual()

    def _toggle_blink(self, _dt: float) -> None:
        self._blink_visible = not self._blink_visible
        self._apply_blink_visual()

    def _apply_blink_visual(self) -> None:
        if self.render_mode == 'label':
            col = list(self.color)
            if not self._blink_visible:
                if self._saved_label_alpha is None:
                    self._saved_label_alpha = col[3] if col[3] > 0 else 1.0
                col[3] = 0.15
            else:
                col[3] = self._saved_label_alpha if self._saved_label_alpha is not None else 1.0
                self._saved_label_alpha = None
            self._internal_color_update = True
            try:
                self.color = col
            finally:
                self._internal_color_update = False
        else:
            self._redraw_segments()


    def _sync_display(self, *_args) -> None:
        if self.render_mode == 'label':
            self.text = self.display_text
        else:
            self._applying_tr = True
            try:
                self.text = ''
            finally:
                self._applying_tr = False
            self._redraw_segments()

    def _on_render_mode_changed(self, *_args) -> None:
        if self.render_mode == 'label':
            self.canvas.after.remove_group('retro_timer')
            self.clear_override('background_color')
            self.clear_override('border_color')
            self.clear_override('border_width')
            self.clear_override('border_radius')
            self._apply_blink_visual()
            self._sync_display()
        else:
            if self._saved_label_alpha is not None:
                col = list(self.color)
                col[3] = self._saved_label_alpha
                self._saved_label_alpha = None
                self._internal_color_update = True
                try:
                    self.color = col
                finally:
                    self._internal_color_update = False

            preset = _RETRO_PRESETS[self.render_mode]
            self.set_override('background_color', self.segment_bg_color or preset['bg'])
            self.set_override('border_color', preset['border'])
            self.set_override('border_width', dp(2))
            self.set_override('border_radius', dp(6))
            self._sync_display()

    # ------------------------------------------------------------------ #
    #  Vector 7-Segment Drawing
    # ------------------------------------------------------------------ #

    def _redraw_segments(self, *_args) -> None:
        self.canvas.after.remove_group('retro_timer')
        if self.render_mode == 'label' or self.width <= 4 or self.height <= 4:
            return

        preset = _RETRO_PRESETS[self.render_mode]
        on_col = tuple(self.segment_on_color or preset['on'])
        off_col = tuple(self.segment_off_color or preset['off'])
        glow_col = preset['glow'] if self.segment_on_color is None else (
            on_col[0], on_col[1], on_col[2], 0.20
        )

        # При мигании в фазе "потушено" активные сегменты гаснут, остаются только тусклые
        lit = self._blink_visible if self.blinking else True

        text_str = (self.display_text or '').upper()
        is_plump = (self.render_mode == 'vfd_green')

        pad_x = dp(10)
        pad_y = dp(8)
        avail_w = max(10.0, self.width - pad_x * 2)
        avail_h = max(10.0, self.height - pad_y * 2)

        rel_units = [0.38 if ch in (':', '.') else 1.0 for ch in text_str]
        gap_ratio = 0.24
        total_units = sum(rel_units) + gap_ratio * max(0, len(rel_units) - 1)

        digit_w = min(avail_w / max(0.1, total_units), avail_h / 1.75)
        digit_h = digit_w * 1.75
        gap = digit_w * gap_ratio
        total_w = sum(u * digit_w for u in rel_units) + gap * max(0, len(rel_units) - 1)

        cur_x = self.x + (self.width - total_w) / 2.0
        base_y = self.y + (self.height - digit_h) / 2.0

        with self.canvas.after:
            for ch, u in zip(text_str, rel_units):
                cell_w = u * digit_w
                if ch == ':':
                    self._draw_colon(cur_x, base_y, cell_w, digit_h, on_col if lit else off_col, glow_col, is_plump, lit)
                elif ch == '.':
                    self._draw_dot(cur_x, base_y, cell_w, digit_h, on_col if lit else off_col, glow_col, is_plump, lit)
                else:
                    active = _SEGMENT_MAP.get(ch, ()) if lit else ()
                    self._draw_digit(
                        cur_x, base_y, cell_w, digit_h,
                        active, on_col, off_col, glow_col, is_plump,
                    )
                cur_x += cell_w + gap

    def _draw_colon(self, x: float, y: float, w: float, h: float, col, glow_col, is_plump: bool, lit: bool) -> None:
        r = max(2.0, w * (0.34 if is_plump else 0.26))
        cx = x + (w - r) / 2.0
        for cy in (y + h * 0.30 - r / 2.0, y + h * 0.70 - r / 2.0):
            if lit:
                Color(*glow_col, group='retro_timer')
                RoundedRectangle(
                    pos=(cx - r * 0.4, cy - r * 0.4),
                    size=(r * 1.8, r * 1.8),
                    radius=[r],
                    group='retro_timer',
                )
            Color(*col, group='retro_timer')
            RoundedRectangle(
                pos=(cx, cy),
                size=(r, r),
                radius=[r / 2.0 if is_plump else 1.0],
                group='retro_timer',
            )

    def _draw_dot(self, x: float, y: float, w: float, h: float, col, glow_col, is_plump: bool, lit: bool) -> None:
        r = max(2.0, w * (0.36 if is_plump else 0.28))
        cx = x + (w - r) / 2.0
        cy = y + r * 0.2
        if lit:
            Color(*glow_col, group='retro_timer')
            RoundedRectangle(
                pos=(cx - r * 0.4, cy - r * 0.4),
                size=(r * 1.8, r * 1.8),
                radius=[r],
                group='retro_timer',
            )
        Color(*col, group='retro_timer')
        RoundedRectangle(
            pos=(cx, cy),
            size=(r, r),
            radius=[r / 2.0 if is_plump else 1.0],
            group='retro_timer',
        )

    def _draw_digit(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        active: tuple[int, ...],
        on_col,
        off_col,
        glow_col,
        is_plump: bool,
    ) -> None:
        t = max(2.2, w * (0.19 if is_plump else 0.13))
        half_t = t / 2.0
        mid_y = y + h / 2.0
        inset = t * (1.15 if is_plump else 1.32)
        mid_inset = inset * 0.68

        segs = (
            (x + inset,      y + h - half_t,    x + w - inset, y + h - half_t,    True),   # 0: top
            (x + w - half_t, mid_y + mid_inset, x + w - half_t, y + h - inset,    False),  # 1: top-right
            (x + w - half_t, y + inset,         x + w - half_t, mid_y - mid_inset, False),  # 2: bottom-right
            (x + inset,      y + half_t,        x + w - inset, y + half_t,        True),   # 3: bottom
            (x + half_t,     y + inset,         x + half_t,    mid_y - mid_inset, False),  # 4: bottom-left
            (x + half_t,     mid_y + mid_inset, x + half_t,    y + h - inset,     False),  # 5: top-left
            (x + inset,      mid_y,             x + w - inset, mid_y,             True),   # 6: middle
        )

        for idx, (x1, y1, x2, y2, horiz) in enumerate(segs):
            if idx in active:
                self._emit_segment(x1, y1, x2, y2, t * 1.28, horiz, glow_col, is_plump)
                self._emit_segment(x1, y1, x2, y2, t, horiz, on_col, is_plump)
            else:
                self._emit_segment(x1, y1, x2, y2, t, horiz, off_col, is_plump)

    def _emit_segment(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        thickness: float,
        horiz: bool,
        rgba,
        is_plump: bool,
    ) -> None:
        Color(*rgba, group='retro_timer')
        ht = thickness / 2.0
        if is_plump:
            if horiz:
                pos = (x1 - ht * 0.4, y1 - ht)
                size = (max(2.0, (x2 - x1) + ht * 0.8), thickness)
            else:
                pos = (x1 - ht, y1 - ht * 0.4)
                size = (thickness, max(2.0, (y2 - y1) + ht * 0.8))
            RoundedRectangle(pos=pos, size=size, radius=[ht * 0.85], group='retro_timer')
        else:
            tip = ht * 0.75
            if horiz:
                pts = [
                    x1 - tip, y1, 0, 0,
                    x1, y1 + ht, 0, 0,
                    x2, y2 + ht, 0, 0,
                    x2 + tip, y2, 0, 0,
                    x2, y2 - ht, 0, 0,
                    x1, y1 - ht, 0, 0,
                ]
            else:
                pts = [
                    x1, y1 - tip, 0, 0,
                    x1 - ht, y1, 0, 0,
                    x2 - ht, y2, 0, 0,
                    x2, y2 + tip, 0, 0,
                    x2 + ht, y2, 0, 0,
                    x1 + ht, y1, 0, 0,
                ]
            Mesh(
                vertices=pts,
                indices=list((0, 1, 2, 0, 2, 3, 0, 3, 4, 0, 4, 5)),
                mode='triangles',
                group='retro_timer',
            )


Factory.register('StyledSegmentDisplay', cls=StyledSegmentDisplay)


