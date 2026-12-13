from __future__ import annotations

from typing import Callable, Optional

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp

from ui_kit.widgets.layouts.styled_box_layout import StyledBoxLayout
from ui_kit.widgets.styled_button import StyledButton
from ui_kit.widgets.styled_divider import StyledDivider
from ui_kit.widgets.styled_label import StyledLabel


class StyledToolBar(StyledBoxLayout):
    """Material 3 style toolbar built on StyledBoxLayout (Python + KV friendly)."""

    def __init__(self, theme=None, tool_action=None, **kwargs):
        kwargs.setdefault('style', 'toolbar')
        kwargs.setdefault('orientation', 'horizontal')
        if kwargs['orientation'] == 'horizontal':
            kwargs.setdefault('size_hint_y', None)
            kwargs.setdefault('height', dp(56))
        else:
            kwargs.setdefault('size_hint_x', None)
            kwargs.setdefault('width', dp(56))
        kwargs.setdefault('padding', [dp(8), dp(8), dp(8), dp(8)])
        kwargs.setdefault('spacing', dp(4))
        kwargs.setdefault('align_items', 'center')

        self.tool_action = tool_action
        self._dividers: list[StyledDivider] = []
        self._internal_add = False
        super().__init__(theme=theme, **kwargs)

        self.bind(orientation=self._on_toolbar_orientation_changed)

    def _on_toolbar_orientation_changed(self, _inst, new_orientation: str):
        div_orientation = 'vertical' if new_orientation == 'horizontal' else 'horizontal'
        for div in self._dividers:
            div.orientation = div_orientation

    # ------------------------------------------------------------------ #
    #  KV declarative support
    # ------------------------------------------------------------------ #

    def add_widget(self, widget, *args, **kwargs):
        res = super().add_widget(widget, *args, **kwargs)
        if not self._internal_add:
            Clock.schedule_once(lambda _dt, w=widget: self._configure_kv_child(w), 0)
        return res

    def _configure_kv_child(self, widget) -> None:
        if widget.parent is not self:
            return
        is_horiz = (self.orientation == 'horizontal')

        if isinstance(widget, StyledDivider):
            widget.orientation = 'vertical' if is_horiz else 'horizontal'
            if widget not in self._dividers:
                self._dividers.append(widget)
            return

        if isinstance(widget, StyledButton):
            is_icon_only = (widget.style == 'icon-button' or not widget.text)
            if is_horiz:
                widget.size_hint_y = 1
                if is_icon_only:
                    widget.size_x = dp(40)
                    widget.set_override('icon_size', dp(22))
                    widget.set_override('icon_gravity', 'center')
                else:
                    widget.size_x = 'auto'
                    if widget.icon and 'icon_gravity' not in widget._user_overrides:
                        widget.set_override('icon_gravity', 'left')
            else:
                widget.size_hint_x = 1
                widget.size_y = dp(40) if is_icon_only else 'auto'

            if hasattr(widget, '_update_size'):
                widget._update_size()

            tid = getattr(widget, 'tool_id', '') or widget.text or widget.icon
            if tid and not getattr(widget, '_toolbar_bound', False):
                widget._toolbar_bound = True
                widget.bind(
                    on_release=lambda *_a, t=tid: self.tool_action(t) if callable(self.tool_action) else None
                )
            return

        if isinstance(widget, StyledLabel):
            if widget.size_x is None and widget.size_hint_x == 1:
                widget.size_x = 'fill'
            if widget.size_y is None and widget.size_hint_y == 1:
                widget.size_y = 'fill'


    # def _configure_kv_child(self, widget) -> None:
    #         if widget.parent is not self:
    #             return
    #         is_horiz = (self.orientation == 'horizontal')
    
    #         if isinstance(widget, StyledDivider):
    #             widget.orientation = 'vertical' if is_horiz else 'horizontal'
    #             if widget not in self._dividers:
    #                 self._dividers.append(widget)
    #             return
    
    #         if isinstance(widget, StyledButton) and not isinstance(widget, StyledDropdown):
    #             is_icon_only = (widget.style == 'icon-button' or not widget.text)
    #             if is_horiz:
    #                 if widget.size_y is None:
    #                     widget.size_hint_y = 1
    #                 if widget.size_x is None:
    #                     if is_icon_only:
    #                         widget.size_x = dp(40)
    #                     else:
    #                         widget.size_x = 'auto'
    
    #                 if is_icon_only:
    #                     widget.set_override('icon_size', dp(22))
    #                     widget.set_override('icon_gravity', 'center')
    #                 elif widget.icon and 'icon_gravity' not in widget._user_overrides:
    #                     widget.set_override('icon_gravity', 'left')
    #             else:
    #                 if widget.size_x is None:
    #                     widget.size_hint_x = 1
    #                 if widget.size_y is None:
    #                     widget.size_y = dp(40) if is_icon_only else 'auto'
    
    #             if hasattr(widget, '_update_size'):
    #                 widget._update_size()
    
    #             tid = getattr(widget, 'tool_id', '') or widget.text or widget.icon
    #             if tid and not getattr(widget, '_toolbar_bound', False):
    #                 widget._toolbar_bound = True
    #                 widget.bind(
    #                     on_release=lambda *_a, t=tid: self.tool_action(t) if callable(self.tool_action) else None
    #                 )
    #             return
    
    #         if isinstance(widget, StyledLabel):
    #             if widget.size_x is None and widget.size_hint_x == 1:
    #                 widget.size_x = 'fill'
    #             if widget.size_y is None and widget.size_hint_y == 1:
    #                 widget.size_y = 'fill'
                    
    # ------------------------------------------------------------------ #
    #  Python imperative API
    # ------------------------------------------------------------------ #

    def add_tool(
        self,
        text: str = '',
        icon: str = '',
        on_release: Optional[Callable[[str], None]] = None,
        tool_id: Optional[str] = None,
        style: Optional[str] = None,
         **kwargs,
    ) -> StyledButton:
        if not tool_id:
            tool_id = text if text else icon

        final_style = style
        if not final_style:
            if text and icon:
                final_style = 'tonal-button'
            elif text:
                final_style = 'text-button'
            else:
                final_style = 'icon-button'

        is_icon_only = (final_style == 'icon-button' or not text)
        is_horiz = (self.orientation == 'horizontal')

        btn = StyledButton(
            text=text,
            icon=icon,
            style=final_style,
            size_hint=(None, 1) if is_horiz else (1, None),
            auto_size_x=not is_icon_only if is_horiz else False,
            auto_size_y=not is_icon_only if not is_horiz else False,
            **kwargs
        )

        if is_icon_only:
            if is_horiz:
                btn.set_override('width', dp(40))
            else:
                btn.set_override('height', dp(40))
            btn.set_override('icon_size', dp(22))
            btn.set_override('icon_gravity', 'center')
        elif icon:
            btn.set_override('icon_gravity', 'left')

        def _on_click(*_args):
            if callable(on_release):
                on_release(tool_id)
            elif callable(self.tool_action):
                self.tool_action(tool_id)

        btn.bind(on_release=_on_click)
        btn.tool_id = tool_id
        btn._toolbar_bound = True

        self._internal_add = True
        try:
            super().add_widget(btn)
        finally:
            self._internal_add = False
        return btn

    def add_text(self, text: str = '', fill: bool = True, **kwargs) -> StyledLabel:
        is_horiz = (self.orientation == 'horizontal')
        if is_horiz:
            kwargs.setdefault('size_x', 'fill' if fill else 'auto')
            kwargs.setdefault('size_y', 'fill')
            kwargs.setdefault('halign', 'left')
            kwargs.setdefault('valign', 'middle')
        else:
            kwargs.setdefault('size_x', 'fill')
            kwargs.setdefault('size_y', 'fill' if fill else 'auto')
            kwargs.setdefault('halign', 'center')
            kwargs.setdefault('valign', 'middle')

        lbl = StyledLabel(text=text, **kwargs)
        self._internal_add = True
        try:
            super().add_widget(lbl)
        finally:
            self._internal_add = False
        return lbl

    def add_divider(self, inset: float = dp(6), **kwargs) -> StyledDivider:
        div_orientation = 'vertical' if self.orientation == 'horizontal' else 'horizontal'
        if div_orientation == 'vertical':
            kwargs.setdefault('inset_top', inset)
            kwargs.setdefault('inset_bottom', inset)
        else:
            kwargs.setdefault('inset_left', inset)
            kwargs.setdefault('inset_right', inset)

        div = StyledDivider(orientation=div_orientation, **kwargs)
        self._dividers.append(div)
        self._internal_add = True
        try:
            super().add_widget(div)
        finally:
            self._internal_add = False
        return div

    def clear_tools(self):
        self._dividers.clear()
        for child in list(self.children):
            self.remove_widget(child)


Factory.register('StyledToolBar', cls=StyledToolBar)
