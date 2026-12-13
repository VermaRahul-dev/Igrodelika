from __future__ import annotations
import weakref
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import (
    BorderImage,
    CanvasBase,
    Color,
    Ellipse,
    Line,
    Rectangle,
    RoundedRectangle,
    RenderContext
)
from kivy.graphics.stencil_instructions import (
    StencilPop,
    StencilPush,
    StencilUnUse,
    StencilUse,
)
from kivy.properties import (
    ColorProperty,
    NumericProperty,
    StringProperty,
    VariableListProperty,
    BooleanProperty,
)

from asset_kit.manager.asset_manager import AssetManager

_STATE_LAYER_KEYS = {
    'pressed':   'pressed_color',
    'hover':     'hover_color',
    'focused':   'focused_color',
    'selected':  'selected_color',
    'activated': 'activated_color',
    'disabled':  'disabled_bg_color',
}

_STATE_BORDER_KEYS = {
    'pressed':   'pressed_border_color',
    'hover':     'hover_border_color',
    'focused':   'focused_border_color',
    'selected':  'selected_border_color',
    'activated': 'activated_border_color',
    'disabled':  'disabled_border_color',
}


def _any_nonzero(values) -> bool:
    return any(v > 0 for v in values)


def _has_color(value) -> bool:
    return value is not None and value[-1] > 0


def _resolve_widget_texture(path: str):
    wrapped = AssetManager.default().resolve_texture(path)
    if wrapped is not None:
        return getattr(wrapped, 'native', wrapped)
    return CoreImage(path).texture

def _expand_four(values) -> tuple[float, float, float, float]:
    if values is None:
        return (0.0, 0.0, 0.0, 0.0)
    if isinstance(values, (int, float)) and not isinstance(values, bool):
        v = float(values)
        return (v, v, v, v)
    vals = [float(v) for v in values]
    if len(vals) == 4:
        return (vals[0], vals[1], vals[2], vals[3])
    if len(vals) == 2:
        return (vals[0], vals[1], vals[0], vals[1])
    if len(vals) == 1:
        return (vals[0], vals[0], vals[0], vals[0])
    return (0.0, 0.0, 0.0, 0.0)


class CanvasDrawMixin:
    """Canvas rendering via isolated CanvasBase groups (backgrounds in before, borders & ripple in after)."""

    # --- background / border ---
    background_shader = StringProperty('')
    shader_auto_play = BooleanProperty(True)
    shader_fps = NumericProperty(60.0)
    background_color = ColorProperty([0, 0, 0, 0])
    border_color = ColorProperty([0, 0, 0, 0])
    border_width = VariableListProperty([0, 0, 0, 0])
    border_radius = VariableListProperty([0, 0, 0, 0])

    # --- images ---
    border_image = StringProperty('')
    border_image_border = VariableListProperty([0, 0, 0, 0])
    background_image = StringProperty('')
    background_mode = StringProperty('stretch')
    hover_image = StringProperty('')
    pressed_image = StringProperty('')
    focused_image = StringProperty('')
    selected_image = StringProperty('')
    activated_image = StringProperty('')
    disabled_image = StringProperty('')

    # --- misc ---
    tint = ColorProperty([1, 1, 1, 1])
    elevation = NumericProperty(0)

    _redraw_scheduled: bool = False
    _before_sig = None
    _after_sig = None

    _active_shader_widgets: weakref.WeakSet = weakref.WeakSet()
    _shared_shader_clock_ev = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._draw_before_group = CanvasBase()
        self._draw_after_group = CanvasBase()
        self._ripple_group = CanvasBase()

        if self.canvas is not None:
            self.canvas.before.add(self._draw_before_group)
            self.canvas.after.add(self._draw_after_group)
            self.canvas.after.add(self._ripple_group)

        self._reset_before_refs()
        self._reset_after_refs()
        self.bind(
            pos=self._request_redraw,
            size=self._request_redraw,
            border_width=self._on_border_width_changed,
            background_shader = self._request_redraw,
            shader_auto_play=self._sync_shader_timer,
            shader_fps=self._sync_shader_timer,
            background_color=self._request_redraw,
            border_color=self._request_redraw,
            border_radius=self._request_redraw,
            border_image=self._request_redraw,
            border_image_border=self._request_redraw,
            tint=self._request_redraw,
            elevation=self._request_redraw,
            background_image=self._request_redraw,
            background_mode=self._request_redraw,
            hover_image=self._request_redraw,
            pressed_image=self._request_redraw,
            focused_image=self._request_redraw,
            selected_image=self._request_redraw,
            activated_image=self._request_redraw,
            disabled_image=self._request_redraw,
            opacity=self._request_redraw,
        )
        self._sync_border_padding()

    def _on_border_width_changed(self, *a) -> None:
        self._sync_border_padding()
        self._request_redraw()

    def _reset_before_refs(self) -> None:
        self._shadow_color = None
        self._shadow_rect = None
        self._shader_ctx = None
        self._sync_shader_timer()
        self._bg_color = None
        self._bg_rect = None
        self._state_color = None
        self._state_rect = None
        self._hover_color = None
        self._hover_rect = None
        self._shader_time: float = 0.0
        self._before_sig = None

    def _sync_shader_timer(self, *_args) -> None:
        ev = getattr(self, '_shader_clock_ev', None)
        if ev is not None:
            ev.cancel()
            self._shader_clock_ev = None
        if self._shader_ctx is not None and bool(self.shader_auto_play):
            interval = 1.0 / max(1.0, float(self.shader_fps))
            self._shader_clock_ev = Clock.schedule_interval(self.update_shader_time, interval)

    def update_shader_time(self, dt: float) -> bool:
        """Продвигает `u_time` для анимированного фонового шейдера виджета."""
        if self._shader_ctx is None:
            return False
        self._shader_time += max(0.0, float(dt))
        self._shader_ctx['u_time'] = self._shader_time
        self._shader_ctx.ask_update()
        return True

    def _reset_after_refs(self) -> None:
        self._border_color = None
        self._border_line = None
        self._border_rects = None
        self._border_stencil_rects = None
        self._after_sig = None

    def _sync_border_padding(self, *a) -> None:
        if not hasattr(self, 'padding'):
            return
        bw = _expand_four(self.border_width)  # (left, top, right, bottom)
        if not _any_nonzero(bw):
            return

        prop = self.property('padding', quiet=True)
        expected_len = getattr(prop, '_length', None)
        raw_pad = list(self.padding) if self.padding is not None else []

        if expected_len == 2 or len(raw_pad) == 2:
            px = float(raw_pad[0]) if raw_pad else 0.0
            py = float(raw_pad[1]) if len(raw_pad) > 1 else px
            new_pad = [
                max(px, bw[0], bw[2]),
                max(py, bw[1], bw[3]),
            ]
        else:
            pad = list(_expand_four(raw_pad))
            new_pad = [max(p, b) for p, b in zip(pad, bw)]

        if new_pad != raw_pad:
            self.padding = new_pad

    def _request_redraw(self, *a) -> None:
        if self._redraw_scheduled:
            return
        self._redraw_scheduled = True
        Clock.schedule_once(self._do_redraw, -1)

    def _redraw(self, *a) -> None:
        self._request_redraw()

    def _make_rect_instr(self, pos, size, is_rounded: bool, radius: list[float]):
        if is_rounded:
            return RoundedRectangle(pos=pos, size=size, radius=radius)
        return Rectangle(pos=pos, size=size)

    def _resolve_image_path(self, state: str) -> str:
        state_path = getattr(self, f'{state}_image', '') if state != 'normal' else ''
        return state_path or self.background_image or self.border_image or ''

    def _resolve_state_colors(self, state: str):
        state_rgba = None
        hover_rgba = None
        if state == 'normal':
            return state_rgba, hover_rgba

        palette = self._palette()
        contrast = self._contrast()
        overrides = getattr(self, '_user_overrides', ())
        baseline = getattr(self, '_style_baseline', ())

        if state in ('selected', 'activated', 'disabled'):
            base_key = 'disabled_bg' if state == 'disabled' else state
            prop_name = _STATE_LAYER_KEYS[state]
            override = getattr(self, prop_name, None)
            if prop_name in overrides or prop_name in baseline:
                state_rgba = tuple(override) if _has_color(override) else None
            elif _has_color(override):
                state_rgba = tuple(override)
            else:
                col = palette.get(base_key) or self._layer_color()
                alpha = contrast.get(base_key, 0.12)
                state_rgba = (col[0], col[1], col[2], alpha)

        if state != 'disabled' and getattr(self, 'hover', False):
            override = getattr(self, 'hover_color', None)
            if 'hover_color' in overrides or 'hover_color' in baseline:
                hover_rgba = tuple(override) if _has_color(override) else None
            elif _has_color(override):
                hover_rgba = tuple(override)
            else:
                col = palette.get('hover') or self._layer_color()
                alpha = contrast.get('hover', 0.08)
                hover_rgba = (col[0], col[1], col[2], alpha)

        return state_rgba, hover_rgba

    def _resolve_border_spec(self, state: str):
        bw = _expand_four(self.border_width)
        if not _any_nonzero(bw):
            return None, (0.0, 0.0, 0.0, 0.0)

        palette = self._palette()
        key = _STATE_BORDER_KEYS.get(state)
        override = getattr(self, key, None) if key else None

        if _has_color(override):
            col = override
        elif state in ('activated', 'selected'):
            col = palette.get('active_border', self.border_color)
        elif getattr(self, 'activated', False) and _has_color(getattr(self, 'activated_border_color', None)):
            col = self.activated_border_color
        elif getattr(self, 'selected', False) and _has_color(getattr(self, 'selected_border_color', None)):
            col = self.selected_border_color
        elif state == 'focused':
            col = palette.get('focus_border', self.border_color)
        elif state == 'disabled':
            col = palette.get('outline_variant', self.border_color)
        else:
            col = self.border_color

        if col is None or col[3] <= 0:
            return None, (0.0, 0.0, 0.0, 0.0)

        return tuple(col), bw


    # ------------------------------------------------------------------ #
    #  Core Redraw Pipeline (before = bg/states, after = border/ripple)
    # ------------------------------------------------------------------ #

    def _do_redraw(self, dt: float = 0.0) -> None:
        self._redraw_scheduled = False
        if type(self)._redraw is not CanvasDrawMixin._redraw:
            self._redraw()
            return
        if self.canvas is None:
            return

        op = max(0.0, min(1.0, float(self.opacity)))

        state = self._state_name()
        img_path = self._resolve_image_path(state)
        
        has_image = bool(img_path)
        shader_name = str(getattr(self, 'background_shader', '') or '').strip()
        has_shader = (not has_image) and bool(shader_name) and (op > 0)
        has_shadow = (not has_image) and (self.elevation > 0) and (state != 'disabled') and (op > 0)
        bg = self.background_color
        has_bg = (not has_image) and (not has_shader) and (bg is not None and bg[3] > 0) and (op > 0)

        state_rgba, hover_rgba = self._resolve_state_colors(state)
        if state == 'disabled':
            if has_bg and state_rgba is not None:
                bg = state_rgba
            state_rgba = None

        border_rgba, bw = self._resolve_border_spec(state)  # bw = (l, t, r, b)

        if has_bg and bg is not None:
            bg = (bg[0], bg[1], bg[2], bg[3] * op)
        if state_rgba is not None:
            state_rgba = (state_rgba[0], state_rgba[1], state_rgba[2], state_rgba[3] * op)
        if hover_rgba is not None:
            hover_rgba = (hover_rgba[0], hover_rgba[1], hover_rgba[2], hover_rgba[3] * op)
        if border_rgba is not None:
            border_rgba = (border_rgba[0], border_rgba[1], border_rgba[2], border_rgba[3] * op)

        is_rounded = _any_nonzero(self.border_radius)
        radius = list(_expand_four(self.border_radius)) if is_rounded else []
        has_custom_extra = type(self)._draw_extra is not CanvasDrawMixin._draw_extra

        before_sig = (
            has_image,
            shader_name,
            has_shadow,
            has_bg,
            state_rgba is not None,
            hover_rgba is not None,
            is_rounded,
            tuple(radius),
            has_custom_extra,
            round(op, 3),
        )

        if (
            not has_image
            and not has_shader
            and not has_custom_extra
            and self._before_sig == before_sig
        ):
            self._update_before_in_place(
                bg_rgba=tuple(bg) if has_bg else None,
                state_rgba=state_rgba,
                hover_rgba=hover_rgba,
            )
        else:
            self._rebuild_before_canvas(
                sig=before_sig,
                has_image=has_image,
                shader_name=shader_name,
                has_shadow=has_shadow,
                bg_rgba=tuple(bg) if (has_bg or has_shader) else None,
                state_rgba=state_rgba,
                hover_rgba=hover_rgba,
                is_rounded=is_rounded,
                radius=radius,
            )

        self._redraw_after_canvas(
            border_rgba=border_rgba,
            bw=bw,
            is_rounded=is_rounded,
            radius=radius,
        )


    def _compute_side_rects(self, bw: tuple[float, float, float, float]) -> dict[str, tuple]:
        l_w, t_w, r_w, b_w = bw
        x, y, w, h = float(self.x), float(self.y), float(self.width), float(self.height)
        rects = {}
        if l_w > 0:
            rects['left'] = ((x, y), (min(l_w, w), h))
        if r_w > 0:
            rects['right'] = ((max(x, x + w - r_w), y), (min(r_w, w), h))
        if t_w > 0:
            rects['top'] = ((x, max(y, y + h - t_w)), (w, min(t_w, h)))
        if b_w > 0:
            rects['bottom'] = ((x, y), (w, min(b_w, h)))
        return rects

    def _update_before_in_place(self, bg_rgba, state_rgba, hover_rgba) -> None:
        p = tuple(self.pos)
        s = tuple(self.size)

        if self._shadow_rect is not None:
            self._shadow_rect.pos = (self.x, self.y - self.elevation)
            self._shadow_rect.size = s

        if self._bg_color is not None and bg_rgba is not None:
            self._bg_color.rgba = bg_rgba
            is_rounded = _any_nonzero(self.border_radius)
            radius = list(_expand_four(self.border_radius)) if is_rounded else []
            bg_pos, bg_size, bg_radius = self._inset_bg_box(is_rounded, radius)
            self._bg_rect.pos = bg_pos
            self._bg_rect.size = bg_size
            if is_rounded and hasattr(self._bg_rect, 'radius'):
                self._bg_rect.radius = bg_radius

        if self._state_color is not None and state_rgba is not None:
            self._state_color.rgba = state_rgba
            self._state_rect.pos = p
            self._state_rect.size = s

        if self._hover_color is not None and hover_rgba is not None:
            self._hover_color.rgba = hover_rgba
            self._hover_rect.pos = p
            self._hover_rect.size = s

        if self._shader_ctx is not None:
            self._shader_ctx['u_resolution'] = (float(self.width or 1), float(self.height or 1))


    def _draw_shader_bg(
        self,
        shader_name: str,
        bg_rgba: tuple[float, float, float, float],
        bg_pos: tuple[float, float],
        bg_size: tuple[float, float],
        is_rounded: bool,
        bg_radius: list[float],
    ) -> bool:
        try:
            shader = AssetManager.default().load_shader(shader_name)
        except Exception:
            return False

        ctx = RenderContext(
            use_parent_projection=True,
            use_parent_modelview=True,
            vs=shader.vertex_source,
            fs=shader.fragment_source,
        )
        if not ctx.shader.success:
            return False

        with ctx:
            self._bg_color = Color(*bg_rgba)
            self._bg_rect = self._make_rect_instr(bg_pos, bg_size, is_rounded, bg_radius)

        for k, v in shader.uniforms.items():
            ctx[k] = v
        ctx['u_time'] = self._shader_time
        ctx['u_resolution'] = (float(self.width or 1), float(self.height or 1))

        self._shader_ctx = ctx
        self._draw_before_group.add(ctx)
        self._sync_shader_timer()
        return True


    def _rebuild_before_canvas(
        self,
        sig,
        has_image: bool,
        shader_name: str,
        has_shadow: bool,
        bg_rgba,
        state_rgba,
        hover_rgba,
        is_rounded: bool,
        radius: list[float],
    ) -> None:
        self._reset_before_refs()
        self._draw_before_group.clear()

        p = tuple(self.pos)
        s = tuple(self.size)
        bg_pos, bg_size, bg_radius = self._inset_bg_box(is_rounded, radius)

        with self._draw_before_group:
            drew_img = self._draw_image() if has_image else False
            if not drew_img:
                if has_shadow:
                    self._shadow_color = Color(0, 0, 0, 0.15)
                    self._shadow_rect = self._make_rect_instr(
                        (self.x, self.y - self.elevation), s, is_rounded, radius
                    )
                drew_shader = False
                if shader_name:
                    tint_col = bg_rgba if (bg_rgba is not None and bg_rgba[3] > 0) else (1.0, 1.0, 1.0, float(self.opacity))
                    drew_shader = self._draw_shader_bg(
                        shader_name, tint_col, bg_pos, bg_size, is_rounded, bg_radius
                    )
                if not drew_shader and bg_rgba is not None and bg_rgba[3] > 0:
                    self._bg_color = Color(*bg_rgba)
                    self._bg_rect = self._make_rect_instr(bg_pos, bg_size, is_rounded, bg_radius)

            if state_rgba is not None:
                self._state_color = Color(*state_rgba)
                self._state_rect = self._make_rect_instr(p, s, is_rounded, radius)

            if hover_rgba is not None:
                self._hover_color = Color(*hover_rgba)
                self._hover_rect = self._make_rect_instr(p, s, is_rounded, radius)

            self._draw_extra()

        if not has_image:
            self._before_sig = sig
            
    def _update_after_in_place(
        self,
        border_rgba,
        bw: tuple[float, float, float, float],
        is_uniform_border: bool,
        is_rounded: bool,
        radius: list[float],
    ) -> None:
        if self._border_color is None or border_rgba is None:
            return

        p = tuple(self.pos)
        s = tuple(self.size)
        self._border_color.rgba = border_rgba

        if is_uniform_border and self._border_line is not None:
            w_px = bw[0]
            half = w_px / 2.0
            self._border_line.width = w_px
            bx = self.x + half
            by = self.y + half
            b_width = max(0.0, self.width - w_px)
            b_height = max(0.0, self.height - w_px)
            if is_rounded:
                tl, tr, br, bl = [max(0.0, r - half) for r in radius]
                self._border_line.rounded_rectangle = [
                    bx, by, b_width, b_height, tl, tr, br, bl
                ]
            else:
                self._border_line.rectangle = [bx, by, b_width, b_height]
        elif self._border_rects:
            if self._border_stencil_rects:
                for sr in self._border_stencil_rects:
                    sr.pos = p
                    sr.size = s
            side_boxes = self._compute_side_rects(bw)
            for side, rect_instr in self._border_rects.items():
                if side in side_boxes:
                    rect_instr.pos, rect_instr.size = side_boxes[side]

    def _rebuild_after_canvas(
        self,
        sig,
        border_rgba,
        bw: tuple[float, float, float, float],
        is_uniform_border: bool,
        is_rounded: bool,
        radius: list[float],
        has_after_extra: bool,
    ) -> None:
        self._reset_after_refs()
        self._draw_after_group.clear()

        p = tuple(self.pos)
        s = tuple(self.size)

        with self._draw_after_group:
            if border_rgba is not None and _any_nonzero(bw):
                if is_uniform_border:
                    w_px = bw[0]
                    half = w_px / 2.0
                    bx = self.x + half
                    by = self.y + half
                    b_width = max(0.0, self.width - w_px)
                    b_height = max(0.0, self.height - w_px)
                    self._border_color = Color(*border_rgba)
                    if is_rounded:
                        tl, tr, br, bl = [max(0.0, r - half) for r in radius]
                        self._border_line = Line(
                            rounded_rectangle=[bx, by, b_width, b_height, tl, tr, br, bl],
                            width=w_px,
                        )
                    else:
                        self._border_line = Line(
                            rectangle=[bx, by, b_width, b_height],
                            width=w_px,
                            cap='square',
                            joint='miter',
                        )
                else:
                    self._border_rects = {}
                    side_boxes = self._compute_side_rects(bw)
                    if is_rounded:
                        StencilPush()
                        sr1 = RoundedRectangle(pos=p, size=s, radius=radius)
                        StencilUse()
                        self._border_color = Color(*border_rgba)
                        for side, (sp, ss) in side_boxes.items():
                            self._border_rects[side] = Rectangle(pos=sp, size=ss)
                        StencilUnUse()
                        sr2 = RoundedRectangle(pos=p, size=s, radius=radius)
                        StencilPop()
                        self._border_stencil_rects = (sr1, sr2)
                    else:
                        self._border_color = Color(*border_rgba)
                        for side, (sp, ss) in side_boxes.items():
                            self._border_rects[side] = Rectangle(pos=sp, size=ss)

            if has_after_extra:
                self._draw_after_extra()

        self._after_sig = sig

    def _redraw_after_canvas(
        self,
        border_rgba=None,
        bw: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
        is_rounded: bool = False,
        radius: list[float] | None = None,
    ) -> None:
        radius = radius or []
        has_after_extra = type(self)._draw_after_extra is not CanvasDrawMixin._draw_after_extra
        has_border = border_rgba is not None and _any_nonzero(bw)
        is_uniform_border = has_border and (bw[0] == bw[1] == bw[2] == bw[3])
        active_sides = tuple(w > 0 for w in bw) if has_border else (False, False, False, False)

        after_sig = (
            has_border,
            is_uniform_border,
            active_sides,
            is_rounded,
            tuple(radius),
            has_after_extra,
            round(self.opacity, 3),
        )

        if not has_after_extra and self._after_sig == after_sig:
            self._update_after_in_place(
                border_rgba=border_rgba,
                bw=bw,
                is_uniform_border=is_uniform_border,
                is_rounded=is_rounded,
                radius=radius,
            )
        else:
            self._rebuild_after_canvas(
                sig=after_sig,
                border_rgba=border_rgba,
                bw=bw,
                is_uniform_border=is_uniform_border,
                is_rounded=is_rounded,
                radius=radius,
                has_after_extra=has_after_extra,
            )

        has_ripple = getattr(self, '_ripple_alpha', 0) > 0 and getattr(self, '_ripple_radius', 0) > 0
        self._ripple_group.clear()
        if has_ripple:
            self._draw_ripple()

    def _draw_extra(self):
        pass

    def _draw_after_extra(self):
        pass

    def _draw_image(self) -> bool:
        state = self._state_name()
        path = self._resolve_image_path(state)
        if not path:
            return False

        if self.background_mode == '9patch' or path.endswith(('.9.png', '.9.jpg')):
            BorderImage(
                source=path,
                pos=self.pos,
                size=self.size,
                border=self.border_image_border,
            )
            return True

        try:
            tex = _resolve_widget_texture(path)
        except Exception:
            return False

        mode = self.background_mode or 'stretch'
        Color(1, 1, 1, 1)
        if mode == 'repeat':
            tex.wrap = 'repeat'
            tex.uvpos = (0, 0)
            tex.uvsize = (self.width / tex.width, self.height / tex.height)
            Rectangle(texture=tex, pos=self.pos, size=self.size)
        elif mode == 'tile':
            tex.wrap = 'repeat'
            tex.uvpos = (0, 0)
            tex.uvsize = (self.width / 64, self.height / 64)
            Rectangle(texture=tex, pos=self.pos, size=self.size)
        elif mode == 'center':
            w, h = tex.size
            Rectangle(
                texture=tex,
                pos=(self.x + (self.width - w) / 2, self.y + (self.height - h) / 2),
                size=(w, h),
            )
        elif mode == 'fit':
            tw, th = tex.size
            scale = min(self.width / tw, self.height / th)
            w, h = tw * scale, th * scale
            Rectangle(
                texture=tex,
                pos=(self.x + (self.width - w) / 2, self.y + (self.height - h) / 2),
                size=(w, h),
            )
        else:
            Rectangle(texture=tex, pos=self.pos, size=self.size)
        return True

    def _draw_ripple(self):
        if self._ripple_alpha <= 0 or self._ripple_radius <= 0:
            return

        c = self._layer_color()
        ellipse_pos = (
            self.x + self._ripple_x - self._ripple_radius,
            self.y + self._ripple_y - self._ripple_radius,
        )
        ellipse_size = (self._ripple_radius * 2, self._ripple_radius * 2)
        is_rounded = _any_nonzero(self.border_radius)
        radius = list(_expand_four(self.border_radius)) if is_rounded else []

        with self._ripple_group:
            StencilPush()
            if is_rounded:
                RoundedRectangle(pos=self.pos, size=self.size, radius=radius)
            else:
                Rectangle(pos=self.pos, size=self.size)
            StencilUse()
            Color(c[0], c[1], c[2], self._ripple_alpha)
            Ellipse(pos=ellipse_pos, size=ellipse_size)
            StencilUnUse()
            if is_rounded:
                RoundedRectangle(pos=self.pos, size=self.size, radius=radius)
            else:
                Rectangle(pos=self.pos, size=self.size)
            StencilPop()


    def _inset_bg_box(self, is_rounded: bool, radius: list[float]):
        bw = _expand_four(self.border_width)
        if is_rounded and _any_nonzero(bw) and (bw[0] == bw[1] == bw[2] == bw[3]):
            inset = bw[0]
            pos = (self.x + inset, self.y + inset)
            size = (max(0.0, self.width - inset * 2.0), max(0.0, self.height - inset * 2.0))
            inner_r = [max(0.0, r - inset) for r in radius]
            return pos, size, inner_r
        return tuple(self.pos), tuple(self.size), radius

    #----------------------------------------------------------
    @classmethod
    def _tick_all_shaders(cls, dt: float) -> None:
        if not cls._active_shader_widgets:
            if cls._shared_shader_clock_ev is not None:
                cls._shared_shader_clock_ev.cancel()
                cls._shared_shader_clock_ev = None
            return
        for widget in list(cls._active_shader_widgets):
            widget.update_shader_time(dt)

    def _is_shader_visible(self) -> bool:
        return (
            self._shader_ctx is not None
            and bool(self.shader_auto_play)
            and self.get_root_window() is not None
            and float(getattr(self, 'opacity', 1.0)) > 0.0
        )

    def _sync_shader_timer(self, *_args) -> None:
        cls = CanvasDrawMixin
        if self._is_shader_visible():
            cls._active_shader_widgets.add(self)
            if cls._shared_shader_clock_ev is None:
                interval = 1.0 / max(1.0, float(self.shader_fps))
                cls._shared_shader_clock_ev = Clock.schedule_interval(cls._tick_all_shaders, interval)
        else:
            cls._active_shader_widgets.discard(self)
            if not cls._active_shader_widgets and cls._shared_shader_clock_ev is not None:
                cls._shared_shader_clock_ev.cancel()
                cls._shared_shader_clock_ev = None

    def on_parent(self, instance, parent) -> None:
        super_on_parent = getattr(super(), 'on_parent', None)
        if callable(super_on_parent):
            super_on_parent(instance, parent)
        self._sync_shader_timer()