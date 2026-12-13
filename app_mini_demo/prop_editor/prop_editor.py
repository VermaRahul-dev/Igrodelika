"""
Demo: StyledPropertyEditor with live target preview, theme switching,
collapsible sections, and typed editors.
"""
from __future__ import annotations

import json

from kivy.app import App
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from ui_kit import *
from ui_kit.widgets.layouts import StyledScrollView
from ui_kit.widgets.property_editor.styled_property_editor import StyledPropertyEditor


LIGHT_THEME = Theme(seed='purple', mode='light', name='demo_light')
DARK_THEME = Theme(seed='purple', mode='dark', name='demo_dark')


class PropertyEditorDemoRoot(StyledBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(
            orientation='vertical',
            padding=dp(12),
            spacing=dp(10),
            style='',
            auto_size=False,
            **kwargs,
        )
        self._is_dark = False
        self._custom_accent: tuple[float, float, float, float] | None = None

        # --- Верхняя панель: переключение темы ---
        top_bar = BoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(40), spacing=dp(8))
        top_bar.add_widget(StyledLabel(
            text='Инспектор свойств',
            style='title',
            auto_translate=False,
            size_hint=(1, 1),
        ))
        self.theme_btn = StyledButton(
            text='Тёмная тема',
            style='tonal-button',
            auto_translate=False,
            size_hint=(None, 1),
            width=dp(130),
            on_release=self._toggle_theme,
        )
        top_bar.add_widget(self.theme_btn)
        self.add_widget(top_bar)

        # --- Карточка живого предпросмотра (реагирует на свойства ниже) ---
        self.preview_card = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            height=dp(96),
            padding=dp(12),
            spacing=dp(4),
            style='card',
            auto_size=False,
        )
        self.preview_title = StyledLabel(
            text='Моя панель',
            style='title',
            auto_translate=False,
            size_hint=(1, None),
            height=dp(32),
        )
        self.preview_meta = StyledLabel(
            text='Режим: Авто | Порог: 42.5 | Повторы: 3',
            style='body-small',
            auto_translate=False,
            size_hint=(1, None),
            height=dp(24),
        )
        self.preview_card.add_widget(self.preview_title)
        self.preview_card.add_widget(self.preview_meta)
        self.add_widget(self.preview_card)

        # --- Прокручиваемый инспектор свойств ---
        scroll = StyledScrollView(
            size_hint=(1, 1),
            do_scroll_x=False,
            scroll_timeout=180,
            style='',
        )
        self.editor = StyledPropertyEditor(auto_translate=False)

        # Секция 1: Внешний вид
        self.editor.add_section('Внешний вид', icon='palette', collapsed=False)
        self.editor.add_property('title', 'Заголовок', 'Моя панель', kind='text')
        self.editor.add_property('visible', 'Видимость карточки', True, kind='bool')
        self.editor.add_property(
            'opacity', 'Прозрачность', 1.0, kind='range',
            min_val=0.1, max_val=1.0, step=0.05,
        )
        self.editor.add_property(
            'font_size', 'Размер заголовка', 18, kind='range',
            min_val=12, max_val=28, step=1,
        )
        self.editor.add_property(
            'accent', 'Цвет текста', (0.4, 0.31, 0.64, 1.0), kind='color',
        )

        # Секция 2: Поведение и параметры
        self.editor.add_section('Поведение', icon='cog', collapsed=False)
        self.editor.add_property(
            'mode', 'Режим работы', 'Авто', kind='choice',
            options=['Авто', 'Ручной', 'Отладка'],
        )
        self.editor.add_property('threshold', 'Порог срабатывания', 42.5, kind='float')
        self.editor.add_property('retries', 'Число повторов', 3, kind='int')
        self.editor.add_property('enabled', 'Активен', True, kind='bool')
        self.editor.add_property('comment', 'Заметка', 'Готово к работе', kind='text')

        self.editor.value_changed = self._on_value_changed
        scroll.add_widget(self.editor)
        self.add_widget(scroll)

        # --- Нижняя панель действий ---
        actions = BoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(42), spacing=dp(8))
        actions.add_widget(StyledButton(
            text='Вывести JSON',
            style='button',
            auto_translate=False,
            size_hint=(0.5, 1),
            on_release=self._dump_values,
        ))
        actions.add_widget(StyledButton(
            text='Сбросить',
            style='outlined-button',
            auto_translate=False,
            size_hint=(0.5, 1),
            on_release=self._reset_values,
        ))
        self.add_widget(actions)

    def _apply_preview_opacity(self, alpha: float) -> None:
        alpha = max(0.0, min(1.0, float(alpha)))
        self.preview_card.opacity = alpha
        self.preview_title.opacity = alpha
        self.preview_meta.opacity = alpha
        if self._custom_accent is not None:
            r, g, b, a = self._custom_accent
            self.preview_title.color = (r, g, b, a * alpha)

    def _toggle_theme(self, *_args):
        self._is_dark = not self._is_dark
        UI.apply_theme(DARK_THEME if self._is_dark else LIGHT_THEME)
        self.theme_btn.text = 'Светлая тема' if self._is_dark else 'Тёмная тема'

    def _on_value_changed(self, key: str, value):
        print(f'[{key}] -> {value!r}')

        if key == 'title':
            self.preview_title.text = str(value)
        elif key == 'visible':
            target_alpha = float(self.editor.get_value('opacity', 1.0)) if value else 0.15
            self._apply_preview_opacity(target_alpha)
        elif key == 'opacity':
            if self.editor.get_value('visible', True):
                self._apply_preview_opacity(float(value))
        elif key == 'font_size':
            self.preview_title.font_size = dp(int(value))
        elif key == 'accent':
            self._custom_accent = tuple(value)
            r, g, b, a = self._custom_accent
            self.preview_title.color = (r, g, b, a * self.preview_card.opacity)

        # Обновляем строку состояния в превью
        mode = self.editor.get_value('mode', 'Авто')
        threshold = self.editor.get_value('threshold', 42.5)
        retries = self.editor.get_value('retries', 3)
        self.preview_meta.text = f'Режим: {mode} | Порог: {threshold} | Повторы: {retries}'

    def _dump_values(self, *_args):
        data = {
            k: list(v) if isinstance(v, tuple) else v
            for k, v in self.editor._values.items()
        }
        print('\n--- Current Property Values ---')
        print(json.dumps(data, ensure_ascii=False, indent=2))

    def _reset_values(self, *_args):
        self._custom_accent = None
        defaults = {
            'title': 'Моя панель',
            'visible': True,
            'opacity': 1.0,
            'font_size': 18,
            'accent': (0.4, 0.31, 0.64, 1.0),
            'mode': 'Авто',
            'threshold': 42.5,
            'retries': 3,
            'enabled': True,
            'comment': 'Готово к работе',
        }
        for k, v in defaults.items():
            self.editor.set_value(k, v)
            self._on_value_changed(k, v)


class PropertyEditorDemoApp(App):
    def build(self):
        Window.size = (460, 720)
        UI.apply_theme(LIGHT_THEME)
        return PropertyEditorDemoRoot()


if __name__ == '__main__':
    PropertyEditorDemoApp().run()
