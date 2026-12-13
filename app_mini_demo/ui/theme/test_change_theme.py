"""
Demo: all M3 button types in one theme, one line to set.

Includes an "Override priorities" section that verifies (visually and in
the console) the Android-style priority:
    widget kwargs / runtime  >  style  >  theme palette  >  fallback

Tracking is automatic: every Styled* widget registers itself, so
UI.apply_theme() recolors all of them without any factory calls.
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView

from ui_kit import *
from ui_kit.assets.style import Style


# === ONE LINE: change the seed here to see the whole UI recolor ===
BROWN = Theme(seed='brown', mode='light', name='brown')   # ← CSS 'brown' = #a52a2a
# For Material Brown, use: Theme(seed='#795548', mode='light', name='brown')

RED = (1.0, 0.0, 0.0, 1.0)
BLUE = (0.0, 0.0, 1.0, 1.0)
GREEN = (0.0, 0.8, 0.0, 1.0)


def approx(a, b, eps=0.01):
    if a is None or b is None:
        return a is b
    if len(a) != len(b):
        return False
    return all(abs(x - y) <= eps for x, y in zip(a, b))


class ButtonRow(BoxLayout):
    def __init__(self, label_text, style_name, **kwargs):
        super().__init__(
            orientation='horizontal',
            size_hint=(1, None),
            height=64,
            spacing=8,
            padding=[16, 8, 16, 8],
            **kwargs,
        )
        self.add_widget(StyledLabel(
            text=label_text,
            style='label',
            size_hint=(0.4, 1),
        ))
        self.add_widget(StyledButton(
            text=label_text,
            style=style_name,
            size_hint=(0.3, 1),
            allow_ripple=True,
        ))
        self.add_widget(StyledButton(
            text=label_text,
            style=style_name,
            size_hint=(0.3, 1),
            disabled=True,
        ))


class CaptionRow(BoxLayout):
    """Строка с подписью-описанием сценария над виджетом."""
    def __init__(self, caption: str, widget, **kwargs):
        super().__init__(
            orientation='vertical',
            size_hint=(1, None),
            height=96,
            spacing=4,
            padding=[16, 4, 16, 4],
            **kwargs,
        )
        cap = StyledLabel(
            text=caption,
            style='label',
            font_size=12,
            size_hint=(1, None),
            height=20,
        )
        cap.halign = 'left'
        cap.valign = 'middle'
        cap.bind(size=lambda w, *_: setattr(w, 'text_size', (w.width, None)))
        self.add_widget(cap)
        self.add_widget(widget)


class DemoApp(App):
    results: list[tuple[str, bool, str]] = []

    def build(self):
        UI.apply_theme(BROWN)   # ← applies to Window.clearcolor + Theme.shared

        # --- кастомный стиль: state-цвета через override ---
        Style.register('danger', {
            **Style.get('button'),
            'selected_color': 'error',
            'content_selected_color': 'on_error',
            'activated_border_color': 'error',
            'border_width': [2, 2, 2, 2],
        })

        root = BoxLayout(orientation='vertical', size_hint=(1, 1))
        scroll = ScrollView(size_hint=(1, 1))
        content = BoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            spacing=4,
            padding=[0, 16, 0, 16],
        )
        content.bind(minimum_height=content.setter('height'))

        # ==================================================================
        #  M3 Buttons
        # ==================================================================
        content.add_widget(StyledLabel(
            text='M3 Buttons (enabled / disabled)',
            style='title',
            size_hint=(1, None),
            height=48,
        ))

        rows = [
            ('Filled', 'button'),
            ('Tonal', 'tonal-button'),
            ('Outlined', 'outlined-button'),
            ('Text', 'text-button'),
            ('Elevated', 'elevated-button'),
        ]
        for label, style in rows:
            content.add_widget(ButtonRow(label, style))

        # ==================================================================
        #  Selected / Activated
        # ==================================================================
        content.add_widget(StyledLabel(
            text='Selected / Activated',
            style='title',
            size_hint=(1, None),
            height=48,
        ))

        selected_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=64,
            spacing=8,
            padding=[16, 8, 16, 8],
        )
        selected_row.add_widget(StyledButton(
            text='Normal', style='text-button',
            size_hint=(0.33, 1),
        ))
        selected_row.add_widget(StyledButton(
            text='Selected', style='text-button',
            size_hint=(0.33, 1), selected=True,
            allow_ripple=True,
        ))
        selected_row.add_widget(StyledButton(
            text='Activated', style='text-button',
            size_hint=(0.34, 1), activated=True,
        ))
        content.add_widget(selected_row)

        # ==================================================================
        #  Icon Button
        # ==================================================================
        content.add_widget(StyledLabel(
            text='Icon Button',
            style='title',
            size_hint=(1, None),
            height=48,
        ))
        icon_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=64,
            spacing=8,
            padding=[16, 8, 16, 8],
        )
        icon_row.add_widget(StyledButton(
            text='+', style='icon-button',
            size_hint=(None, None), size=(48, 48),
        ))
        icon_row.add_widget(StyledButton(
            text='+', style='icon-button',
            size_hint=(None, None), size=(48, 48),
            disabled=True,
        ))
        content.add_widget(icon_row)

        # ==================================================================
        #  OVERRIDE PRIORITIES
        # ==================================================================
        content.add_widget(StyledLabel(
            text='Override priorities (см. консоль)',
            style='title',
            size_hint=(1, None),
            height=48,
        ))

        # 1) kwargs переживают смену темы
        self.btn_kwargs = StyledButton(text='kwargs=red', color=RED)
        content.add_widget(CaptionRow(
            '1) kwargs color=red → смена темы, должен остаться RED',
            self.btn_kwargs,
        ))

        # 2) runtime setattr переживает refresh
        self.btn_runtime = StyledButton(text='runtime=blue')
        self.btn_runtime.color = BLUE
        content.add_widget(CaptionRow(
            '2) runtime .color=blue → refresh(), должен остаться BLUE',
            self.btn_runtime,
        ))

        # 3) clear_override возвращает стиль/тему
        self.btn_clear = StyledButton(text='clear_override')
        self.btn_clear.color = GREEN
        content.add_widget(CaptionRow(
            '3) runtime=green → clear_override + refresh, станет из темы',
            self.btn_clear,
        ))

        # 4) style selected_color = error
        self.btn_style = StyledButton(text='danger selected', style='danger')
        self.btn_style.selected = True
        content.add_widget(CaptionRow(
            '4) style="danger" selected → слой = palette["error"]',
            self.btn_style,
        ))

        # 5) kwargs > style
        self.btn_kwargs_vs_style = StyledButton(
            text='kwargs>style', style='danger', color=BLUE,
        )
        content.add_widget(CaptionRow(
            '5) style="danger" + kwargs color=blue → BLUE',
            self.btn_kwargs_vs_style,
        ))

        # 6) content_selected_color override (текст при selected)
        self.btn_on_selected = StyledButton(
            text='on_error text', style='danger',
        )
        self.btn_on_selected.selected = True
        content.add_widget(CaptionRow(
            '6) style="danger" selected → текст = palette["on_error"]',
            self.btn_on_selected,
        ))

        # 7) activated_border_color override
        self.btn_border = StyledButton(text='border error', style='danger')
        self.btn_border.activated = True
        content.add_widget(CaptionRow(
            '7) style="danger" activated → border = palette["error"]',
            self.btn_border,
        ))

        # 8) StyledLabel kwargs
        self.label_kwargs = StyledLabel(text='label kwargs=green', color=GREEN)
        content.add_widget(CaptionRow(
            '8) StyledLabel color=green → смена темы, остаётся GREEN',
            self.label_kwargs,
        ))

        # 9) StyledTextInput kwargs
        self.input_kwargs = StyledTextInput(text='input kwargs=red', color=RED)
        content.add_widget(CaptionRow(
            '9) StyledTextInput color=red → foreground = RED',
            self.input_kwargs,
        ))

        scroll.add_widget(content)
        root.add_widget(scroll)

        Clock.schedule_once(self._run_checks, 0.3)
        return root

    # ------------------------------------------------------------------ #
    #  Checks
    # ------------------------------------------------------------------ #
    def _record(self, name: str, ok: bool, detail: str):
        self.results.append((name, ok, detail))
        mark = 'OK  ' if ok else 'FAIL'
        print(f'[{mark}] {name}: {detail}')

    def _run_checks(self, dt):
        print('\n=== Override checks ===')
        before = tuple(self.btn_kwargs.color)
        # смена темы — проверяем, что kwargs переживут
        UI.apply_theme(Theme(seed='#006495', mode='dark', name='dark'))
        Clock.schedule_once(lambda *_: self._check_after_theme(before), 0.1)

    def _check_after_theme(self, before_kwargs_color):
        theme = Theme.shared

        # 1. kwargs пережили смену темы
        after = tuple(self.btn_kwargs.color)
        self._record(
            'kwargs color survives theme change',
            approx(after, RED),
            f'before={before_kwargs_color} after={after}',
        )

        # 2. runtime setattr переживает refresh
        self.btn_runtime.refresh(theme, force=True)
        self._record(
            'runtime .color survives refresh',
            approx(tuple(self.btn_runtime.color), BLUE),
            f'color={tuple(self.btn_runtime.color)}',
        )

        # 3. clear_override -> стиль/тема
        self.btn_clear.clear_override('color')
        self.btn_clear.refresh(theme, force=True)
        theme_color = theme.palette.get('on_primary')
        self._record(
            'clear_override restores theme color',
            theme_color is not None
            and approx(tuple(self.btn_clear.color), tuple(theme_color)),
            f'color={tuple(self.btn_clear.color)} '
            f'theme.on_primary={theme_color}',
        )

        # 4. style selected_color = error
        theme_error = theme.palette.get('error')
        self._record(
            'style selected_color = palette[error]',
            theme_error is not None
            and approx(tuple(self.btn_style.selected_color), tuple(theme_error)),
            f'selected_color={tuple(self.btn_style.selected_color)} '
            f'theme.error={theme_error}',
        )

        # 5. kwargs > style
        self._record(
            'kwargs color > style color',
            approx(tuple(self.btn_kwargs_vs_style.color), BLUE),
            f'color={tuple(self.btn_kwargs_vs_style.color)}',
        )

        # 6. content_selected_color override — проверяем итоговый цвет контента
        self.btn_on_selected.selected = True
        actual_content = self.btn_on_selected._state_content_color()
        theme_on_error = theme.palette.get('on_error')
        self._record(
            'style content_selected_color = palette[on_error]',
            theme_on_error is not None
            and approx(tuple(actual_content), tuple(theme_on_error)),
            f'_state_content_color()={tuple(actual_content)} '
            f'theme.on_error={theme_on_error}',
        )

        # 7. activated_border_color override
        self._record(
            'style activated_border_color = palette[error]',
            theme_error is not None
            and approx(tuple(self.btn_border.activated_border_color),
                       tuple(theme_error)),
            f'activated_border_color={tuple(self.btn_border.activated_border_color)}',
        )

        # 8. StyledLabel kwargs
        self._record(
            'StyledLabel kwargs color survives theme change',
            approx(tuple(self.label_kwargs.color), GREEN),
            f'color={tuple(self.label_kwargs.color)}',
        )

        # 9. StyledTextInput kwargs
        self._record(
            'StyledTextInput kwargs color survives theme change',
            approx(tuple(self.input_kwargs.foreground_color), RED),
            f'foreground={tuple(self.input_kwargs.foreground_color)}',
        )

        total = len(self.results)
        passed = sum(1 for _, ok, _ in self.results if ok)
        print(f'\n=== {passed}/{total} passed ===\n')

        # Возвращаем исходную тему, чтобы окно не оставалось тёмным
        UI.apply_theme(BROWN)


if __name__ == '__main__':
    DemoApp().run()