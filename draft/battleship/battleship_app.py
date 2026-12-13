from __future__ import annotations

from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App

from ui_kit import Theme, UI
from view.battleship_screen import BattleshipScreen
from viewmodel.battleship_vm import BattleshipViewModel


class BattleshipApp(App):

    def build(self) -> BattleshipScreen:
        self._preload_assets()

        self.vm = BattleshipViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return BattleshipScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound('explosion')
        mgr.load_tileset('battleship_light', scope=CacheScope.SHARED)
        mgr.load_tileset('battleship_dark', scope=CacheScope.SHARED)


if __name__ == '__main__':
    BattleshipApp().run()
