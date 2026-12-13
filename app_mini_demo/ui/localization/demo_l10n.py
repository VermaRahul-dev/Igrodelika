"""
Demo: live localization switching (dynamic tr_args, pluralization,
and lazy _tr_dirty updates for hidden widgets).
"""
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from ui_kit import *
from ui_kit.widgets.layouts import StyledScrollView
from asset_kit.manager.asset_manager import AssetManager


BROWN = Theme(seed='brown', mode='light', name='brown')


class LocalizationDemoApp(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._item_count = 1

        mgr = AssetManager.default()
        mgr.load_lang('ui1')

    def _set_lang(self, lang: str):
        AssetManager.default().lang = lang
        for code, btn in self.lang_buttons.items():
            btn.selected = (code == lang)

    def _change_count(self, delta: int | None):
        self._item_count = 0 if delta is None else self._item_count + delta
        self.plural_label.tr_count = self._item_count
        self.coins_label.tr_count = self._item_count

    def _toggle_lazy_box(self, *_):
        is_visible = self.lazy_card.opacity > 0
        self.lazy_card.opacity = 0.0 if is_visible else 1.0

    def build(self):
        UI.apply_theme(BROWN)

        root = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, 1),
            style='',
            auto_size=False,
        )

        scroll = StyledScrollView(
            size_hint=(1, 1),
            style='',
            do_scroll_x=False,
        )

        content = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            spacing=8,
            padding=[dp(16), dp(16), dp(16), dp(16)],
            style='',
            auto_size=False,
        )
        content.bind(minimum_height=content.setter('height'))

        # --- Header ---
        content.add_widget(StyledLabel(
            text='demo.title',
            style='headline',
            size_hint=(1, None),
            height=dp(40),
        ))
        content.add_widget(StyledLabel(
            text='demo.subtitle',
            style='body',
            size_hint=(1, None),
            height=dp(28),
        ))

        # --- Section 1: Language Switcher ---
        content.add_widget(StyledLabel(
            text='demo.sec_lang',
            style='title',
            size_hint=(1, None),
            height=dp(44),
        ))

        lang_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(52),
            spacing=8,
        )
        self.lang_buttons: dict[str, StyledButton] = {}
        languages = [
            ('ru', 'Русский (RU)'),
            ('en', 'English (EN)'),
            ('zh', '中文 (ZH)'),
            ('hi', 'हिन्दी (HI)'),
        ]
        for code, title in languages:
            btn = StyledButton(
                text=title,
                auto_translate=False,
                style='tonal-button',
                size_hint=(0.25, 1),
                selected=(code == 'ru'),
                allow_ripple=True,
                on_release=lambda *_, c=code: self._set_lang(c),
            )
            self.lang_buttons[code] = btn
            lang_row.add_widget(btn)

        content.add_widget(lang_row)

        content.add_widget(StyledLabel(
            text='demo.greeting',
            tr_args={'user': 'Commander'},
            style='body',
            size_hint=(1, None),
            height=dp(36),
        ))

        # --- Section 2: Pluralization & Dynamic Args ---
        content.add_widget(StyledLabel(
            text='demo.sec_plural',
            style='title',
            size_hint=(1, None),
            height=dp(44),
        ))

        self.plural_label = StyledLabel(
            text='demo.items_count',
            tr_count=self._item_count,
            color='on_primary_container',
            style='body',
            size_hint=(1, None),
            height=dp(36),
        )
        content.add_widget(self.plural_label)

        counter_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(52),
            spacing=12,
        )
        counter_row.add_widget(StyledButton(
            text='demo.btn_add',
            style='button',
            size_hint=(0.6, 1),
            allow_ripple=True,
            on_release=lambda *_: self._change_count(1),
        ))
        counter_row.add_widget(StyledButton(
            text='demo.btn_reset',
            style='outlined-button',
            size_hint=(0.4, 1),
            allow_ripple=True,
            on_release=lambda *_: self._change_count(None),
        ))
        content.add_widget(counter_row)

        # --- Section 3: Lazy _tr_dirty demonstration ---
        content.add_widget(StyledLabel(
            text='demo.sec_lazy',
            style='title',
            size_hint=(1, None),
            height=dp(44),
        ))

        content.add_widget(StyledButton(
            text='demo.btn_toggle_hidden',
            style='elevated-button',
            size_hint=(1, None),
            height=dp(52),
            allow_ripple=True,
            on_release=self._toggle_lazy_box,
        ))

        self.lazy_card = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            height=dp(64),
            padding=[dp(16), dp(8), dp(16), dp(8)],
            style='card',
            auto_size=False,
            opacity=0.0,
        )
        self.lazy_card.add_widget(StyledLabel(
            text='demo.lazy_text',
            style='label',
            size_hint=(1, 1),
        ))
        content.add_widget(self.lazy_card)

        # --- Section 4: Built-in UI & Game Keys ---
        content.add_widget(StyledLabel(
            text='game.settings.title',
            style='title',
            size_hint=(1, None),
            height=dp(44),
        ))

        self.coins_label = StyledLabel(
            text='game.hud.coins',
            tr_count=self._item_count,
            style='body',
            size_hint=(1, None),
            height=dp(32),
        )
        content.add_widget(self.coins_label)

        builtin_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(52),
            spacing=12,
        )
        builtin_row.add_widget(StyledButton(
            text='game.menu.play',
            style='button',
            size_hint=(0.34, 1),
            allow_ripple=True,
        ))
        builtin_row.add_widget(StyledButton(
            text='game.menu.settings',
            style='tonal-button',
            size_hint=(0.33, 1),
            allow_ripple=True,
        ))
        builtin_row.add_widget(StyledButton(
            text='common.save',
            style='outlined-button',
            size_hint=(0.33, 1),
            allow_ripple=True,
        ))
        content.add_widget(builtin_row)

        scroll.add_widget(content)
        root.add_widget(scroll)
        return root


if __name__ == '__main__':
    LocalizationDemoApp().run()
