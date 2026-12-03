from __future__ import annotations

from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App

from ui import Theme, UI
from view.tanks_screen import TanksScreen
from viewmodel.tanks_vm import TanksViewModel


class TanksApp(App):

    def build(self) -> TanksScreen:
        self._preload_assets()

        self.vm = TanksViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return TanksScreen(vm=self.vm)

    def _preload_assets(self):
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound_pool('explosion', channels=4, scope=CacheScope.SHARED)
        mgr.load_tileset('tanks_light', scope=CacheScope.SHARED)
        mgr.load_tileset('tanks_dark', scope=CacheScope.SHARED)


if __name__ == '__main__':
    TanksApp().run()
