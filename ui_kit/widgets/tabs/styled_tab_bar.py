# ui/widgets/tabs/styled_tab_bar.py
from __future__ import annotations

from typing import Optional

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, OptionProperty, StringProperty
from kivy.uix.scrollview import ScrollView

from ui_kit.widgets.layouts.styled_box_layout import StyledBoxLayout
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from ui_kit.widgets.tabs.styled_tab_item import StyledTabItem, resolve_builtin_tab_style


class StyledTabBar(StyledToolBar):
    """Панель вкладок на базе StyledToolBar (поддерживает Android и IDE-закладки)."""

    current_index = NumericProperty(-1)
    tab_mode = OptionProperty('fixed', options=['fixed', 'scrollable'])
    indicator_style = OptionProperty('underline', options=['underline', 'pill', 'ide'])
    tab_position = OptionProperty('top', options=['top', 'bottom'])
    tab_style = StringProperty('')
    icon_gravity = OptionProperty('auto', options=['auto', 'left', 'right', 'top', 'bottom', 'center'])
    closable = BooleanProperty(False)
    tab_height = NumericProperty(dp(48))

    tab_change_callback = ObjectProperty(None, allownone=True)
    tab_close_callback = ObjectProperty(None, allownone=True)

    def __init__(self, theme=None, **kwargs):
        self._explicit_height = ('tab_height' in kwargs or 'height' in kwargs)
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('height', kwargs.get('tab_height', dp(48)))
        kwargs.setdefault('padding', list((dp(4), 0, dp(4), 0)))
        kwargs.setdefault('spacing', 0)
        kwargs.setdefault('border_radius', 0)
        kwargs.setdefault('border_width', list((0, 0, 0, dp(1))))
        kwargs.setdefault('border_color', 'outline_variant')

        self._tabs: list[StyledTabItem] = []
        self._scroll_view: Optional[ScrollView] = None
        self._tabs_container = StyledBoxLayout(
            theme=theme,
            orientation='horizontal',
            style='',
            spacing=dp(2),
            padding=0,
            size_hint=(1, 1),
        )
        self._container_width_setter = self._tabs_container.setter('width')

        super().__init__(theme=theme, **kwargs)
        self._rebuild_layout_mode()

        self.bind(
            tab_mode=lambda *_: self._rebuild_layout_mode(),
            indicator_style=lambda *_: self._sync_tabs_appearance(),
            tab_position=lambda *_: self._sync_tabs_appearance(),
            tab_style=lambda *_: self._sync_tabs_appearance(),
            icon_gravity=lambda *_: self._sync_tabs_appearance(),
            closable=lambda *_: self._sync_tabs_appearance(),
            tab_height=self._on_tab_height_changed,
            current_index=self._on_current_index_changed,
        )

    # ------------------------------------------------------------------ #
    #  Fire callbacks
    # ------------------------------------------------------------------ #

    def _fire_tab_change(self, index: int):
        if callable(self.tab_change_callback):
            self.tab_change_callback(index)

    def _fire_tab_close(self, index: int):
        if callable(self.tab_close_callback):
            self.tab_close_callback(index)

    def _on_tab_height_changed(self, _inst, val):
        self._explicit_height = True
        self.height = val

    # ------------------------------------------------------------------ #
    #  Layout
    # ------------------------------------------------------------------ #

    def _rebuild_layout_mode(self):
        if self._scroll_view and self._scroll_view.parent is self:
            self.remove_widget(self._scroll_view)
        if self._tabs_container.parent is self:
            self.remove_widget(self._tabs_container)

        if self.tab_mode == 'scrollable':
            if self._scroll_view is None:
                self._scroll_view = ScrollView(
                    do_scroll_x=True,
                    do_scroll_y=False,
                    bar_width=0,
                    size_hint=(1, 1),
                )
            self._tabs_container.size_hint_x = None
            self._tabs_container.unbind(minimum_width=self._container_width_setter)
            self._tabs_container.bind(minimum_width=self._container_width_setter)
            if self._tabs_container.parent is not self._scroll_view:
                if self._tabs_container.parent:
                    self._tabs_container.parent.remove_widget(self._tabs_container)
                self._scroll_view.add_widget(self._tabs_container)
            self.add_widget(self._scroll_view, index=len(self.children))
        else:
            if self._scroll_view and self._tabs_container.parent is self._scroll_view:
                self._scroll_view.remove_widget(self._tabs_container)
            self._tabs_container.unbind(minimum_width=self._container_width_setter)
            self._tabs_container.size_hint_x = 1
            self.add_widget(self._tabs_container, index=len(self.children))

        self._sync_tabs_appearance()

    def _sync_tabs_appearance(self):
        is_scrollable = (self.tab_mode == 'scrollable')
        has_dual_line = False

        if self.indicator_style == 'pill':
            self.padding = list((dp(6), dp(6), dp(6), dp(6)))
        else:
            self.padding = list((dp(4), 0, dp(4), 0))

        for idx, tab in enumerate(self._tabs):
            tab.tab_index = idx
            tab.tab_position = self.tab_position
            tab.indicator_style = self.indicator_style

            custom_style = getattr(tab, '_custom_style', '')
            if custom_style:
                tab.style = custom_style
            elif self.tab_style:
                tab.style = self.tab_style
            else:
                tab.style = resolve_builtin_tab_style(self.indicator_style, self.tab_position)

            if self.icon_gravity != 'auto':
                tab.icon_gravity = self.icon_gravity

            custom_closable = getattr(tab, '_custom_closable', None)
            tab.closable = self.closable if custom_closable is None else custom_closable
            tab.activated = (idx == self.current_index)

            if tab.icon_gravity in ('top', 'bottom') and tab.icon and tab.text:
                has_dual_line = True

            if is_scrollable:
                tab.size_hint_x = None
                tab.auto_size_x = True
            else:
                tab.auto_size_x = False
                tab.size_hint_x = 1

        if not self._explicit_height:
            target_h = dp(64) if has_dual_line else dp(48)
            if self.height != target_h:
                self.height = target_h

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def add_tab(
        self,
        title: str = '',
        icon: str = '',
        disabled: bool = False,
        closable: Optional[bool] = None,
        style: Optional[str] = None,
        auto_translate: bool = True,
        **kwargs,
    ) -> StyledTabItem:
        idx = len(self._tabs)
        tab_kwargs = dict(
            theme=self._style_theme,
            text=title,
            icon=icon,
            auto_translate=auto_translate,
            tab_index=idx,
            indicator_style=self.indicator_style,
            tab_position=self.tab_position,
            closable=self.closable if closable is None else closable,
            disabled=disabled,
            size_hint_y=1,
            select_callback=self.select_tab,
            close_callback=self._fire_tab_close,
            **kwargs,
        )
        effective_style = style or self.tab_style or None
        if effective_style is not None:
            tab_kwargs['style'] = effective_style
        if self.icon_gravity != 'auto':
            tab_kwargs['icon_gravity'] = self.icon_gravity

        tab = StyledTabItem(**tab_kwargs)
        tab._custom_closable = closable
        tab._custom_style = style or ''
        self._tabs.append(tab)
        self._tabs_container.add_widget(tab)
        self._sync_tabs_appearance()

        if self.current_index < 0 and not disabled:
            self.current_index = idx
        return tab

    def remove_tab(self, index: int):
        if not (0 <= index < len(self._tabs)):
            return
        tab = self._tabs.pop(index)
        self._tabs_container.remove_widget(tab)
        self._sync_tabs_appearance()

        if not self._tabs:
            self.current_index = -1
            return

        if self.current_index > index:
            self.current_index -= 1
        elif self.current_index == index:
            new_idx = min(index, len(self._tabs) - 1)
            if self.current_index == new_idx:
                self._on_current_index_changed(self, new_idx)
            else:
                self.current_index = new_idx

    def clear_tabs(self):
        self._tabs.clear()
        self._tabs_container.clear_widgets()
        self.current_index = -1

    def select_tab(self, index: int):
        if not (0 <= index < len(self._tabs)):
            return
        if self._tabs[index].disabled:
            return
        if self.current_index == index:
            self._fire_tab_change(index)
            return
        self.current_index = index

    # ------------------------------------------------------------------ #
    #  Index change
    # ------------------------------------------------------------------ #

    def _on_current_index_changed(self, _inst, index: int):
        for idx, tab in enumerate(self._tabs):
            tab.activated = (idx == index)

        if 0 <= index < len(self._tabs):
            if self._scroll_view and self.tab_mode == 'scrollable':
                tab = self._tabs[index]
                Clock.schedule_once(lambda *_: self._scroll_view.scroll_to(tab, padding=dp(16)))
            self._fire_tab_change(index)

Factory.register('StyledTabBar', cls=StyledTabBar)
