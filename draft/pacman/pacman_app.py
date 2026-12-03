from __future__ import annotations

# Initialize AssetManager before importing Kivy to configure the audio backend (SDL2)
from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App

from ui import Theme, UI
from view.pacman_screen import PacmanScreen
from viewmodel.pacman_vm import PacmanViewModel


class PacmanApp(App):
    def build(self) -> PacmanScreen:
        self._preload_assets()

        self.vm = PacmanViewModel(assets=mgr)
        UI.apply_theme(Theme(seed='#FBC02D', mode='dark'))
        return PacmanScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        """Single entry point for preloading demo assets into AssetManager cache."""
        mgr.load_lang('ui')
        try:
            mgr.load_bundle('explosion')
        except FileNotFoundError:
            pass
        mgr.load_sound('explosion')
        mgr.load_tileset('pacman_classic', scope=CacheScope.SHARED)


if __name__ == '__main__':
    PacmanApp().run()
