# demo_tabs_kv.py
from kivy.app import App
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.colorpicker import ColorPicker
from kivy.uix.popup import Popup

from ui_kit import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui_kit.widgets.styled_tool_bar import StyledToolBar  # noqa: F401
from ui_kit.widgets.tabs import StyledTabView

KV = """
StyledBoxLayout:
    orientation: 'vertical'
    size_hint: 1, 1

    # 1. Верхний тулбар: декларативные кнопки через tool_id и tool_action
    StyledToolBar:
        height: dp(48)
        tool_action: app.on_tool_action

        StyledButton:
            text: 'Android Top'
            tool_id: 'mode_android_top'
            style: 'tonal-button'

        StyledButton:
            text: 'Android Bottom'
            tool_id: 'mode_android_bottom'
            style: 'tonal-button'

        StyledButton:
            text: 'Dual-Line'
            tool_id: 'mode_dual'
            style: 'tonal-button'

        StyledButton:
            text: 'Pill + Bottom'
            tool_id: 'mode_pill'
            style: 'tonal-button'

        StyledButton:
            text: 'Desktop IDE'
            tool_id: 'mode_ide'
            style: 'tonal-button'

        StyledDivider:
            inset_top: dp(6)
            inset_bottom: dp(6)

        StyledWidget:
            
            size_x: 'fill'

        StyledButton:
            text: 'Вкладка'
            icon: 'plus'
            tool_id: 'add_tab'
            style: 'button'

    # 2. Декларативный StyledTabView со страницами StyledTabPage
    StyledTabView:
        id: tab_view
        tab_mode: 'scrollable'
        indicator_style: 'underline'
        tab_position: 'top'
        size_hint: 1, 1
        tab_change_callback: app.on_tab_changed
        tab_close_callback: app.on_tab_closed

        StyledTabPage:
            title: 'Карта мира'
            icon: 'map-outline'
            padding: '24dp'
            spacing: '12dp'
            justify: "start"

            StyledLabel:
                text: 'Карта мира (KV)'
                style: 'title'
                size_y: 'auto'

            StyledLabel:
                text: 'Страница объявлена декларативно внутри StyledTabView в KV-строке.'
                style: 'body-large'
                size_y: 'auto'

        StyledTabPage:
            title: 'Файлы и VFS'
            icon: 'folder-outline'
            padding: '24dp'
            spacing: '12dp'

            StyledLabel:
                text: 'Файлы и VFS (KV)'
                style: 'title'
                size_y: 'auto'

            StyledLabel:
                text: 'Здесь работает FileNavigator и диалоги виртуальной файловой системы.'
                style: 'body-large'
                size_y: 'auto'

        StyledTabPage:
            title: 'Настройки'
            icon: 'cog-outline'
            padding: '24dp'
            spacing: '12dp'

            StyledLabel:
                text: 'Настройки (KV)'
                style: 'title'
                size_y: 'auto'

            StyledLabel:
                text: 'Параметры темы, звука и локализации приложения.'
                style: 'body-large'
                size_y: 'auto'

    # 3. Нижний тулбар: статус активной вкладки + управление темой
    StyledToolBar:
        height: dp(48)
        border_width: [0, dp(1), 0, 0]
        tool_action: app.on_tool_action

        StyledLabel:
            id: status_label
            text: 'Активна: 0 (Карта мира)'
            halign: 'left'
            valign: 'middle'

        StyledDivider:
            inset_top: dp(6)
            inset_bottom: dp(6)

        StyledButton:
            id: theme_mode_btn
            text: 'Dark'
            icon: 'theme-light-dark'
            tool_id: 'toggle_theme'
            style: 'outlined-button'

        StyledButton:
            text: 'Цвет'
            icon: 'palette'
            tool_id: 'pick_color'
            style: 'outlined-button'
"""
class TabsKvDemoApp(App):
    def build(self):
        self._seed = '#6750A4'
        self._mode = 'dark'
        self._tab_counter = 3

        UI.apply_theme(Theme(seed=self._seed, mode=self._mode))
        self.root_widget = Builder.load_string(KV)
        return self.root_widget

    @property
    def tab_view(self) -> StyledTabView:
        return self.root_widget.ids.tab_view

    # ------------------------------------------------------------------ #
    #  Toolbar & Tab Handlers
    # ------------------------------------------------------------------ #

    def on_tool_action(self, tool_id: str) -> None:
        actions = {
            'mode_android_top':    lambda: self._set_mode('underline', 'top', False, 'auto', 48),
            'mode_android_bottom': lambda: self._set_mode('underline', 'bottom', False, 'auto', 48),
            'mode_dual':           lambda: self._set_mode('underline', 'bottom', False, 'top', 64),
            'mode_pill':           lambda: self._set_mode('pill', 'bottom', False, 'auto', 52),
            'mode_ide':            lambda: self._set_mode('ide', 'top', True, 'auto', 38),
            'add_tab':             self._add_dynamic_tab,
            'toggle_theme':        self.toggle_dark_light,
            'pick_color':          self.open_color_picker,
        }
        handler = actions.get(tool_id)
        if callable(handler):
            handler()

    def _get_tab_title(self, index: int) -> str:
        tabs = self.tab_view.tab_bar._tabs
        if 0 <= index < len(tabs):
            return tabs[index].text or f'#{index}'
        return ''

    def on_tab_changed(self, index: int):
        if not hasattr(self, 'root_widget'):
            return
        title = self._get_tab_title(index)
        self.root_widget.ids.status_label.text = (
            f'Активна: {index} ({title})' if title else f'Активна: {index}'
        )

    def on_tab_closed(self, index: int):
        if not hasattr(self, 'root_widget'):
            return
        title = self._get_tab_title(index)
        self.root_widget.ids.status_label.text = (
            f'Закрыта: {index} ({title})' if title else f'Закрыта: {index}'
        )

    def _set_mode(self, indicator: str, position: str, closable: bool, gravity: str, height_dp: int):
        self.tab_view.indicator_style = indicator
        self.tab_view.tab_position = position
        self.tab_view.closable = closable
        self.tab_view.icon_gravity = gravity
        self.tab_view.tab_height = dp(height_dp)

    def _add_dynamic_tab(self):
        self._tab_counter += 1
        idx = self._tab_counter
        page = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='24dp',
            spacing='12dp',
        )
        page.add_widget(StyledLabel(text=f'script_{idx}.py', style='title', size_y='auto'))
        page.add_widget(StyledLabel(
            text=f'Динамически добавленная вкладка #{idx} в KV-демо.',
            style='body-large',
            size_y='auto',
        ))
        self.tab_view.add_tab(page, title=f'script_{idx}.py', icon='language-python')
        new_idx = len(self.tab_view._pages) - 1
        self.tab_view.current_index = new_idx
        self.on_tab_changed(new_idx)

    # ------------------------------------------------------------------ #
    #  Theme Switching
    # ------------------------------------------------------------------ #

    def toggle_dark_light(self):
        new_mode = 'light' if self._mode == 'dark' else 'dark'
        self._apply_new_theme(self._seed, new_mode)

    def _apply_new_theme(self, seed: str, mode: str):
        self._seed = seed
        self._mode = mode
        self.root_widget.ids.theme_mode_btn.text = 'Dark' if mode == 'dark' else 'Light'
        UI.apply_theme(Theme(seed=self._seed, mode=self._mode))

    def open_color_picker(self):
        state = {'seed': self._seed, 'mode': self._mode}

        dialog_body = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(10),
        )

        picker = ColorPicker(size_hint=(1, 1))
        try:
            picker.hex_color = self._seed
        except Exception:
            pass

        def _on_picker_color(_instance, rgba):
            r, g, b = (int(round(c * 255)) for c in rgba[:3])
            state['seed'] = f'#{r:02X}{g:02X}{b:02X}'

        picker.bind(color=_on_picker_color)
        dialog_body.add_widget(picker)

        bar = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(44),
            spacing=dp(8),
        )

        btn_light = StyledButton(
            text='Light',
            style='tonal-button' if self._mode == 'light' else 'outlined-button',
            size_hint=(1, 1),
        )
        btn_dark = StyledButton(
            text='Dark',
            style='tonal-button' if self._mode == 'dark' else 'outlined-button',
            size_hint=(1, 1),
        )

        def _set_mode(mode_name: str):
            state['mode'] = mode_name
            btn_light.style = 'tonal-button' if mode_name == 'light' else 'outlined-button'
            btn_dark.style = 'tonal-button' if mode_name == 'dark' else 'outlined-button'

        btn_light.bind(on_release=lambda *_: _set_mode('light'))
        btn_dark.bind(on_release=lambda *_: _set_mode('dark'))

        popup = Popup(
            title='Выбор цвета и режима темы',
            content=dialog_body,
            size_hint=(0.85, 0.85),
        )

        btn_apply = StyledButton(
            text='Применить',
            style='button',
            size_hint=(1.2, 1),
        )

        def _apply(*_):
            self._apply_new_theme(state['seed'], state['mode'])
            popup.dismiss()

        btn_apply.bind(on_release=_apply)

        bar.add_widget(btn_light)
        bar.add_widget(btn_dark)
        bar.add_widget(btn_apply)
        dialog_body.add_widget(bar)

        popup.open()


if __name__ == '__main__':
    TabsKvDemoApp().run()
