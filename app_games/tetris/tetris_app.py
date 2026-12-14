from __future__ import annotations

from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App

from ui_kit import Theme, UI
from app_games.tetris.view.tetris_screen import TetrisScreen
from app_games.tetris.viewmodel.tetris_vm import TetrisViewModel


class TetrisApp(App):

    def build(self) -> TetrisScreen:
        self._preload_assets()

        self.vm = TetrisViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return TetrisScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound('explosion')
        mgr.load_tileset('tetris_light', scope=CacheScope.SHARED)
        mgr.load_tileset('tetris_dark', scope=CacheScope.SHARED)


if __name__ == '__main__':
    TetrisApp().run()
