"""
Demo: all M3 button types built from a KV string.

KV classes are looked up via Kivy Factory; Styled* modules register
themselves with Factory.register(), so no #:import is needed here —
`from ui import *` is enough to load the modules once.

Python only:
- configures the theme (BROWN) and registers the custom 'danger' style;
- passes RED/BLUE/GREEN constants into KV via app.RED / app.BLUE / app.GREEN;
- runs the same override-priority checks as sand_buttons.py;
- restores the theme at the end.

Tracking is automatic: every Styled* widget registers itself, so
UI.apply_theme() recolors all of them (KV-created included).
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder

from ui_kit import *
from ui_kit.assets.style import Style


# === ONE LINE: change the seed here to see the whole UI recolor ===
BROWN = Theme(seed='brown', mode='light', name='brown')

RED = (1.0, 0.0, 0.0, 1.0)
BLUE = (0.0, 0.0, 1.0, 1.0)
GREEN = (0.0, 0.8, 0.0, 1.0)


def approx(a, b, eps=0.01):
    if a is None or b is None:
        return a is b
    if len(a) != len(b):
        return False
    return all(abs(x - y) <= eps for x, y in zip(a, b))


KV = """
<ButtonRow@BoxLayout>:
    orientation: 'horizontal'
    size_hint: (1, None)
    height: 64
    spacing: 8
    padding: [16, 8, 16, 8]
    label_text: ''
    style_name: ''
    StyledLabel:
        text: root.label_text
        style: 'label'
        size_hint: (0.4, 1)
    StyledButton:
        text: root.label_text
        style: root.style_name
        size_hint: (0.3, 1)
        allow_ripple: True
    StyledButton:
        text: root.label_text
        style: root.style_name
        size_hint: (0.3, 1)
        disabled: True

<CaptionRow@BoxLayout>:
    orientation: 'vertical'
    size_hint: (1, None)
    height: 96
    spacing: 4
    padding: [16, 4, 16, 4]
    caption: ''
    StyledLabel:
        text: root.caption
        style: 'label'
        font_size: 12
        size_hint: (1, None)
        height: 20
        halign: 'left'
        valign: 'middle'
        text_size: self.width, None

<DemoRoot@BoxLayout>:
    orientation: 'vertical'
    size_hint: (1, 1)

    ScrollView:
        size_hint: (1, 1)

        BoxLayout:
            orientation: 'vertical'
            size_hint: (1, None)
            spacing: 4
            padding: [0, 16, 0, 16]
            height: self.minimum_height

            # --- M3 buttons ---
            StyledLabel:
                text: 'M3 Buttons (enabled / disabled)'
                style: 'title'
                size_hint: (1, None)
                height: 48

            ButtonRow:
                label_text: 'Filled'
                style_name: 'button'
            ButtonRow:
                label_text: 'Tonal'
                style_name: 'tonal-button'
            ButtonRow:
                label_text: 'Outlined'
                style_name: 'outlined-button'
            ButtonRow:
                label_text: 'Text'
                style_name: 'text-button'
            ButtonRow:
                label_text: 'Elevated'
                style_name: 'elevated-button'

            # --- Selected / Activated ---
            StyledLabel:
                text: 'Selected / Activated'
                style: 'title'
                size_hint: (1, None)
                height: 48

            BoxLayout:
                orientation: 'horizontal'
                size_hint: (1, None)
                height: 64
                spacing: 8
                padding: [16, 8, 16, 8]
                StyledButton:
                    text: 'Normal'
                    style: 'text-button'
                    size_hint: (0.33, 1)
                StyledButton:
                    text: 'Selected'
                    style: 'text-button'
                    size_hint: (0.33, 1)
                    selected: True
                    allow_ripple: True
                StyledButton:
                    text: 'Activated'
                    style: 'text-button'
                    size_hint: (0.34, 1)
                    activated: True

            # --- Icon Button ---
            StyledLabel:
                text: 'Icon Button'
                style: 'title'
                size_hint: (1, None)
                height: 48

            BoxLayout:
                orientation: 'horizontal'
                size_hint: (1, None)
                height: 64
                spacing: 8
                padding: [16, 8, 16, 8]
                StyledButton:
                    text: '+'
                    style: 'icon-button'
                    size_hint: (None, None)
                    size: (48, 48)
                StyledButton:
                    text: '+'
                    style: 'icon-button'
                    size_hint: (None, None)
                    size: (48, 48)
                    disabled: True

            # --- Override priorities ---
            StyledLabel:
                text: 'Override priorities (см. консоль)'
                style: 'title'
                size_hint: (1, None)
                height: 48

            CaptionRow:
                caption: '1) kwargs color=red → смена темы, должен остаться RED'
                StyledButton:
                    id: btn_kwargs
                    text: 'kwargs=red'
                    color: app.RED

            CaptionRow:
                caption: '2) runtime .color=blue → refresh(), должен остаться BLUE'
                StyledButton:
                    id: btn_runtime
                    text: 'runtime=blue'
                    color: app.BLUE

            CaptionRow:
                caption: '3) runtime=green → clear_override + refresh, станет из темы'
                StyledButton:
                    id: btn_clear
                    text: 'clear_override'
                    color: app.GREEN

            CaptionRow:
                caption: '4) style="danger" selected → слой = palette["error"]'
                StyledButton:
                    id: btn_style
                    text: 'danger selected'
                    style: 'danger'
                    selected: True

            CaptionRow:
                caption: '5) style="danger" + kwargs color=blue → BLUE'
                StyledButton:
                    id: btn_kwargs_vs_style
                    text: 'kwargs>style'
                    style: 'danger'
                    color: app.BLUE

            CaptionRow:
                caption: '6) style="danger" selected → текст = palette["on_error"]'
                StyledButton:
                    id: btn_on_selected
                    text: 'on_error text'
                    style: 'danger'
                    selected: True

            CaptionRow:
                caption: '7) style="danger" activated → border = palette["error"]'
                StyledButton:
                    id: btn_border
                    text: 'border error'
                    style: 'danger'
                    activated: True

            CaptionRow:
                caption: '8) StyledLabel color=green → смена темы, остаётся GREEN'
                StyledLabel:
                    id: label_kwargs
                    text: 'label kwargs=green'
                    color: app.GREEN

            CaptionRow:
                caption: '9) StyledTextInput color=red → foreground = RED'
                StyledTextInput:
                    id: input_kwargs
                    text: 'input kwargs=red'
                    color: app.RED
"""


class DemoApp(App):
    # exposed to KV as app.RED / app.BLUE / app.GREEN
    RED = RED
    BLUE = BLUE
    GREEN = GREEN

    results: list[tuple[str, bool, str]] = []

    def build(self):
        UI.apply_theme(BROWN)

        # --- custom style: state colours via overrides ---
        Style.register('danger', {
            **Style.get('button'),
            'selected_color': 'error',
            'content_selected_color': 'on_error',
            'activated_border_color': 'error',
            'border_width': [2, 2, 2, 2],
        })

        Builder.load_string(KV)
        # Build the DemoRoot instance from the template defined above.
        return Builder.load_string("DemoRoot:")

    # ------------------------------------------------------------------ #
    #  Checks
    # ------------------------------------------------------------------ #
    def _record(self, name: str, ok: bool, detail: str):
        self.results.append((name, ok, detail))
        mark = 'OK  ' if ok else 'FAIL'
        print(f'[{mark}] {name}: {detail}')

    def on_start(self):
        # widgets are in the tree now; run checks after first frame
        Clock.schedule_once(self._run_checks, 0.3)

    def _run_checks(self, dt):
        print('\n=== Override checks (KV build) ===')
        before = tuple(self.root.ids.btn_kwargs.color)
        UI.apply_theme(Theme(seed='#006495', mode='dark', name='dark'))
        Clock.schedule_once(lambda *_: self._check_after_theme(before), 0.1)

    def _check_after_theme(self, before_kwargs_color):
        theme = Theme.shared
        ids = self.root.ids

        # 1. kwargs survived theme change
        after = tuple(ids.btn_kwargs.color)
        self._record(
            'kwargs color survives theme change',
            approx(after, RED),
            f'before={before_kwargs_color} after={after}',
        )

        # 2. runtime setattr survives refresh
        ids.btn_runtime.refresh(theme, force=True)
        self._record(
            'runtime .color survives refresh',
            approx(tuple(ids.btn_runtime.color), BLUE),
            f'color={tuple(ids.btn_runtime.color)}',
        )

        # 3. clear_override -> style / theme
        ids.btn_clear.clear_override('color')
        ids.btn_clear.refresh(theme, force=True)
        theme_color = theme.palette.get('on_primary')
        self._record(
            'clear_override restores theme color',
            theme_color is not None
            and approx(tuple(ids.btn_clear.color), tuple(theme_color)),
            f'color={tuple(ids.btn_clear.color)} '
            f'theme.on_primary={theme_color}',
        )

        # 4. style selected_color = error
        theme_error = theme.palette.get('error')
        self._record(
            'style selected_color = palette[error]',
            theme_error is not None
            and approx(tuple(ids.btn_style.selected_color), tuple(theme_error)),
            f'selected_color={tuple(ids.btn_style.selected_color)} '
            f'theme.error={theme_error}',
        )

        # 5. kwargs > style
        self._record(
            'kwargs color > style color',
            approx(tuple(ids.btn_kwargs_vs_style.color), BLUE),
            f'color={tuple(ids.btn_kwargs_vs_style.color)}',
        )

        # 6. content_selected_color override
        actual_content = ids.btn_on_selected._state_content_color()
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
            and approx(tuple(ids.btn_border.activated_border_color),
                       tuple(theme_error)),
            f'activated_border_color={tuple(ids.btn_border.activated_border_color)}',
        )

        # 8. StyledLabel kwargs
        self._record(
            'StyledLabel kwargs color survives theme change',
            approx(tuple(ids.label_kwargs.color), GREEN),
            f'color={tuple(ids.label_kwargs.color)}',
        )

        # 9. StyledTextInput kwargs
        self._record(
            'StyledTextInput kwargs color survives theme change',
            approx(tuple(ids.input_kwargs.foreground_color), RED),
            f'foreground={tuple(ids.input_kwargs.foreground_color)}',
        )

        total = len(self.results)
        passed = sum(1 for _, ok, _ in self.results if ok)
        print(f'\n=== {passed}/{total} passed ===\n')

        # restore original theme so the window does not stay dark
        UI.apply_theme(BROWN)


if __name__ == '__main__':
    DemoApp().run()