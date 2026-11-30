from __future__ import annotations

from kivy.core.window import Window
from kivy.properties import BooleanProperty, ObjectProperty
from kivy.clock import Clock
from asset_kit.screen_metrics import is_unit_tuple, resolve_metric

#TODO ->ResponsiveLayoutMixin
class AutoSizeMixin:
    """
    Content-driven sizing on X/Y plus ergonomic layout shortcuts:
      - `size_x` / `size_y`: 160 (dp) | '160dp' | '160px' | '50%' | '25vw' | 'auto' | 'fill' | 'stretch'
          Note: 'fill' / 'stretch' set `size_hint = 1.0` (proportional weight in BoxLayout).
          Explicit `size_x` / `size_y` always take precedence over `auto_size`.
      - `pos_x`  / `pos_y` : 16 (dp)  | '16dp'  | '16px'  | '50%' | '25vw' | 'center'
          Note: effective inside free-positioning parents (FloatLayout, RelativeLayout, Window);
          BoxLayout / GridLayout override child `x` / `y` during layout pass.
    """

    auto_size_x = BooleanProperty(False)
    auto_size_y = BooleanProperty(False)
    auto_size = BooleanProperty(False)

    size_x = ObjectProperty(None, allownone=True)
    size_y = ObjectProperty(None, allownone=True)
    pos_x = ObjectProperty(None, allownone=True)
    pos_y = ObjectProperty(None, allownone=True)

    min_size_x = ObjectProperty(None, allownone=True)
    min_size_y = ObjectProperty(None, allownone=True)
    max_size_x = ObjectProperty(None, allownone=True)
    max_size_y = ObjectProperty(None, allownone=True)

    _auto_size_ready = False
    _content_bound = False
    _viewport_bound = False
    _uses_viewport = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        Clock.schedule_once(self._deferred_activate_auto_size, 0)

        self.bind(
            min_size_x=lambda *_: self._update_size(),
            min_size_y=lambda *_: self._update_size(),
            max_size_x=lambda *_: self._update_size(),
            max_size_y=lambda *_: self._update_size(),
    )

    def _deferred_activate_auto_size(self, _dt: float) -> None:
        if not self._auto_size_ready:
            self.activate_auto_size()


    def activate_auto_size(self):
        """Mark children as ready, apply size_x/pos_x shortcuts, and measure."""
        if self._auto_size_ready:
            return
        self._auto_size_ready = True
        self._apply_layout_shortcuts()
        self._sync_content_binding()
        self._update_size()

    # ------------------------------------------------------------------ #
    #  Public hooks: auto_size (Boolean)
    # ------------------------------------------------------------------ #

    def _is_size_axis_locked_by_shortcut(self, axis: str) -> bool:
        val = self.size_x if axis == 'x' else self.size_y
        if val is None:
            return False
        return not (isinstance(val, str) and val.strip().lower() == 'auto')

    def on_auto_size(self, instance, value):
        if value:
            if not self._is_size_axis_locked_by_shortcut('x'):
                self.auto_size_x = True
            if not self._is_size_axis_locked_by_shortcut('y'):
                self.auto_size_y = True
        else:
            self.auto_size_x = False
            self.auto_size_y = False

    def on_auto_size_x(self, instance, value):
        if value and self._is_size_axis_locked_by_shortcut('x'):
            self.auto_size_x = False
            return
        self._sync_content_binding()
        self._update_size()

    def on_auto_size_y(self, instance, value):
        if value and self._is_size_axis_locked_by_shortcut('y'):
            self.auto_size_y = False
            return
        self._sync_content_binding()
        self._update_size()

    # ------------------------------------------------------------------ #
    #  Public hooks: size_x / size_y / pos_x / pos_y
    # ------------------------------------------------------------------ #

    def on_size_x(self, instance, value):
        self._apply_size_axis('x', value)

    def on_size_y(self, instance, value):
        self._apply_size_axis('y', value)

    def on_pos_x(self, instance, value):
        self._apply_pos_axis('x', value)

    def on_pos_y(self, instance, value):
        self._apply_pos_axis('y', value)

    def _apply_layout_shortcuts(self):
        if self.size_x is not None:
            self._apply_size_axis('x', self.size_x)
        if self.size_y is not None:
            self._apply_size_axis('y', self.size_y)
        if self.pos_x is not None:
            self._apply_pos_axis('x', self.pos_x)
        if self.pos_y is not None:
            self._apply_pos_axis('y', self.pos_y)

    def _apply_size_axis(self, axis: str, raw_value):
        if raw_value is None:
            self._refresh_viewport_flag()
            return

        sh_prop = 'size_hint_x' if axis == 'x' else 'size_hint_y'
        dim_prop = 'width' if axis == 'x' else 'height'
        auto_prop = 'auto_size_x' if axis == 'x' else 'auto_size_y'

        if isinstance(raw_value, str):
            token = raw_value.strip().lower()
            if token == 'auto':
                setattr(self, sh_prop, None)
                setattr(self, auto_prop, True)
                self._refresh_viewport_flag()
                return
            if token in ('fill', 'stretch'):
                setattr(self, auto_prop, False)
                setattr(self, sh_prop, 1.0)
                self._refresh_viewport_flag()
                return

        resolved = resolve_metric(raw_value, default_unit='dp')

        if is_unit_tuple(resolved):
            num, unit = resolved
            u = unit.lower()
            if u == '%':
                setattr(self, auto_prop, False)
                setattr(self, sh_prop, float(num) / 100.0)
                self._refresh_viewport_flag()
                return
            if u in ('vw', 'vh'):
                self._uses_viewport = True
                self._ensure_viewport_binding()
                base = Window.width if u == 'vw' else Window.height
                setattr(self, auto_prop, False)
                setattr(self, sh_prop, None)
                setattr(self, dim_prop, float(base) * (float(num) / 100.0))
                return

        if isinstance(resolved, (int, float)) and not isinstance(resolved, bool):
            setattr(self, auto_prop, False)
            setattr(self, sh_prop, None)
            setattr(self, dim_prop, float(resolved))
            self._refresh_viewport_flag()

    def _apply_pos_axis(self, axis: str, raw_value):
        if raw_value is None:
            self._refresh_viewport_flag()
            return

        center_key = 'center_x' if axis == 'x' else 'center_y'
        hint = dict(getattr(self, 'pos_hint', None) or {})

        if isinstance(raw_value, str) and raw_value.strip().lower() == 'center':
            hint.pop(axis, None)
            hint[center_key] = 0.5
            self.pos_hint = hint
            self._refresh_viewport_flag()
            return

        resolved = resolve_metric(raw_value, default_unit='dp')

        if is_unit_tuple(resolved):
            num, unit = resolved
            u = unit.lower()
            if u == '%':
                hint.pop(center_key, None)
                hint[axis] = float(num) / 100.0
                self.pos_hint = hint
                self._refresh_viewport_flag()
                return
            if u in ('vw', 'vh'):
                self._uses_viewport = True
                self._ensure_viewport_binding()
                hint.pop(axis, None)
                hint.pop(center_key, None)
                self.pos_hint = hint
                base = Window.width if u == 'vw' else Window.height
                setattr(self, axis, float(base) * (float(num) / 100.0))
                return

        if isinstance(resolved, (int, float)) and not isinstance(resolved, bool):
            hint.pop(axis, None)
            hint.pop(center_key, None)
            self.pos_hint = hint
            setattr(self, axis, float(resolved))
            self._refresh_viewport_flag()

    def _refresh_viewport_flag(self):
        for val in (self.size_x, self.size_y, self.pos_x, self.pos_y):
            if val is None:
                continue
            res = resolve_metric(val)
            if is_unit_tuple(res) and res[1].lower() in ('vw', 'vh'):
                self._uses_viewport = True
                return
        self._uses_viewport = False
        if self._viewport_bound:
            Window.unbind(size=self._on_viewport_resize)
            self._viewport_bound = False

    def _ensure_viewport_binding(self):
        if not self._viewport_bound and self.parent is not None:
            Window.bind(size=self._on_viewport_resize)
            self._viewport_bound = True

    def _on_viewport_resize(self, *a):
        if not self._uses_viewport:
            return
        for axis, val in (('x', self.size_x), ('y', self.size_y)):
            res = resolve_metric(val)
            if is_unit_tuple(res) and res[1].lower() in ('vw', 'vh'):
                self._apply_size_axis(axis, val)
        for axis, val in (('x', self.pos_x), ('y', self.pos_y)):
            res = resolve_metric(val)
            if is_unit_tuple(res) and res[1].lower() in ('vw', 'vh'):
                self._apply_pos_axis(axis, val)

    def on_parent(self, instance, parent):
        try:
            if parent is None:
                if self._viewport_bound:
                    Window.unbind(size=self._on_viewport_resize)
                    self._viewport_bound = False
            elif self._uses_viewport:
                self._ensure_viewport_binding()
                self._on_viewport_resize()
        finally:
            super_on_parent = getattr(super(), 'on_parent', None)
            if callable(super_on_parent):
                super_on_parent(instance, parent)

    # ------------------------------------------------------------------ #
    #  Content binding (managed by subclass via _bind_content)
    # ------------------------------------------------------------------ #

    def _wants_auto_size(self) -> bool:
        return bool(self.auto_size_x or self.auto_size_y)

    def _sync_content_binding(self):
        """(Un)subscribe to content signals based on auto_size flags."""
        if not self._auto_size_ready:
            return
        want = self._wants_auto_size()
        if want and not self._content_bound:
            self._subscribe_content()
            self._content_bound = True
        elif not want and self._content_bound:
            self._unsubscribe_content()
            self._content_bound = False


    def _update_size(self, *a):
        if not self._auto_size_ready:
            return
        want_x = self.auto_size_x and self.size_hint_x is None
        want_y = self.auto_size_y and self.size_hint_y is None

        if not want_x and not want_y:
            return
        cw, ch = self._measure_content()

        w = self._clamp_axis(cw, 'x') if want_x else self.width
        h = self._clamp_axis(ch, 'y') if want_y else self.height
        if (w, h) != (self.width, self.height):
            self.size = (w, h)

    def _clamp_axis(self, value: float, axis: str) -> float:
        """Apply min/max bounds (resolve_metric) to a measured dimension."""
        min_raw = self.min_size_x if axis == 'x' else self.min_size_y
        max_raw = self.max_size_x if axis == 'x' else self.max_size_y

        if min_raw is not None:
            resolved = resolve_metric(min_raw, default_unit='dp')
            if isinstance(resolved, (int, float)) and not isinstance(resolved, bool):
                value = max(value, float(resolved))

        if max_raw is not None:
            resolved = resolve_metric(max_raw, default_unit='dp')
            if isinstance(resolved, (int, float)) and not isinstance(resolved, bool):
                value = min(value, float(resolved))

        return value

    def _bind_content(self):
        """Register content binding (activated later via activate_auto_size)."""
        self._sync_content_binding()

    # ------------------------------------------------------------------ #
    #  Subclass contract (default: Label-like texture_size)
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        if hasattr(self, 'texture_size'):
            return self.texture_size
        return (0, 0)

    def _subscribe_content(self):
        """Override in subclass: subscribe to content signals."""
        if hasattr(self, 'texture_size'):
            self.bind(texture_size=self._update_size)

    def _unsubscribe_content(self):
        """Override in subclass: unsubscribe from content signals."""
        if hasattr(self, 'texture_size'):
            self.unbind(texture_size=self._update_size)
