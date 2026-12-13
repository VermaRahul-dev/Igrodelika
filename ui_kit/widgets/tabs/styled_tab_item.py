# ui/widgets/tabs/styled_tab_item.py
from __future__ import annotations

from typing import Optional

from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, OptionProperty

from ui_kit.widgets.styled_button import StyledButton
from ui_kit.widgets.styled_icon import StyledIcon

_BUILTIN_TAB_STYLES = frozenset({
    'tab-item',
    'tab-item-underline-top',
    'tab-item-pill',
    'tab-item-ide',
})


def resolve_builtin_tab_style(indicator: str, position: str = 'top') -> str:
    if indicator == 'pill':
        return 'tab-item-pill'
    if indicator == 'ide':
        return 'tab-item-ide'
    return 'tab-item-underline-top' if position == 'bottom' else 'tab-item'


class StyledTabItem(StyledButton):
    """Элемент вкладки на базе StyledButton и декларативных стилей."""

    tab_index = NumericProperty(0)
    closable = BooleanProperty(False)
    close_icon_size = NumericProperty(dp(18))
    indicator_style = OptionProperty('underline', options=['underline', 'pill', 'ide'])
    tab_position = OptionProperty('top', options=['top', 'bottom'])

    select_callback = ObjectProperty(None, allownone=True)
    close_callback = ObjectProperty(None, allownone=True)

    def __init__(self, theme=None, **kwargs):
        indicator = kwargs.get('indicator_style', 'underline')
        position = kwargs.get('tab_position', 'top')
        kwargs.setdefault('style', resolve_builtin_tab_style(indicator, position))
        kwargs.setdefault('allow_ripple', True)

        self._auto_gravity = ('icon_gravity' not in kwargs or kwargs['icon_gravity'] == 'auto')
        if self._auto_gravity:
            kwargs['icon_gravity'] = self._compute_auto_gravity(
                text=kwargs.get('text', ''),
                indicator=indicator,
            )

        self._close_icon: Optional[StyledIcon] = None
        self._closing_touch = None

        super().__init__(theme=theme, **kwargs)

        self._sync_close_button()

        self.bind(
            on_release=self._handle_release,
            indicator_style=self._on_indicator_style_changed,
            tab_position=self._on_indicator_style_changed,
            closable=self._sync_close_button,
            close_icon_size=self._sync_close_button,
            text=self._on_text_changed,
            pos=self._position_close_btn,
            size=self._position_close_btn,
            color=self._sync_close_color,
            activated=self._sync_close_color,
            disabled=self._sync_close_color,
        )

    @staticmethod
    def _compute_auto_gravity(text: str, indicator: str) -> str:
        return 'left' if text else 'center'

    def _handle_release(self, *_args):
        if callable(self.select_callback):
            self.select_callback(self.tab_index)

    def _on_indicator_style_changed(self, *_args):
        if self.style in _BUILTIN_TAB_STYLES:
            self.style = resolve_builtin_tab_style(self.indicator_style, self.tab_position)
        if self._auto_gravity:
            self.icon_gravity = self._compute_auto_gravity(self.text, self.indicator_style)
        self._sync_close_color()

    def _on_text_changed(self, *_args):
        if self._auto_gravity:
            self.icon_gravity = self._compute_auto_gravity(self.text, self.indicator_style)

    # ------------------------------------------------------------------ #
    #  Close button (StyledIcon)
    # ------------------------------------------------------------------ #

    def _close_reserve(self) -> float:
        if self.closable and self._close_icon is not None:
            return self._close_icon.width + dp(6)
        return 0.0

    def _sync_close_button(self, *_args):
        btn_box = self.close_icon_size + dp(8)
        if self.closable:
            if self._close_icon is None:
                self._close_icon = StyledIcon(
                    theme=self._style_theme,
                    asset='close',
                    icon_size=self.close_icon_size,
                    icon_color=self._state_content_color(),
                    size_hint=(None, None),
                    size=(btn_box, btn_box),
                    track_hover=True,
                    border_radius=[btn_box / 2] * 4,
                    background_color=(0, 0, 0, 0),
                )
                self.add_widget(self._close_icon)
            else:
                self._close_icon.icon_size = self.close_icon_size
                self._close_icon.size = (btn_box, btn_box)
                self._close_icon.border_radius = [btn_box / 2] * 4

            self._position_close_btn()
        elif self._close_icon is not None:
            self.remove_widget(self._close_icon)
            self._close_icon = None

        self._update_size()
        self._trigger_layout()

    def _sync_close_color(self, *_args):
        if self._close_icon is not None:
            self._close_icon.icon_color = self._state_content_color()

    def _position_close_btn(self, *_args):
        if self._close_icon is not None:
            self._close_icon.right = self.right - dp(6)
            self._close_icon.center_y = self.center_y

    # ------------------------------------------------------------------ #
    #  Layout & Measurement
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        w, h = super()._measure_content()
        extra = self._close_reserve()
        if extra > 0 and self._close_icon is not None:
            return (w + extra, max(h, self._close_icon.height))
        return (w, h)

    def _actual_layout(self, *a):
        super()._actual_layout(*a)
        extra = self._close_reserve()
        if extra > 0:
            if self._icon is None or self.icon_gravity == 'center':
                self._label.width = max(0.0, self._label.width - extra)
                if self._icon is not None:
                    self._icon.x -= extra / 2.0
            elif self.icon_gravity == 'left':
                self._label.width = max(0.0, self._label.width - extra)
            elif self.icon_gravity == 'right':
                self._icon.x -= extra
                self._label.width = max(0.0, self._label.width - extra)
            else:
                self._label.width = max(0.0, self._label.width - extra)
                if self._icon is not None:
                    self._icon.x -= extra / 2.0

        self._position_close_btn()

    # ------------------------------------------------------------------ #
    #  Touch handling для крестика
    # ------------------------------------------------------------------ #

    def on_touch_down(self, touch):
        if (
            not self._is_disabled()
            and self._close_icon is not None
            and self._close_icon.collide_point(*touch.pos)
        ):
            self._closing_touch = touch
            touch.grab(self)
            return True
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self and touch is self._closing_touch:
            touch.ungrab(self)
            self._closing_touch = None
            if (
                not self._is_disabled()
                and self._close_icon is not None
                and self._close_icon.collide_point(*touch.pos)
                and callable(self.close_callback)
            ):
                self.close_callback(self.tab_index)
            return True
        return super().on_touch_up(touch)


Factory.register('StyledTabItem', cls=StyledTabItem)
