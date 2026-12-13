"""
StyledButton — clickable container with M3 states (pressed/hover/selected/
activated/disabled), background/border, optional icon and text.

Mixin handles:
- state layers (_draw_state),
- state-specific background images (_draw_image),
- state-specific borders (_draw_border),
- state content colour (_state_content_color),
- hover tracking (track_hover).

This class handles:
- M3-specific properties (color, font_size, bold, text, icon, ...);
- internal Label and optional Image;
- layout of the label/icon inside the button (padding, icon_gravity, spacing);
- repainting the content (Label/Image) per state via _apply_content_color.

Priority for state content colour:
    content_<state>_color override (style/widget) > palette on_<state> > self.color

Defaults: style='button', track_hover=True, allow_ripple=True,
size_hint=(None, None), auto_size=True.
"""
from __future__ import annotations
from kivy.metrics import dp, sp
from kivy.clock import Clock
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    StringProperty,
    VariableListProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from .styled_icon import StyledIcon
_ICON_GRAVITIES = ('left', 'right', 'top', 'bottom', 'center')


class StyledButton(ButtonBehavior, StyledWidgetMixin, FloatLayout):
    """
    Clickable container with M3 states (pressed/hover/selected/activated/
    disabled), background/border, optional icon and text.

    Inherits all StyledWidgetMixin properties (theme, style,
    background_color, border_*, *_image, *_color state overrides,
    content_*_color overrides, selected, activated, hover, track_hover,
    allow_ripple). See StyledWidgetMixin for the full list.

    Defaults: style='button', track_hover=True, allow_ripple=True,
    size_hint=(None, None), auto_size=True.

    Button-specific properties
    --------------------------
    text : StringProperty
        Button label text. Default: ''.

    icon : StringProperty
        Path to a PNG icon. Default: ''.

    icon_gravity : StringProperty
        Icon position: 'left' | 'right' | 'top' | 'bottom' | 'center'.
        Default: 'left'.

    icon_size : NumericProperty
        Icon size in pixels. Default: 24.

    color : ColorProperty
        Base text/icon colour (RGBA 0..1). The actual colour per state is
        resolved via _state_content_color (override > palette > color).
        Default: [0, 0, 0, 1].

    font_size : NumericProperty
        Font size in pixels. Default: 16.

    bold : BooleanProperty
        Bold font. Default: False.

    padding : VariableListProperty
        Inner padding [left, top, right, bottom] in pixels.
        Default: [0, 0, 0, 0].

    spacing : NumericProperty
        Gap between icon and text in pixels. Default: 0.

    Built-in styles (in Style._BUILTIN_STYLES)
    ------------------------------------------
    Style              Background                Text                       Use
    ---------------    ----------------------    -----------------------    ----------
    button             primary                   on_primary                 M3 Filled
    tonal-button       secondary_container       on_secondary_container     M3 Tonal
    outlined-button    transparent               primary                    M3 Outlined
    text-button        transparent               primary                    M3 Text
    elevated-button    surface                   primary                    M3 Elevated
    icon-button        transparent               on_surface_variant         M3 Icon

    State behaviour
    ---------------
    - pressed   : state == 'down' (ButtonBehavior).
    - hover     : mouse over (needs track_hover=True).
    - focused   : keyboard focus.
    - selected  : multi-select.
    - activated : current item.
    - disabled  : blocked. Text falls back to on_surface @ 38% (M3).

    Ripple (allow_ripple=True) draws a growing+fading circle in
    canvas.after on touch down, clipped to the widget's rounded rect
    (via Stencil when border_radius is set).
    """
    # --- declared here (not on bases) ---
    color = ColorProperty([0, 0, 0, 1])
    font_size = NumericProperty(16)
    bold = BooleanProperty(False)
    padding = VariableListProperty([0, 0, 0, 0])
    spacing = NumericProperty(0)
    tool_id = StringProperty('')

    # --- button-specific ---
    text = StringProperty('')
    icon = StringProperty('')          # file path; glyphs go into `text`
    icon_gravity = StringProperty('left')
    icon_size = NumericProperty(24)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'button')
        if 'size_x' not in kwargs and 'size_hint_x' not in kwargs and 'size_hint' not in kwargs:
            kwargs.setdefault('size_hint_x', None)
        if 'size_y' not in kwargs and 'size_hint_y' not in kwargs and 'size_hint' not in kwargs:
            kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('auto_size', True)
        kwargs.setdefault('track_hover', True)

        explicit = {k: v for k, v in kwargs.items() if k != 'style'}
        kwargs.setdefault('font_size', sp(16))
        kwargs.setdefault('icon_size', dp(24))
        self._label = None
        self._icon = None

        super().__init__(**kwargs)
        if theme is not None:
            self.theme = theme

        self._label = Label(
            text=self.text,
            color=self.color,
            font_size=self.font_size,
            bold=self.bold,
            halign='center',
            valign='middle',
            size_hint=(None, None),
        )
        self.add_widget(self._label)

        self._sync_icon()
        self._sync_icon_gravity()

        self.bind(
            text=self._on_text,
            icon=self._sync_icon,
            icon_gravity=self._sync_icon_gravity,
            icon_size=self._sync_icon_size,
            size=self._trigger_layout,
            pos=self._trigger_layout,
            state=self._on_state_changed,
            hover=self._on_state_changed,
            selected=self._on_state_changed,
            activated=self._on_state_changed,
            disabled=self._on_state_changed,
        )

        #self._bind_content()
        self._init_style(theme, explicit)
        

        Clock.schedule_once(self._trigger_layout, 0)

    # ------------------------------------------------------------------ #
    #  Content colour per state
    # ------------------------------------------------------------------ #

    def _apply_content_color(self):
        c = self._state_content_color()
        if self._label is not None:
            self._label.color = c
            self._label.disabled_color = c
        if self._icon is not None:
            self._icon.icon_color = c

    def _on_state_changed(self, *a):
        self._apply_content_color()
        self._redraw()

    # ------------------------------------------------------------------ #
    #  Hooks
    # ------------------------------------------------------------------ #

    def on_color(self, instance, value):
        super().on_color(instance, value)
        self._apply_content_color()

    def on_font_size(self, instance, value):
        if self._label:
            self._label.font_size = value

    def on_bold(self, instance, value):
        if self._label:
            self._label.bold = value

    def on_padding(self, instance, value):
        self._trigger_layout()

    def on_spacing(self, instance, value):
        self._trigger_layout()

    def on_touch_down(self, touch):
        if (self.allow_ripple
                and not self.disabled
                and self.collide_point(*touch.pos)):
            self._start_ripple_animation(touch)
        return super().on_touch_down(touch)

    # ------------------------------------------------------------------ #
    #  Content sync
    # ------------------------------------------------------------------ #

    def _on_text(self, instance, value):
        self._label.text = value
        self._trigger_layout()

    def _sync_icon(self, *a):
        if not self.icon:
            if self._icon is not None:
                self.remove_widget(self._icon)
                self._icon = None
            self._trigger_layout()
            return
        if self._icon is None:
            self._icon = StyledIcon(
                asset=self.icon,
                icon_size=self.icon_size,
                icon_color=self._state_content_color(),
                track_hover=False,
                background_color=(0, 0, 0, 0),
                hover_color=(0, 0, 0, 0),
                pressed_color=(0, 0, 0, 0),
                disabled_bg_color=(0, 0, 0, 0),
            )
            self.add_widget(self._icon)
        else:
            self._icon.asset = self.icon
            self._icon.icon_size = self.icon_size
        self._sync_icon_size()

    def _sync_icon_size(self, *a):
        if self._icon is not None:
            self._icon.size = (self.icon_size, self.icon_size)
            self._icon.icon_size = self.icon_size
        self._trigger_layout()

    def _sync_icon_gravity(self, *a):
        if self.icon_gravity not in _ICON_GRAVITIES:
            raise ValueError(
                f"icon_gravity must be one of {_ICON_GRAVITIES}, "
                f"got {self.icon_gravity!r}"
            )
        self._trigger_layout()

    # ------------------------------------------------------------------ #
    #  Measure / layout / draw
    # ------------------------------------------------------------------ #

    def _trigger_layout(self, *a):
        Clock.unschedule(self._actual_layout)
        Clock.schedule_once(self._actual_layout, 0)

    def _actual_layout(self, *a):
        l, t, r, b = self.padding
        inner_x = self.x + l
        inner_y = self.y + b
        inner_w = max(0, self.width - l - r)
        inner_h = max(0, self.height - t - b)

        if self._icon is None or self.icon_gravity == 'center':
            self._label.size = (inner_w, inner_h)
            self._label.pos = (inner_x, inner_y)
            if self._icon is not None:
                iw, ih = self._icon.size
                self._icon.pos = (
                    inner_x + (inner_w - iw) / 2,
                    inner_y + (inner_h - ih) / 2,
                )
            self._redraw()
            return

        iw, ih = self._icon.size
        if self.icon_gravity in ('left', 'right'):
            text_w = max(0, inner_w - iw - self.spacing)
            self._label.size = (text_w, inner_h)
            if self.icon_gravity == 'left':
                self._icon.pos = (inner_x, inner_y + (inner_h - ih) / 2)
                self._label.pos = (inner_x + iw + self.spacing, inner_y)
            else:
                self._label.pos = (inner_x, inner_y)
                self._icon.pos = (
                    inner_x + inner_w - iw,
                    inner_y + (inner_h - ih) / 2,
                )
        else:
            text_h = max(0, inner_h - ih - self.spacing)
            self._label.size = (inner_w, text_h)
            if self.icon_gravity == 'top':
                self._icon.pos = (inner_x + (inner_w - iw) / 2,
                                  inner_y + inner_h - ih)
                self._label.pos = (inner_x, inner_y)
            else:
                self._label.pos = (inner_x, inner_y + ih + self.spacing)
                self._icon.pos = (inner_x + (inner_w - iw) / 2, inner_y)

        self._redraw()

    # ------------------------------------------------------------------ #
    #  AutoSizeMixin contract
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        tw, th = self._label.texture_size
        iw = self.icon_size if self._icon is not None else 0
        gap = self.spacing if (self._icon is not None and self.text) else 0
        l, t, r, b = self.padding

        if self.icon_gravity in ('left', 'right'):
            return (iw + gap + tw + l + r,
                    max(th, iw) + t + b)
        return (max(tw, iw) + l + r,
                th + iw + gap + t + b)

    def _subscribe_content(self):
        self.bind(
            text=self._on_content_changed,
            padding=self._on_content_changed,
            spacing=self._on_content_changed,
            icon=self._on_content_changed,
            icon_gravity=self._on_content_changed,
            icon_size=self._on_content_changed,
        )
        if self._label:
            self._label.bind(texture_size=self._on_content_changed)

    def _unsubscribe_content(self):
        self.unbind(
            text=self._on_content_changed,
            padding=self._on_content_changed,
            spacing=self._on_content_changed,
            icon=self._on_content_changed,
            icon_gravity=self._on_content_changed,
            icon_size=self._on_content_changed,
        )
        if self._label:
            self._label.unbind(texture_size=self._on_content_changed)

    def _on_content_changed(self, *a):
        self._update_size()


from kivy.factory import Factory

Factory.register('StyledButton', cls=StyledButton)