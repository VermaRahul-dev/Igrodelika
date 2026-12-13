"""
Demo 1: `StyledSprite` & `UISprite` Showcase with Multi-Row Toolbar & Icon Zoom Controls.

Demonstrates:
- Loading `duck_sheet` and `duck` bundles via `UIAssetManager`.
- Switching between looping clips (`duck`, `fly_slow`, `fly_fast`), one-shot clip
  (`flap_once`), static atlas regions (`duck1`, `duck2`), and stacked layers (`layers`).
- 2D canvas transforms (`flip_x`, `angle`, Pause/Resume) and Material icon Zoom buttons
  (`magnify-minus-outline`, `magnify-plus-outline`, `fit-to-screen-outline`).
"""
from __future__ import annotations

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.anchorlayout import AnchorLayout

from ui_kit import UI, Theme, StyledBoxLayout, StyledButton, StyledLabel
from asset_kit.manager.asset_manager import AssetManager
from ui_kit.game.ui_sprite import StyledSprite


class SpriteToolbarDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        mgr = AssetManager.default()
        for bundle_name in ('duck_sheet', 'duck'):
            try:
                mgr.load_bundle(bundle_name)
            except FileNotFoundError as e:
                print(f'[WARN] {e}')

        self._zoom = 1.0
        self._base_size = (dp(220), dp(180))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='16dp',
            spacing='8dp',
            size_hint=(1, 1),
        )

        # --- Ряд 1: Анимации ---
        anim_bar = StyledBoxLayout(
            orientation='horizontal',
            style='',
            spacing='8dp',
            size_hint=(1, None),
            height=dp(42),
        )
        anim_bar.add_widget(StyledButton(
            text='Anim: duck (8 fps)',
            style='tonal-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._play_clip('duck'),
        ))
        anim_bar.add_widget(StyledButton(
            text='Fly Slow (3 fps)',
            style='tonal-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._play_clip('fly_slow'),
        ))
        anim_bar.add_widget(StyledButton(
            text='Fly Fast (10 fps)',
            style='tonal-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._play_clip('fly_fast'),
        ))
        anim_bar.add_widget(StyledButton(
            text='Flap Once',
            style='outlined-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._play_clip('flap_once'),
        ))
        root.add_widget(anim_bar)

        # --- Ряд 2: Одиночные кадры и слои ---
        frame_bar = StyledBoxLayout(
            orientation='horizontal',
            style='',
            spacing='8dp',
            size_hint=(1, None),
            height=dp(40),
        )
        frame_bar.add_widget(StyledButton(
            text='Frame: duck1',
            style='outlined-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._set_static('duck1'),
        ))
        frame_bar.add_widget(StyledButton(
            text='Frame: duck2',
            style='outlined-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._set_static('duck2'),
        ))
        frame_bar.add_widget(StyledButton(
            text='Layers (duck1+duck2)',
            style='outlined-button',
            padding=('12dp', '6dp'),
            on_release=lambda *a: self._set_layers(['duck1', 'duck2']),
        ))
        root.add_widget(frame_bar)

        # --- Ряд 3: Трансформации, Пауза и Масштаб (Zoom с иконками) ---
        transform_bar = StyledBoxLayout(
            orientation='horizontal',
            style='',
            spacing='8dp',
            size_hint=(1, None),
            height=dp(42),
        )
        transform_bar.add_widget(StyledButton(
            text='Flip X',
            icon='flip-horizontal',
            icon_gravity='left',
            style='text-button',
            spacing='6dp',
            padding=('10dp', '6dp'),
            on_release=self._on_toggle_flip,
        ))
        transform_bar.add_widget(StyledButton(
            text='+30 deg',
            icon='rotate-right',
            icon_gravity='left',
            style='text-button',
            spacing='6dp',
            padding=('10dp', '6dp'),
            on_release=self._on_rotate,
        ))
        transform_bar.add_widget(StyledButton(
            text='Reset Angle',
            style='text-button',
            padding=('10dp', '6dp'),
            on_release=self._on_reset_angle,
        ))
        self.pause_btn = StyledButton(
            text='Pause',
            icon='pause',
            icon_gravity='left',
            style='tonal-button',
            spacing='6dp',
            padding=('10dp', '6dp'),
            on_release=self._on_toggle_pause,
        )
        transform_bar.add_widget(self.pause_btn)

        transform_bar.add_widget(StyledButton(
            text='',
            icon='magnify-minus-outline',
            icon_gravity='center',
            icon_size='20dp',
            style='icon-button',
            padding='8dp',
            on_release=lambda *a: self._change_zoom(-0.25),
        ))
        transform_bar.add_widget(StyledButton(
            text='',
            icon='magnify-plus-outline',
            icon_gravity='center',
            icon_size='20dp',
            style='icon-button',
            padding='8dp',
            on_release=lambda *a: self._change_zoom(+0.25),
        ))
        transform_bar.add_widget(StyledButton(
            text='1.0x',
            icon='fit-to-screen-outline',
            icon_gravity='left',
            style='outlined-button',
            spacing='6dp',
            padding=('10dp', '6dp'),
            on_release=lambda *a: self._set_zoom(1.0),
        ))
        root.add_widget(transform_bar)

        # --- Центральная сцена со спрайтом ---
        stage = StyledBoxLayout(
            orientation='vertical',
            style='',
            background_color=(0.93, 0.95, 0.98, 1.0),
            border_radius='12dp',
            padding='16dp',
            size_hint=(1, 1),
        )
        center_box = AnchorLayout(anchor_x='center', anchor_y='center')

        self.sprite = StyledSprite(
            current_clip='duck',
            playing=True,
            fit_mode='contain',
            size_hint=(None, None),
            size=self._base_size,
        )
        center_box.add_widget(self.sprite)
        stage.add_widget(center_box)
        root.add_widget(stage)

        # --- Строка статуса ---
        self.status_lbl = StyledLabel(
            text='Mode: animation clip "duck" | Zoom: 1.0x',
            style='body-medium',
            size_hint=(1, None),
            height=dp(28),
        )
        root.add_widget(self.status_lbl)

        Clock.schedule_interval(self._update, 1.0 / 60.0)
        return root

    def _play_clip(self, clip_name: str) -> None:
        self.sprite.layers = []
        self.sprite.play(clip_name, restart=True)
        self.pause_btn.text = 'Pause'
        self.pause_btn.icon = 'pause'
        self.status_lbl.text = f'Mode: animation clip {clip_name!r} | Zoom: {self._zoom:.2f}x'

    def _set_static(self, region_name: str) -> None:
        self.sprite.layers = []
        self.sprite.clear_animation()
        self.sprite.asset = region_name
        self.status_lbl.text = f'Mode: static frame {region_name!r} | Zoom: {self._zoom:.2f}x'

    def _set_layers(self, layer_keys: list[str]) -> None:
        self.sprite.clear_animation()
        self.sprite.layers = list(layer_keys)
        self.status_lbl.text = f'Mode: multi-layer stack {layer_keys!r} | Zoom: {self._zoom:.2f}x'

    def _on_toggle_flip(self, *a) -> None:
        self.sprite.flip_x = not self.sprite.flip_x
        self.status_lbl.text = f'Transform: flip_x={self.sprite.flip_x}, angle={self.sprite.angle:.0f} deg'

    def _on_rotate(self, *a) -> None:
        self.sprite.angle = (self.sprite.angle + 30.0) % 360.0
        self.status_lbl.text = f'Transform: flip_x={self.sprite.flip_x}, angle={self.sprite.angle:.0f} deg'

    def _on_reset_angle(self, *a) -> None:
        self.sprite.angle = 0.0
        self.sprite.flip_x = False
        self.status_lbl.text = 'Transform reset (angle=0 deg, flip_x=False)'

    def _on_toggle_pause(self, *a) -> None:
        self.sprite.playing = not self.sprite.playing
        self.pause_btn.text = 'Pause' if self.sprite.playing else 'Resume'
        self.pause_btn.icon = 'pause' if self.sprite.playing else 'play'

    def _change_zoom(self, delta: float) -> None:
        self._set_zoom(self._zoom + delta)

    def _set_zoom(self, value: float) -> None:
        self._zoom = max(0.25, min(3.0, round(value, 2)))
        bw, bh = self._base_size
        self.sprite.size = (bw * self._zoom, bh * self._zoom)
        self.status_lbl.text = (
            f'Zoom: {self._zoom:.2f}x ({int(self.sprite.width)}x{int(self.sprite.height)} px)'
        )

    def _update(self, dt: float) -> None:
        self.sprite.update(dt)


if __name__ == '__main__':
    SpriteToolbarDemoApp().run()
