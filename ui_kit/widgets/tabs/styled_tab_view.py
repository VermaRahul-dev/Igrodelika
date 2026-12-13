# ui/widgets/tabs/styled_tab_view.py
from __future__ import annotations

from typing import Optional
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.widget import Widget

from ui_kit.widgets.layouts.styled_box_layout import StyledBoxLayout
from ui_kit.widgets.tabs.styled_tab_bar import StyledTabBar
from ui_kit.widgets.tabs.styled_tab_item import StyledTabItem


class StyledTabPage(StyledBoxLayout):
    """Контейнер страницы для декларативного описания вкладок в .kv или Python."""

    title = StringProperty('')
    icon = StringProperty('')
    tab_style = StringProperty('')
    closable = BooleanProperty(False)
    tab_disabled = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('style', '')
        kwargs.setdefault('justify', 'start')
        kwargs.setdefault('size_hint', (1, 1))
        super().__init__(theme=theme, **kwargs)
       


class StyledTabView(StyledBoxLayout):
    """Составной виджет: StyledTabBar (на базе StyledToolBar) + область переключения окон."""

    content = ListProperty([])
    current_index = NumericProperty(0)
    tab_position = OptionProperty('top', options=['top', 'bottom'])
    tab_mode = OptionProperty('fixed', options=['fixed', 'scrollable'])
    indicator_style = OptionProperty('underline', options=['underline', 'pill', 'ide'])
    tab_style = StringProperty('')
    icon_gravity = OptionProperty('auto', options=['auto', 'left', 'right', 'top', 'bottom', 'center'])
    closable = BooleanProperty(False)
    tab_height = NumericProperty(dp(48))

    tab_change_callback = ObjectProperty(None, allownone=True)
    tab_close_callback = ObjectProperty(None, allownone=True)

    def __init__(self, theme=None, **kwargs):
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('style', '')
        kwargs.setdefault('size_hint', (1, 1))

        self._pages: list[Widget] = []
        self._internal_init = True
        self._syncing_index = False

        bar_kwargs = dict(
            theme=theme,
            tab_mode=kwargs.get('tab_mode', 'fixed'),
            indicator_style=kwargs.get('indicator_style', 'underline'),
            tab_position=kwargs.get('tab_position', 'top'),
            tab_style=kwargs.get('tab_style', ''),
            icon_gravity=kwargs.get('icon_gravity', 'auto'),
            closable=kwargs.get('closable', False),
            tab_change_callback=self._on_bar_tab_change,
            tab_close_callback=self._on_bar_tab_close,
        )
        if 'tab_height' in kwargs:
            bar_kwargs['tab_height'] = kwargs['tab_height']

        self.tab_bar = StyledTabBar(**bar_kwargs)
        self.page_host = StyledBoxLayout(
            theme=theme,
            orientation='vertical',
            style='',
            size_hint=(1, 1),
        )

        super().__init__(theme=theme, **kwargs)

        self._assemble_chrome()
        self._internal_init = False

        self.bind(
            content=self._on_content_list_changed,
            current_index=self._on_view_index_changed,
            tab_position=lambda *_: self._assemble_chrome(),
            tab_mode=lambda _i, v: setattr(self.tab_bar, 'tab_mode', v),
            indicator_style=lambda _i, v: setattr(self.tab_bar, 'indicator_style', v),
            tab_style=lambda _i, v: setattr(self.tab_bar, 'tab_style', v),
            icon_gravity=lambda _i, v: setattr(self.tab_bar, 'icon_gravity', v),
            closable=lambda _i, v: setattr(self.tab_bar, 'closable', v),
            tab_height=lambda _i, v: setattr(self.tab_bar, 'tab_height', v),
        )

        if self.content:
            self._on_content_list_changed(self, self.content)

    # ------------------------------------------------------------------ #
    #  Chrome
    # ------------------------------------------------------------------ #

    def _assemble_chrome(self):
        was_internal = self._internal_init
        self._internal_init = True
        super().clear_widgets()
        self.tab_bar.tab_position = self.tab_position
        if self.tab_position == 'top':
            self.tab_bar.border_width = list((0, 0, 0, dp(1)))
            super().add_widget(self.tab_bar)
            super().add_widget(self.page_host)
        else:
            self.tab_bar.border_width = list((0, dp(1), 0, 0))
            super().add_widget(self.page_host)
            super().add_widget(self.tab_bar)
        self._internal_init = was_internal

    # ------------------------------------------------------------------ #
    #  add_widget → регистрация как таба
    # ------------------------------------------------------------------ #

    def add_widget(self, widget, *args, **kwargs):
        if self._internal_init:
            return super().add_widget(widget, *args, **kwargs)
        self._register_widget_as_tab(widget)

    def _register_widget_as_tab(self, widget: Widget):
        title = getattr(widget, 'title', '') or getattr(widget, 'tab_title', '')
        icon = getattr(widget, 'icon', '') or getattr(widget, 'tab_icon', '')
        tab_style = getattr(widget, 'tab_style', '') or None
        disabled = bool(getattr(widget, 'tab_disabled', False))
        auto_tr = bool(getattr(widget, 'auto_translate', self.auto_translate))
        closable_attr = getattr(widget, 'closable', None)
        if closable_attr is None:
            closable_attr = getattr(widget, 'tab_closable', None)

        if not title and not icon:
            title = f'Tab {len(self._pages) + 1}'
            auto_tr = False

        self.add_tab(
            widget,
            title=title,
            icon=icon,
            disabled=disabled,
            closable=closable_attr,
            style=tab_style,
            auto_translate=auto_tr,
        )

    # ------------------------------------------------------------------ #
    #  Tab API
    # ------------------------------------------------------------------ #

    def add_tab(
        self,
        page_widget: Widget,
        title: str = '',
        icon: str = '',
        disabled: bool = False,
        closable: Optional[bool] = None,
        style: Optional[str] = None,
        auto_translate: bool = True,
        **kwargs,
    ) -> StyledTabItem:
        if page_widget.parent:
            page_widget.parent.remove_widget(page_widget)

        page_widget.size_hint = (1, 1)
        self._pages.append(page_widget)

        tab_btn = self.tab_bar.add_tab(
            title=title,
            icon=icon,
            disabled=disabled,
            closable=closable,
            style=style,
            auto_translate=auto_translate,
            **kwargs,
        )
        self._update_visible_page()
        return tab_btn

    def remove_tab(self, index: int):
        if not (0 <= index < len(self._pages)):
            return
        self._pages.pop(index)
        self.tab_bar.remove_tab(index)
        self._update_visible_page()

    def clear_tabs(self):
        self._pages.clear()
        self.page_host.clear_widgets()
        self.tab_bar.clear_tabs()

    # ------------------------------------------------------------------ #
    #  Sync
    # ------------------------------------------------------------------ #

    def _on_content_list_changed(self, _inst, widgets: list[Widget]):
        self.clear_tabs()
        for w in widgets:
            self._register_widget_as_tab(w)

        if self._pages:
            safe_idx = min(max(0, self.current_index), len(self._pages) - 1)
            self._syncing_index = True
            try:
                self.current_index = safe_idx
            finally:
                self._syncing_index = False
            self.tab_bar.select_tab(safe_idx)
            self._update_visible_page()

    def _on_bar_tab_change(self, index: int):
        if self._syncing_index:
            return
        self._syncing_index = True
        try:
            if self.current_index != index:
                self.current_index = index
        finally:
            self._syncing_index = False
        self._update_visible_page()
        if callable(self.tab_change_callback):
            self.tab_change_callback(index)

    def _on_bar_tab_close(self, index: int):
        if callable(self.tab_close_callback):
            self.tab_close_callback(index)
        self.remove_tab(index)

    def _on_view_index_changed(self, _inst, index: int):
        if self._syncing_index:
            self._update_visible_page()
            return
        if 0 <= index < len(self._pages):
            if self.tab_bar.current_index != index:
                self.tab_bar.select_tab(index)
            else:
                self._update_visible_page()

    def _update_visible_page(self):
        self.page_host.clear_widgets()
        if 0 <= self.current_index < len(self._pages):
            active_page = self._pages[self.current_index]
            active_page.opacity = 1
            active_page.disabled = False
            self.page_host.add_widget(active_page)
            if callable(getattr(active_page, 'do_layout', None)):
                Clock.schedule_once(active_page.do_layout, 0)

            target_theme = self._style_theme or self._get_active_theme()
            if target_theme is not None:
                for w in active_page.walk(restrict=True):
                    if getattr(w, '_theme_dirty', False) or getattr(w, '_style_theme', None) is not target_theme:
                        if hasattr(w, 'apply_style'):
                            w.apply_style(target_theme, force=True)


Factory.register('StyledTabPage', cls=StyledTabPage)
Factory.register('StyledTabView', cls=StyledTabView)
