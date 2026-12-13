"""
Demo: StyledBoxLayout — main-axis (`justify`) and cross-axis (`align_items`) demo.

Demonstrates:
- Main-axis justification (`justify`): 'start', 'center', 'end'.
- Cross-axis alignment (`align_items`): 'start', 'center', 'end', 'stretch'.
- Live switching of `orientation` ('vertical' <-> 'horizontal') with automatic
  spacer and pos_hint recalculation.
"""
from kivy.app import App
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledButton, StyledLabel


class BoxLayoutAlignmentDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            justify='start',
            style='',
            padding='20dp',
            spacing='10dp',
            size_hint=(1, 1),
        )

        root.add_widget(StyledLabel(
            text='StyledBoxLayout — justify & align_items Demo',
            style='title',
            size_hint_y=None,
            height=dp(36),
        ))

        # --- Row 1: Main-axis justification (`justify`) ---
        row_justify = StyledBoxLayout(
            orientation='horizontal',
            justify='start',
            align_items='center',
            style='',
            spacing='8dp',
            size_hint_y=None,
            height=dp(42),
        )
        row_justify.add_widget(StyledLabel(
            text='justify:',
            style='label',
            size_hint=(None, None),
            size=(dp(64), dp(32)),
        ))
        for mode in ('start', 'center', 'end'):
            row_justify.add_widget(StyledButton(
                text=mode,
                style='tonal-button',
                padding=('12dp', '6dp'),
                on_release=lambda b, m=mode: self._set_justify(m),
            ))
        root.add_widget(row_justify)

        # --- Row 2: Cross-axis alignment (`align_items`) ---
        row_align = StyledBoxLayout(
            orientation='horizontal',
            justify='start',
            align_items='center',
            style='',
            spacing='8dp',
            size_hint_y=None,
            height=dp(42),
        )
        row_align.add_widget(StyledLabel(
            text='align:',
            style='label',
            size_hint=(None, None),
            size=(dp(64), dp(32)),
        ))
        for mode in ('start', 'center', 'end', 'stretch'):
            row_align.add_widget(StyledButton(
                text=mode,
                style='tonal-button',
                padding=('12dp', '6dp'),
                on_release=lambda b, m=mode: self._set_align(m),
            ))

        self.btn_orientation = StyledButton(
            text='Orientation: vertical',
            style='outlined-button',
            padding=('14dp', '6dp'),
            on_release=self._toggle_orientation,
        )
        row_align.add_widget(self.btn_orientation)
        root.add_widget(row_align)

        # --- Demo Container ---
        self.demo_box = StyledBoxLayout(
            orientation='vertical',
            justify='start',
            align_items='start',
            style='container',
            padding='16dp',
            spacing='10dp',
            size_hint=(1, 1),
            border_width='1dp',
            border_radius='12dp',
        )

        items_cfg = [
            ('Short #1', ('14dp', '8dp')),
            ('Medium Item #2', ('22dp', '12dp')),
            ('Wide Item #3', ('30dp', '16dp')),
        ]
        for label_text, pad in items_cfg:
            self.demo_box.add_widget(StyledButton(
                text=label_text,
                style='button',
                padding=pad,
            ))

        root.add_widget(self.demo_box)

        # --- Status Bar ---
        self.status_label = StyledLabel(
            text="orientation='vertical', justify='start', align_items='start'",
            style='body-medium',
            size_hint_y=None,
            height=dp(32),
        )
        root.add_widget(self.status_label)

        return root

    def _set_justify(self, mode: str):
        self.demo_box.justify = mode
        self._update_status()

    def _set_align(self, mode: str):
        if self.demo_box.align_items == 'stretch' and mode != 'stretch':
            for child in self.demo_box.children:
                if not getattr(child, '_is_spacer', False):
                    child.size_hint = (None, None)
                    if hasattr(child, '_update_size'):
                        child._update_size()

        self.demo_box.align_items = mode
        self._update_status()

    def _toggle_orientation(self, *a):
        new_orient = 'horizontal' if self.demo_box.orientation == 'vertical' else 'vertical'
        for child in self.demo_box.children:
            if not getattr(child, '_is_spacer', False):
                child.size_hint = (None, None)
                if hasattr(child, '_update_size'):
                    child._update_size()

        self.demo_box.orientation = new_orient
        self.btn_orientation.text = f'Orientation: {new_orient}'
        self._update_status()

    def _update_status(self):
        self.status_label.text = (
            f"orientation={self.demo_box.orientation!r}, "
            f"justify={self.demo_box.justify!r}, "
            f"align_items={self.demo_box.align_items!r}"
        )


if __name__ == '__main__':
    BoxLayoutAlignmentDemoApp().run()
