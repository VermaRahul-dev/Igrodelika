from __future__ import annotations

from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App

from ui_kit import Theme, UI
from app_games.sokoban.view.sokoban_screen import SokobanScreen
from app_games.sokoban.viewmodel.sokoban_vm import SokobanViewModel


class SokobanApp(App):

    def build(self) -> SokobanScreen:
        self._preload_assets()
        self.title = mgr.tr("app.title") 
        self.vm = SokobanViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return SokobanScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound('explosion')
        # mgr.load_tileset('sokoban_light', scope=CacheScope.SHARED)
        # mgr.load_tileset('sokoban_dark', scope=CacheScope.SHARED)
        #mgr.load_world_bundle('sokoban') # загружается в виев моделе

if __name__ == '__main__':
    SokobanApp().run()
