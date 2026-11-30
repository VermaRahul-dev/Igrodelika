from __future__ import annotations

from kivy.animation import Animation
from kivy.core.window import Window
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty

_STATE_CONTENT_ROLE = {
    'pressed':   'on_pressed',
    'hover':     'on_hover',
    'focused':   'on_focused',
    'selected':  'on_selected',
    'activated': 'on_activated',
    'disabled':  'on_disabled',
}

_STATE_CONTENT_KEYS = {
    'pressed':   'content_pressed_color',
    'hover':     'content_hover_color',
    'focused':   'content_focused_color',
    'selected':  'content_selected_color',
    'activated': 'content_activated_color',
    'disabled':  'content_disabled_color',
}


def _has_color(value) -> bool:
    return value is not None and value[-1] > 0


class StateInteractionMixin:
    """M3 interaction states, disabled inheritance, hover tracking, ripple, and state content colors."""

    # --- states ---
    selected = BooleanProperty(False)
    activated = BooleanProperty(False)
    hover = BooleanProperty(False)
    track_hover = BooleanProperty(False)

    # --- ripple ---
    allow_ripple = BooleanProperty(False)
    _ripple_x = NumericProperty(0.0)
    _ripple_y = NumericProperty(0.0)
    _ripple_radius = NumericProperty(0.0)
    _ripple_alpha = NumericProperty(0.0)

    # --- state layer colours (None = theme palette) ---
    pressed_color     = ColorProperty(None, allownone=True)
    hover_color       = ColorProperty(None, allownone=True)
    focused_color     = ColorProperty(None, allownone=True)
    selected_color    = ColorProperty(None, allownone=True)
    activated_color   = ColorProperty(None, allownone=True)
    disabled_bg_color = ColorProperty(None, allownone=True)

    # --- state content colours (None = theme palette / self.color) ---
    content_pressed_color   = ColorProperty(None, allownone=True)
    content_hover_color     = ColorProperty(None, allownone=True)
    content_focused_color   = ColorProperty(None, allownone=True)
    content_selected_color  = ColorProperty(None, allownone=True)
    content_activated_color = ColorProperty(None, allownone=True)
    content_disabled_color  = ColorProperty(None, allownone=True)

    # --- state border colours (None = theme palette / border_color) ---
    pressed_border_color   = ColorProperty(None, allownone=True)
    hover_border_color     = ColorProperty(None, allownone=True)
    focused_border_color   = ColorProperty(None, allownone=True)
    selected_border_color  = ColorProperty(None, allownone=True)
    activated_border_color = ColorProperty(None, allownone=True)
    disabled_border_color  = ColorProperty(None, allownone=True)

    _hover_bound = False
    _disabled_cache = None
    _base_content_color = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        for name in (
            'pressed_color', 'hover_color', 'focused_color',
            'selected_color', 'activated_color', 'disabled_bg_color',
            'content_pressed_color', 'content_hover_color',
            'content_focused_color', 'content_selected_color',
            'content_activated_color', 'content_disabled_color',
            'pressed_border_color', 'hover_border_color',
            'focused_border_color', 'selected_border_color',
            'activated_border_color', 'disabled_border_color',
        ):
            self.bind(**{name: lambda *a: self._on_state_color_changed()})

        self.bind(
            track_hover=self._on_track_hover_changed,
            disabled=self._on_disabled_changed_for_hover,
            _ripple_radius=lambda *a: self._redraw(),
            _ripple_alpha=lambda *a: self._redraw(),
        )
        self._bind_hover()

        if hasattr(self, 'state'):
            self.bind(state=self._on_visual_state_changed)

    def _on_visual_state_changed(self, *a):
        self._redraw()
        self._apply_content_color()

    def _on_state_color_changed(self):
        """Redraw + re-color content (if the subclass has any)."""
        self._redraw()
        apply = getattr(self, '_apply_content_color', None)
        if callable(apply):
            apply()

    def on_selected(self, *a):  self._on_visual_state_changed()
    def on_activated(self, *a): self._on_visual_state_changed()
    def on_hover(self, *a):     self._on_visual_state_changed()

    def on_opacity(self, *a):
        if self.opacity <= 0.01 and self.hover:
            self.hover = False

    # ------------------------------------------------------------------ #
    #  Disabled & visibility inheritance
    # ------------------------------------------------------------------ #

    def _is_disabled(self) -> bool:
        cached = getattr(self, '_disabled_cache', None)
        if cached is not None:
            return cached
        value = self._compute_disabled()
        self._disabled_cache = value
        return value

    def _compute_disabled(self) -> bool:
        if getattr(self, 'disabled', False):
            return True
        node = self.parent
        while node is not None:
            if getattr(node, 'disabled', False):
                return True
            parent = getattr(node, 'parent', None)
            if parent is node:
                break
            node = parent
        return False

    def _is_effectively_hidden(self) -> bool:
        node = self
        while node is not None:
            if getattr(node, 'opacity', 1.0) <= 0.01:
                return True
            parent = getattr(node, 'parent', None)
            if parent is node:
                break
            node = parent
        return False

    def _invalidate_disabled_cache_tree(self):
        self._disabled_cache = None
        if hasattr(self, '_on_visual_state_changed'):
            self._on_visual_state_changed()
        for child in getattr(self, 'children', ()):
            inv = getattr(child, '_invalidate_disabled_cache_tree', None)
            if callable(inv):
                inv()

    def on_disabled(self, *a):
        self._invalidate_disabled_cache_tree()
        self._on_visual_state_changed()

    # ------------------------------------------------------------------ #
    #  Ripple
    # ------------------------------------------------------------------ #

    def _start_ripple_animation(self, touch):
        if not self.allow_ripple or self._is_disabled():
            return
        lx, ly = self.to_widget(*touch.pos)
        rx = max(0.0, min(float(self.width), lx - float(self.x)))
        ry = max(0.0, min(float(self.height), ly - float(self.y)))

        self._ripple_x = rx
        self._ripple_y = ry
        self._ripple_radius = 0.0
        self._ripple_alpha = 0.24

        # Расстояние до самого дальнего угла от точки нажатия
        dx = max(rx, float(self.width) - rx)
        dy = max(ry, float(self.height) - ry)
        max_r = (dx ** 2 + dy ** 2) ** 0.5

        Animation.cancel_all(self, '_ripple_radius', '_ripple_alpha')
        Animation(
            _ripple_radius=max_r,
            _ripple_alpha=0.0,
            duration=0.45,
            t='out_cubic',
        ).start(self)

    # ------------------------------------------------------------------ #
    #  Hover tracking & popup occlusion
    # ------------------------------------------------------------------ #

    def _bind_hover(self):
        if self._hover_bound or not self.track_hover:
            return
        if self.get_root_window() is not None or self.parent is not None:
            Window.bind(mouse_pos=self._on_mouse_pos)
            self._hover_bound = True

    def _unbind_hover(self):
        if self._hover_bound:
            Window.unbind(mouse_pos=self._on_mouse_pos)
            self._hover_bound = False

    def _on_track_hover_changed(self, instance, value):
        if value:
            self._bind_hover()
        else:
            self._unbind_hover()
            if self.hover:
                self.hover = False

    def _on_disabled_changed_for_hover(self, instance, value):
        self._disabled_cache = None
        if value and self.hover:
            self.hover = False

    def on_parent(self, instance, parent):
        try:
            if parent is None:
                self._unbind_hover()
                if self.hover:
                    self.hover = False
            elif self.track_hover:
                self._bind_hover()
        finally:
            super_on_parent = getattr(super(), 'on_parent', None)
            if callable(super_on_parent):
                super_on_parent(instance, parent)

    def _is_occluded_by_popup(self, mx: float, my: float) -> bool:
        """True if an upper Window overlay (menu/modal/dropdown) covers (mx, my)."""
        win = self.get_root_window()
        if win is None:
            return False

        # Собираем цепочку предков текущего виджета до Window
        ancestors = set()
        node = self
        while node is not None:
            ancestors.add(node)
            parent = getattr(node, 'parent', None)
            if parent is node:
                break
            node = parent

        # В Kivy Window.children[0] — самый верхний слой
        for top_child in win.children:
            if top_child in ancestors:
                break
            if getattr(top_child, 'opacity', 1.0) <= 0.01:
                continue
            if top_child.collide_point(mx, my):
                return True
        return False

    def _on_mouse_pos(self, window, pos):
        if (
            not self.track_hover
            or self.get_root_window() is None
            or self._is_effectively_hidden()
            or self._is_disabled()
        ):
            if self.hover:
                self.hover = False
            return

        mx, my = pos
        x0, y0 = self.to_window(self.x, self.y)
        x1, y1 = self.to_window(self.x + self.width, self.y + self.height)
        inside = (x0 <= mx <= x1 and y0 <= my <= y1) and not self._is_occluded_by_popup(mx, my)
        if inside != self.hover:
            self.hover = inside

    # ------------------------------------------------------------------ #
    #  State resolution & content colour
    # ------------------------------------------------------------------ #

    def _state_name(self) -> str:
        if getattr(self, 'state', None) == 'down':
            return 'pressed'
        if self._is_disabled():
            return 'disabled'
        if getattr(self, 'focus', False):
            return 'focused'
        if getattr(self, 'selected', False):
            return 'selected'
        if getattr(self, 'hover', False):
            return 'hover'
        if getattr(self, 'activated', False):
            return 'activated'
        return 'normal'

    def _state_content_color(self):
        state = self._state_name()
        role = _STATE_CONTENT_ROLE.get(state)
        base_color = (
            self._base_content_color
            if self._base_content_color is not None
            else getattr(self, 'color', [1, 1, 1, 1])
        )

        if role is not None:
            key = _STATE_CONTENT_KEYS[state]
            override = getattr(self, key, None)
            if _has_color(override):
                return override

        if state in ('hover', 'pressed', 'focused'):
            if getattr(self, 'activated', False) and _has_color(self.content_activated_color):
                return self.content_activated_color
            if getattr(self, 'selected', False) and _has_color(self.content_selected_color):
                return self.content_selected_color

        palette = self._palette() or {}
        if role is not None:
            c = palette.get(role)
            if c is not None and c[3] > 0:
                return c

        if state == 'disabled':
            base = palette.get('on_surface')
            if base is not None:
                return (base[0], base[1], base[2], 0.38)
            return (base_color[0], base_color[1], base_color[2], 0.38)

        return base_color
    
    def _apply_content_color(self):
        """Apply state-aware color to self.color without losing the base/user color."""
        color_val = getattr(self, 'color', None)
        if color_val is None:
            return
        if self._base_content_color is None:
            self._base_content_color = list(color_val)

        target = list(self._state_content_color())
        if list(self.color) != target:
            self._internal_color_update = True
            try:
                self.color = target
            finally:
                self._internal_color_update = False

    def on_color(self, instance, value):
        if not getattr(self, '_internal_color_update', False):
            self._base_content_color = list(value) if value is not None else None
            if hasattr(self, '_user_overrides'):
                self._user_overrides.add('color')
