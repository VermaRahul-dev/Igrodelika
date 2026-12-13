# demos/styled_icon_demo.py
"""
StyledIcon demo: PNG files + MDI TTF font icons.

Shows:
- PNG icons (file-based), resized + recolored.
- TTF icons (MDI font) by glyph name.
- Size variants (16 / 24 / 32 / 48 / 64).
- Theme role coloring (palette['primary'], etc.).
- Custom icon_color.

All rows are centered both horizontally (justify='center')
and vertically (pos_hint={'center_y': 0.5}).
"""
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView

from ui_kit import (
    UI, Theme, StyledBoxLayout, StyledLabel, StyledIcon,
)


class StyledIconDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding=dp(12),
            spacing=dp(16),
            size_hint=(1, None),
        )
        root.bind(minimum_height=root.setter('height'))

        # ---------- 1. PNG icons ----------
        root.add_widget(StyledLabel(
            text='1. PNG icons (file-based)',
            style='title-medium',
            size_hint_y=None, height=dp(28),
        ))
        png_row = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None, height=dp(56),
            spacing=dp(8),
            justify='center',
        )
        for src in (
            'resources/icons/fluent/folder.png',
            'resources/icons/fluent/file.png',
            'resources/icons/fluent/camera.png',
        ):
            png_row.add_widget(StyledIcon(
                source=src,
                icon_size=dp(32),
                role='primary',
                pos_hint={'center_y': 0.5},
            ))
        root.add_widget(png_row)

        # ---------- 2. TTF icons ----------
        root.add_widget(StyledLabel(
            text='2. TTF icons (MDI font, by glyph name)',
            style='title-medium',
            size_hint_y=None, height=dp(28),
        ))
        ttf_row = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None, height=dp(56),
            spacing=dp(8),
            justify='center',
        )
        for name in ('folder', 'file-outline', 'camera',
                     'music', 'movie', 'cloud', 'shield'):
            ttf_row.add_widget(StyledIcon(
                source=name,
                icon_size=dp(32),
                role='primary',
                pos_hint={'center_y': 0.5},
            ))
        root.add_widget(ttf_row)

        # ---------- 3. Size variants ----------
        root.add_widget(StyledLabel(
            text='3. Size variants (TTF)',
            style='title-medium',
            size_hint_y=None, height=dp(28),
        ))
        size_row = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None, height=dp(80),
            spacing=dp(16),
            justify='center',
        )
        for size in (16, 24, 32, 48, 64):
            size_row.add_widget(StyledIcon(
                source='folder',
                icon_size=dp(size),
                role='primary',
                pos_hint={'center_y': 0.5},
            ))
        root.add_widget(size_row)

        # ---------- 4. Theme roles ----------
        root.add_widget(StyledLabel(
            text='4. Theme roles (palette)',
            style='title-medium',
            size_hint_y=None, height=dp(28),
        ))
        role_row = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None, height=dp(56),
            spacing=dp(8),
            justify='center',
        )
        for role in ('primary', 'secondary', 'error',
                     'on_surface', 'on_surface_variant'):
            role_row.add_widget(StyledIcon(
                source='heart',
                icon_size=dp(32),
                role=role,
                pos_hint={'center_y': 0.5},
            ))
        root.add_widget(role_row)

        # ---------- 5. Custom color ----------
        root.add_widget(StyledLabel(
            text='5. Custom color (icon_color)',
            style='title-medium',
            size_hint_y=None, height=dp(28),
        ))
        color_row = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None, height=dp(56),
            spacing=dp(8),
            justify='center',
        )
        for col in (
            [1, 0, 0, 1],
            [0, 0.6, 1, 1],
            [0, 0.8, 0, 1],
            [1, 0.6, 0, 1],
        ):
            color_row.add_widget(StyledIcon(
                source='star',
                icon_size=dp(32),
                icon_color=col,
                pos_hint={'center_y': 0.5},
            ))
        root.add_widget(color_row)

        # ---------- scroll ----------
        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(root)
        return scroll


if __name__ == '__main__':
    StyledIconDemoApp().run()