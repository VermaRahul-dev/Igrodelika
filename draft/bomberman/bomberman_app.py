from __future__ import annotations

from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App

from ui_kit import Theme, UI
from view.bomberman_screen import BombermanScreen
from viewmodel.bomberman_vm import BombermanViewModel


class BombermanApp(App):

    def build(self) -> BombermanScreen:
        self._preload_assets()

        self.vm = BombermanViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return BombermanScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound_pool('explosion', channels=4, scope=CacheScope.SHARED)
        mgr.load_tileset('bomberman_light', scope=CacheScope.SHARED)
        mgr.load_tileset('bomberman_dark', scope=CacheScope.SHARED)


if __name__ == '__main__':
    BombermanApp().run()
