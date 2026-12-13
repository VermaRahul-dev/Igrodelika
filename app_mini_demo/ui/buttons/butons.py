# buutons.py
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.colorpicker import ColorPicker
from kivy.uix.popup import Popup

from ui_kit import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui_kit.assets.style import Style
from ui_kit.widgets.layouts import StyledScrollView
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from ui_kit.widgets.tabs import StyledTabView


class ButtonsShowcaseApp(App):
    def build(self):
        self._seed = '#6750A4'
        self._mode = 'light'

        UI.load_theme('soviet_enamel', mode='light')


        Style.register('danger', {
            **Style.get('button'),
            'selected_color': 'error',
            'content_selected_color': 'on_error',
            'activated_border_color': 'error',
            'border_width': 2,
        })

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_hint=(1, 1),
        )

        # Bottom status & theme toolbar
        bottom_bar = StyledToolBar(
            height=dp(48),
            border_width=list((0, dp(1), 0, 0)),
            tool_action=self._on_tool_action,
        )
        self.status_label = bottom_bar.add_text('Active tab: Enabled Buttons', fill=True)
        bottom_bar.add_divider()

        self.theme_mode_btn = bottom_bar.add_tool(
            'Light',
            icon='theme-light-dark',
            tool_id='toggle_theme',
            style='outlined-button',
        )
        bottom_bar.add_tool(
            'Seed Color',
            icon='palette',
            tool_id='pick_color',
            style='outlined-button',
        )

        # Desktop IDE tabs without close buttons
        self.tab_view = StyledTabView(
            indicator_style='ide',
            tab_mode='scrollable',
            tab_position='top',
            closable=False,
            tab_height=dp(40),
            size_hint=(1, 1),
            tab_change_callback=self._on_tab_changed,
        )

        self._tab_names = ('Enabled Buttons', 'Disabled Buttons', 'Icon Gravity')
        self.tab_view.add_tab(self._build_enabled_tab(), title='Enabled Buttons', icon='gesture-tap-button')
        self.tab_view.add_tab(self._build_disabled_tab(), title='Disabled Buttons', icon='cancel')
        self.tab_view.add_tab(self._build_gravity_tab(), title='Icon Gravity', icon='image-outline')

        root.add_widget(self.tab_view)
        root.add_widget(bottom_bar)

        #UI.apply_theme(Theme(seed=self._seed, mode=self._mode))
        return root

    def _on_tab_changed(self, index: int):
        if 0 <= index < len(self._tab_names):
            self.status_label.text = f'Active tab: {self._tab_names[index]}'

    def _on_tool_action(self, tool_id: str):
        if tool_id == 'toggle_theme':
            theme = UI.switch_mode()
            if theme is not None:
                self.theme_mode_btn.text = 'Light' if theme.mode == 'light' else 'Dark'
        elif tool_id == 'pick_color':
            self._open_color_picker()

    def _section_title(self, text: str) -> StyledLabel:
        return StyledLabel(
            text=text,
            style='title',
            color='on_surface',
            size_x='fill',
            size_y=40,
        )

    def _make_scroll_page(self):
        scroll = StyledScrollView(style='', size_x='fill', size_y='fill', do_scroll_x=False)
        content = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=8,
            padding=list((16, 16)),
        )
        scroll.add_widget(content)
        return scroll, content

    # ------------------------------------------------------------------ #
    #  Tab 1: Enabled Buttons & States
    # ------------------------------------------------------------------ #

    def _build_enabled_tab(self):
        scroll, content = self._make_scroll_page()

        content.add_widget(self._section_title('1. M3 Base Button Styles'))
        row_m3 = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=52, spacing=8,
        )
        for label, style_name in [
            ('Filled', 'button'),
            ('Tonal', 'tonal-button'),
            ('Outlined', 'outlined-button'),
            ('Text', 'text-button'),
            ('Elevated', 'elevated-button'),
        ]:
            row_m3.add_widget(StyledButton(
                text=label, style=style_name, size_x='20%', size_y='fill', allow_ripple=True,
                on_release=lambda btn, s=style_name: setattr(
                    self.status_label, 'text', f'Clicked: {btn.text} (style={s!r})'
                ),
            ))
        content.add_widget(row_m3)

        content.add_widget(self._section_title('2. Selection & Activation States'))
        row_states = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=52, spacing=8,
        )
        row_states.add_widget(StyledButton(
            text='Normal', style='text-button', size_x='33%', size_y='fill', allow_ripple=True,
        ))
        row_states.add_widget(StyledButton(
            text='Selected', style='text-button', size_x='33%', size_y='fill', selected=True, allow_ripple=True,
        ))
        row_states.add_widget(StyledButton(
            text='Activated', style='text-button', size_x='34%', size_y='fill', activated=True, allow_ripple=True,
        ))
        content.add_widget(row_states)

        content.add_widget(self._section_title('3. Icon & Round Buttons'))
        row_icons = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=56, spacing=12,
        )
        row_icons.add_widget(StyledButton(
            icon='plus', style='icon-button', size_x=48, size_y=48, allow_ripple=True,
            on_release=lambda *_: setattr(self.status_label, 'text', 'Clicked: Icon Button'),
        ))
        row_icons.add_widget(StyledButton(
            icon='cog', style='round-button', size_x=48, size_y=48, allow_ripple=True, icon_gravity='center',
            on_release=lambda *_: setattr(self.status_label, 'text', 'Clicked: Round Button'),
        ))
        content.add_widget(row_icons)

        content.add_widget(self._section_title('4. Custom Colors & Registered Style (danger)'))
        row_custom = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=52, spacing=8,
        )
        row_custom.add_widget(StyledButton(
            text='Custom BG + Text', background_color=(0.85, 0.30, 0.30, 1), color=(1, 1, 1, 1),
            size_x='25%', size_y='fill', allow_ripple=True,
        ))
        row_custom.add_widget(StyledButton(
            text='Border Only', style='text-button', border_width=2, border_color=(0.20, 0.50, 0.90, 1),
            size_x='25%', size_y='fill', allow_ripple=True,
        ))
        row_custom.add_widget(StyledButton(
            text='Danger Selected', style='danger', selected=True,
            size_x='25%', size_y='fill', allow_ripple=True,
        ))
        row_custom.add_widget(StyledButton(
            text='Danger Activated', style='danger', activated=True,
            size_x='25%', size_y='fill', allow_ripple=True,
        ))
        content.add_widget(row_custom)

        return scroll
    # ------------------------------------------------------------------ #
    #  Tab 2: Disabled Buttons & Container Inheritance
    # ------------------------------------------------------------------ #

    def _build_disabled_tab(self):
        scroll, content = self._make_scroll_page()

        content.add_widget(self._section_title('1. Disabled M3 Button Styles'))
        row_m3 = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=52, spacing=8,
        )
        for label, style_name in [
            ('Filled', 'button'),
            ('Tonal', 'tonal-button'),
            ('Outlined', 'outlined-button'),
            ('Text', 'text-button'),
            ('Elevated', 'elevated-button'),
        ]:
            row_m3.add_widget(StyledButton(
                text=label, style=style_name, size_x='20%', size_y='fill', disabled=True,
            ))
        content.add_widget(row_m3)

        content.add_widget(self._section_title('2. Disabled Container (children inherit disabled state)'))
        disabled_box = StyledBoxLayout(
            orientation='horizontal',
            style='panel',
            size_x='fill',
            size_y=68,
            spacing=8,
            padding=list((12, 8)),
            disabled=True,
        )
        disabled_box.add_widget(StyledButton(
            text='Inside Disabled (Filled)', style='button', size_x='50%', size_y='fill',
        ))
        disabled_box.add_widget(StyledButton(
            text='Inside Disabled (Tonal)', style='tonal-button', size_x='50%', size_y='fill',
        ))
        content.add_widget(disabled_box)

        content.add_widget(self._section_title('3. Disabled Icon, Round & Danger Buttons'))
        row_other = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=56, spacing=12,
        )
        row_other.add_widget(StyledButton(
            icon='plus', style='icon-button', size_x=48, size_y=48, disabled=True,
        ))
        row_other.add_widget(StyledButton(
            icon='cog', style='round-button', size_x=48, size_y=48, icon_gravity='center', disabled=True,
        ))
        row_other.add_widget(StyledButton(
            text='Danger Disabled', style='danger', size_x=180, size_y=48, disabled=True,
        ))
        content.add_widget(row_other)

        return scroll

    # ------------------------------------------------------------------ #
    #  Tab 3: Icon Gravity & Fallback Resolution
    # ------------------------------------------------------------------ #

    def _build_gravity_tab(self):
        scroll, content = self._make_scroll_page()

        content.add_widget(self._section_title('1. Horizontal Gravity (left / right)'))
        row_horiz = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=56, spacing=12,
        )
        row_horiz.add_widget(StyledButton(
            text='Icon Left',
            icon='cloud',
            icon_gravity='left',
            style='button',
            spacing='8dp',
            padding=('16dp', '10dp'),
            on_release=lambda btn: self._log_gravity(btn, 'left'),
        ))
        row_horiz.add_widget(StyledButton(
            text='Icon Right',
            icon='arrow-right',
            icon_gravity='right',
            style='tonal-button',
            spacing='8dp',
            padding=('16dp', '10dp'),
            on_release=lambda btn: self._log_gravity(btn, 'right'),
        ))
        content.add_widget(row_horiz)

        content.add_widget(self._section_title('2. Vertical Gravity (top / bottom)'))
        row_vert = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=84, spacing=12,
        )
        row_vert.add_widget(StyledButton(
            text='Icon Top',
            icon='folder-open-outline',
            icon_gravity='top',
            icon_size='28dp',
            style='outlined-button',
            spacing='6dp',
            padding=('20dp', '10dp'),
            on_release=lambda btn: self._log_gravity(btn, 'top'),
        ))
        row_vert.add_widget(StyledButton(
            text='Icon Bottom',
            icon='download-outline',
            icon_gravity='bottom',
            icon_size='28dp',
            style='elevated-button',
            spacing='6dp',
            padding=('20dp', '10dp'),
            on_release=lambda btn: self._log_gravity(btn, 'bottom'),
        ))
        content.add_widget(row_vert)

        content.add_widget(self._section_title('3. Center Gravity & Fallback Glyph'))
        row_center = StyledBoxLayout(
            orientation='horizontal', style='', size_x='fill', size_y=56, spacing=12,
        )
        row_center.add_widget(StyledButton(
            text='',
            icon='cog',
            icon_gravity='center',
            icon_size='24dp',
            style='icon-button',
            padding='12dp',
            on_release=lambda btn: self._log_gravity(btn, 'center'),
        ))
        row_center.add_widget(StyledButton(
            text='Unknown Icon (Fallback)',
            icon='non_existent_icon_name',
            icon_gravity='left',
            style='text-button',
            spacing='8dp',
            padding=('12dp', '10dp'),
            on_release=lambda btn: self._log_gravity(btn, 'fallback'),
        ))
        content.add_widget(row_center)

        return scroll

    def _log_gravity(self, btn, gravity_name: str):
        self.status_label.text = f'Clicked: icon_gravity={gravity_name!r}, text={btn.text!r}'

    # ------------------------------------------------------------------ #
    #  Theme & Seed Color Picker
    # ------------------------------------------------------------------ #

    def _apply_new_theme(self, seed: str, mode: str):
        self._seed = seed
        self._mode = mode
        self.theme_mode_btn.text = 'Light' if mode == 'light' else 'Dark'
        UI.apply_theme(Theme(seed=self._seed, mode=self._mode))

    def _open_color_picker(self):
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
            title='Choose Seed Color & Theme Mode',
            content=dialog_body,
            size_hint=(0.85, 0.85),
        )

        btn_apply = StyledButton(
            text='Apply',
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
    ButtonsShowcaseApp().run()
