"""
StyledMatrixDisplay — traffic-light / dot-matrix LED display widget.
Renders any text (including Cyrillic) or icon (MDI glyph / PNG) as a grid
of glowing circular LED dots with customizable color, density, and blinking.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.factory import Factory
from kivy.graphics import Color, Ellipse
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    OptionProperty,
    StringProperty,
)

from asset_kit.manager.asset_manager import AssetManager
from ui_kit.widgets.styled_label import StyledLabel


# Чёткий светодиодный шрифт 5x7 (каждая строка — 5 пикселей ширины, 7 рядов высоты)
_FONT_5X7: dict[str, tuple[str, ...]] = {
    ' ': ('.....', '.....', '.....', '.....', '.....', '.....', '.....'),
    '0': ('.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.'),
    '1': ('..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'),
    '2': ('.###.', '#...#', '....#', '..##.', '.#...', '#....', '#####'),
    '3': ('#####', '....#', '...#.', '..##.', '....#', '#...#', '.###.'),
    '4': ('...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'),
    '5': ('#####', '#....', '####.', '....#', '....#', '#...#', '.###.'),
    '6': ('.###.', '#....', '####.', '#...#', '#...#', '#...#', '.###.'),
    '7': ('#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'),
    '8': ('.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'),
    '9': ('.###.', '#...#', '#...#', '.####', '....#', '#...#', '.###.'),
    ':': ('.....', '..#..', '..#..', '.....', '..#..', '..#..', '.....'),
    '.': ('.....', '.....', '.....', '.....', '.....', '..#..', '..#..'),
    '-': ('.....', '.....', '.....', '.###.', '.....', '.....', '.....'),
    '!': ('..#..', '..#..', '..#..', '..#..', '..#..', '.....', '..#..'),
    'A': ('.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'),
    'B': ('####.', '#...#', '#...#', '####.', '#...#', '#...#', '####.'),
    'C': ('.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'),
    'D': ('####.', '#...#', '#...#', '#...#', '#...#', '#...#', '####.'),
    'E': ('#####', '#....', '#....', '####.', '#....', '#....', '#####'),
    'F': ('#####', '#....', '#....', '####.', '#....', '#....', '#....'),
    'G': ('.###.', '#...#', '#....', '#.###', '#...#', '#...#', '.###.'),
    'H': ('#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'),
    'I': ('.###.', '..#..', '..#..', '..#..', '..#..', '..#..', '.###.'),
    'K': ('#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'),
    'L': ('#....', '#....', '#....', '#....', '#....', '#....', '#####'),
    'M': ('#...#', '##.##', '#.#.#', '#...#', '#...#', '#...#', '#...#'),
    'N': ('#...#', '##..#', '#.#.#', '#..##', '#...#', '#...#', '#...#'),
    'O': ('.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'),
    'P': ('####.', '#...#', '#...#', '####.', '#....', '#....', '#....'),
    'R': ('####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'),
    'S': ('.###.', '#...#', '#....', '.###.', '....#', '#...#', '.###.'),
    'T': ('#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'),
    'U': ('#...#', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'),
    'V': ('#...#', '#...#', '#...#', '#...#', '.#.#.', '.#.#.', '..#..'),
    'W': ('#...#', '#...#', '#...#', '#.#.#', '#.#.#', '##.##', '#...#'),
    'X': ('#...#', '.#.#.', '..#..', '..#..', '..#..', '.#.#.', '#...#'),
    'Y': ('#...#', '.#.#.', '..#..', '..#..', '..#..', '..#..', '..#..'),
    'Z': ('#####', '....#', '...#.', '..#..', '.#...', '#....', '#####'),
    # Кириллица
    'А': ('.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'),
    'Б': ('#####', '#....', '#....', '####.', '#...#', '#...#', '####.'),
    'В': ('####.', '#...#', '#...#', '####.', '#...#', '#...#', '####.'),
    'Г': ('#####', '#....', '#....', '#....', '#....', '#....', '#....'),
    'Д': ('..##.', '.#..#', '.#..#', '.#..#', '.#..#', '#####', '#...#'),
    'Е': ('#####', '#....', '#....', '####.', '#....', '#....', '#####'),
    'Ё': ('.#.#.', '#####', '#....', '####.', '#....', '#....', '#####'),
    'Ж': ('#.#.#', '#.#.#', '.###.', '..#..', '.###.', '#.#.#', '#.#.#'),
    'З': ('.###.', '#...#', '....#', '..##.', '....#', '#...#', '.###.'),
    'И': ('#...#', '#...#', '#..##', '#.#.#', '##..#', '#...#', '#...#'),
    'Й': ('.#.#.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '#...#'),
    'К': ('#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'),
    'Л': ('..###', '.#..#', '.#..#', '.#..#', '.#..#', '.#..#', '#...#'),
    'М': ('#...#', '##.##', '#.#.#', '#...#', '#...#', '#...#', '#...#'),
    'Н': ('#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'),
    'О': ('.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'),
    'П': ('#####', '#...#', '#...#', '#...#', '#...#', '#...#', '#...#'),
    'Р': ('####.', '#...#', '#...#', '####.', '#....', '#....', '#....'),
    'С': ('.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'),
    'Т': ('#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'),
    'У': ('#...#', '#...#', '#...#', '.####', '....#', '#...#', '.###.'),
    'Ф': ('..#..', '.###.', '#.#.#', '#.#.#', '.###.', '..#..', '..#..'),
    'Х': ('#...#', '.#.#.', '..#..', '..#..', '..#..', '.#.#.', '#...#'),
    'Ц': ('#..#.', '#..#.', '#..#.', '#..#.', '#..#.', '#####', '....#'),
    'Ч': ('#...#', '#...#', '#...#', '.####', '....#', '....#', '....#'),
    'Ш': ('#.#.#', '#.#.#', '#.#.#', '#.#.#', '#.#.#', '#.#.#', '#####'),
    'Щ': ('#.#.#', '#.#.#', '#.#.#', '#.#.#', '#.#.#', '#####', '....#'),
    'Ъ': ('##...', '.#...', '.####', '.#..#', '.#..#', '.#..#', '.####'),
    'Ы': ('#...#', '#...#', '###.#', '#..##', '#..##', '#..##', '###.#'),
    'Ь': ('#....', '#....', '####.', '#...#', '#...#', '#...#', '####.'),
    'Э': ('.###.', '#...#', '....#', '..###', '....#', '#...#', '.###.'),
    'Ю': ('#.##.', '#.#.#', '#.#.#', '###.#', '#.#.#', '#.#.#', '#.##.'),
    'Я': ('.####', '#...#', '#...#', '.####', '..#..', '.#.#.', '#...#'),
}


class StyledMatrixDisplay(StyledLabel):
    """
    Dot-matrix LED display widget:
      - `display_text`: any string (auto-rasterized onto the LED grid)
      - `icon`: optional MDI glyph ('mdi:walk', 'arrow-up') or icon file instead of text
      - `led_color`: RGBA color of active LEDs (default: amber traffic-light)
      - `dot_pitch`: distance between LED centers in dp
      - `blinking` / `blink_interval`: traffic-light style flashing
    """

    display_text = StringProperty('')
    icon = StringProperty('')
    render_mode = OptionProperty('matrix', options=['label', 'matrix'])

    led_color = ColorProperty([1.0, 0.72, 0.05, 1.0])
    led_off_color = ColorProperty([0.16, 0.16, 0.18, 0.35])
    led_bg_color = ColorProperty([0.05, 0.05, 0.06, 1.0])

    dot_pitch = NumericProperty(0)
    dot_fill = NumericProperty(0.76)  # отношение диаметра диода к шагу сетки (0.35 .. 0.92)

    blinking = BooleanProperty(False)
    blink_interval = NumericProperty(0.5)

    def __init__(self, theme=None, **kwargs):
        kwargs.setdefault('halign', 'center')
        kwargs.setdefault('valign', 'middle')
        kwargs.setdefault('dot_pitch', dp(5))
        if 'text' in kwargs and 'display_text' not in kwargs:
            kwargs['display_text'] = kwargs['text']

        self._blink_visible = True
        self._blink_ev = None
        self._mask_grid: list[list[bool]] = []
        self._grid_dims: tuple[int, int] = (0, 0)

        super().__init__(theme=theme, **kwargs)

        self.bind(
            display_text=self._rebuild_and_redraw,
            icon=self._rebuild_and_redraw,
            render_mode=self._on_mode_changed,
            dot_pitch=self._rebuild_and_redraw,
            dot_fill=self._redraw_dots,
            led_color=self._redraw_dots,
            led_off_color=self._redraw_dots,
            led_bg_color=self._on_mode_changed,
            blinking=self._on_blinking_changed,
            blink_interval=self._on_blinking_changed,
            pos=self._redraw_dots,
            size=self._rebuild_and_redraw,
        )

        self._on_mode_changed()
        if self.blinking:
            self._start_blink()

    # ------------------------------------------------------------------ #
    #  Blinking & Lifecycle
    # ------------------------------------------------------------------ #

    def on_parent(self, instance, parent):
        if parent is None:
            self._stop_blink_event_only()
        elif self.blinking and self._blink_ev is None:
            self._start_blink()

    def _on_blinking_changed(self, *_args) -> None:
        if self.blinking:
            self._start_blink()
        else:
            self._stop_blink()

    def _start_blink(self) -> None:
        self._stop_blink_event_only()
        self._blink_ev = Clock.schedule_interval(
            self._toggle_blink, max(0.08, float(self.blink_interval))
        )

    def _stop_blink_event_only(self) -> None:
        if self._blink_ev is not None:
            self._blink_ev.cancel()
            self._blink_ev = None

    def _stop_blink(self) -> None:
        self._stop_blink_event_only()
        self._blink_visible = True
        self._redraw_dots()

    def _toggle_blink(self, _dt: float) -> None:
        self._blink_visible = not self._blink_visible
        self._redraw_dots()

    # ------------------------------------------------------------------ #
    #  Mode Switching
    # ------------------------------------------------------------------ #

    def _on_mode_changed(self, *_args) -> None:
        if self.render_mode == 'label':
            self.canvas.after.remove_group('led_matrix')
            self.clear_override('background_color')
            self.clear_override('border_color')
            self.clear_override('border_width')
            self.clear_override('border_radius')
            self.text = self.display_text
        else:
            self._applying_tr = True
            try:
                self.text = ''
            finally:
                self._applying_tr = False
            self.set_override('background_color', tuple(self.led_bg_color))
            self.set_override('border_color', (0.22, 0.22, 0.25, 1.0))
            self.set_override('border_width', dp(2))
            self.set_override('border_radius', dp(8))
            self._rebuild_and_redraw()

    # ------------------------------------------------------------------ #
    #  Rasterize Text or Icon into Boolean Dot Matrix
    # ------------------------------------------------------------------ #

    def _sample_source_texture(self, cols: int, rows: int):
        """Returns a Kivy Texture for either `self.icon` (PNG/MDI) or `self.display_text`."""
        if self.icon:
            am = AssetManager.default()
            raw = self.icon.strip()
            if not raw.startswith('mdi:'):
                file_path = am.find_icon(raw)
                if file_path is not None:
                    return CoreImage(str(file_path)).texture

            icon_name = raw[4:] if raw.startswith('mdi:') else raw
            px_size = max(12, min(cols, rows))
            wrapper = am.resolve_texture(f'mdi:{icon_name}@{px_size}')
            if wrapper is not None and wrapper.native is not None:
                return wrapper.native

        txt = self.display_text or ''
        if not txt:
            return None

        core = CoreLabel(
            text=txt,
            font_size=max(12, int(rows * 1.6)),
            bold=True,
            color=(1, 1, 1, 1),
        )
        core.refresh()
        return core.texture

    def _rebuild_and_redraw(self, *_args) -> None:
        if self.render_mode != 'matrix' or self.width <= 8 or self.height <= 8:
            self.canvas.after.remove_group('led_matrix')
            return

        pitch = max(dp(3), float(self.dot_pitch))
        pad = dp(8)
        avail_w = max(pitch, self.width - pad * 2)
        avail_h = max(pitch, self.height - pad * 2)

        cols = max(1, int(avail_w // pitch))
        rows = max(1, int(avail_h // pitch))
        self._grid_dims = (cols, rows)

        grid = [[False] * cols for _ in range(rows)]
        if not self.icon and self.display_text:
            pixel_grid = self._build_pixel_font_grid(self.display_text, cols, rows)
            if pixel_grid is not None:
                self._mask_grid = pixel_grid
                self._redraw_dots()
                return
            
        tex = self._sample_source_texture(cols, rows)

        if tex is not None and tex.width > 0 and tex.height > 0:
            tw, th = tex.width, tex.height
            pixels = tex.pixels

            scale = min(cols / tw, rows / th)
            draw_w = max(1.0, tw * scale)
            draw_h = max(1.0, th * scale)
            off_x = (cols - draw_w) / 2.0
            off_y = (rows - draw_h) / 2.0

            for r in range(rows):
                ty_norm = (rows - 1 - r - off_y + 0.5) / draw_h
                if ty_norm < 0.0 or ty_norm >= 1.0:
                    continue
                py = min(th - 1, max(0, int(ty_norm * th)))
                row_offset = py * tw * 4

                for c in range(cols):
                    tx_norm = (c - off_x + 0.5) / draw_w
                    if tx_norm < 0.0 or tx_norm >= 1.0:
                        continue
                    px = min(tw - 1, max(0, int(tx_norm * tw)))
                    alpha = pixels[row_offset + px * 4 + 3]
                    if alpha > 96:
                        grid[r][c] = True

        self._mask_grid = grid
        self._redraw_dots()

    # ------------------------------------------------------------------ #
    #  Draw Glowing Traffic-Light LED Dots
    # ------------------------------------------------------------------ #

    def _redraw_dots(self, *_args) -> None:
        self.canvas.after.remove_group('led_matrix')
        if self.render_mode != 'matrix' or not self._mask_grid:
            return

        cols, rows = self._grid_dims
        if cols <= 0 or rows <= 0:
            return

        pitch = max(dp(3), float(self.dot_pitch))
        dot_d = max(2.0, pitch * max(0.35, min(0.92, float(self.dot_fill))))
        glow_d = dot_d * 1.65

        grid_w = cols * pitch
        grid_h = rows * pitch
        start_x = self.x + (self.width - grid_w) / 2.0 + (pitch - dot_d) / 2.0
        start_y = self.y + (self.height - grid_h) / 2.0 + (pitch - dot_d) / 2.0

        on_r, on_g, on_b, on_a = self.led_color
        off_col = tuple(self.led_off_color)
        glow_col = (on_r, on_g, on_b, on_a * 0.22)
        spec_col = (
            min(1.0, on_r + 0.45),
            min(1.0, on_g + 0.45),
            min(1.0, on_b + 0.45),
            on_a * 0.85,
        )
        lit = self._blink_visible if self.blinking else True

        glow_offset = (glow_d - dot_d) / 2.0
        spec_d = dot_d * 0.32
        spec_dx = dot_d * 0.22
        spec_dy = dot_d * 0.48

        with self.canvas.after:
            # 1. Выключенные диоды матрицы
            Color(*off_col, group='led_matrix')
            for r in range(rows):
                y = start_y + r * pitch
                row_mask = self._mask_grid[r]
                for c in range(cols):
                    if not (lit and row_mask[c]):
                        Ellipse(pos=(start_x + c * pitch, y), size=(dot_d, dot_d), group='led_matrix')

            if lit:
                # 2. Ореол свечения
                Color(*glow_col, group='led_matrix')
                for r in range(rows):
                    y = start_y + r * pitch - glow_offset
                    row_mask = self._mask_grid[r]
                    for c in range(cols):
                        if row_mask[c]:
                            Ellipse(
                                pos=(start_x + c * pitch - glow_offset, y),
                                size=(glow_d, glow_d),
                                group='led_matrix',
                            )

                # 3. Основные линзы горящих диодов
                Color(on_r, on_g, on_b, on_a, group='led_matrix')
                for r in range(rows):
                    y = start_y + r * pitch
                    row_mask = self._mask_grid[r]
                    for c in range(cols):
                        if row_mask[c]:
                            Ellipse(pos=(start_x + c * pitch, y), size=(dot_d, dot_d), group='led_matrix')

                # 4. Блик на линзе светодиода
                Color(*spec_col, group='led_matrix')
                for r in range(rows):
                    y = start_y + r * pitch + spec_dy
                    row_mask = self._mask_grid[r]
                    for c in range(cols):
                        if row_mask[c]:
                            Ellipse(
                                pos=(start_x + c * pitch + spec_dx, y),
                                size=(spec_d, spec_d),
                                group='led_matrix',
                            )


    def _build_pixel_font_grid(self, text: str, cols: int, rows: int) -> list[list[bool]] | None:
        up = text.upper()
        if not up or any(ch not in _FONT_5X7 for ch in up):
            return None

        glyph_w, glyph_h = 5, 7
        char_gap = 1
        bmp_w = len(up) * glyph_w + max(0, len(up) - 1) * char_gap
        bmp_h = glyph_h

        # Строим плоский булев битмап текста (y=0 сверху .. bmp_h-1 снизу)
        bmp = [[False] * bmp_w for _ in range(bmp_h)]
        for idx, ch in enumerate(up):
            glyph = _FONT_5X7[ch]
            x0 = idx * (glyph_w + char_gap)
            for gy in range(glyph_h):
                row_str = glyph[gy]
                for gx in range(glyph_w):
                    if row_str[gx] == '#':
                        bmp[gy][x0 + gx] = True

        # Целочисленный масштаб (или вписывание по размеру сетки) без размытия
        scale = max(1, min(cols // bmp_w, rows // bmp_h))
        if cols < bmp_w or rows < bmp_h:
            scale_f = min(cols / bmp_w, rows / bmp_h)
        else:
            scale_f = float(scale)

        draw_w = bmp_w * scale_f
        draw_h = bmp_h * scale_f
        off_x = (cols - draw_w) / 2.0
        off_y = (rows - draw_h) / 2.0

        grid = [[False] * cols for _ in range(rows)]
        for r in range(rows):
            by = int((rows - 1 - r - off_y) / scale_f)
            if by < 0 or by >= bmp_h:
                continue
            for c in range(cols):
                bx = int((c - off_x) / scale_f)
                if 0 <= bx < bmp_w and bmp[by][bx]:
                    grid[r][c] = True
        return grid


Factory.register('StyledMatrixDisplay', cls=StyledMatrixDisplay)
