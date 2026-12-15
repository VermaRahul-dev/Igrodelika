from __future__ import annotations

from pathlib import Path
from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()


from kivy.app import App
from ui_kit import Theme, UI
from app_games.bomberman.view.bomberman_screen import BombermanScreen
from app_games.bomberman.viewmodel.bomberman_vm import BombermanViewModel


class BombermanApp(App):

    def build(self) -> BombermanScreen:
        self._preload_assets()
        self.title = mgr.tr("app.title")
        self.vm = BombermanViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return BombermanScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_bundle('bomberman_tiles', scope=CacheScope.SHARED)
        mgr.load_sound_pool('explosion', channels=4, scope=CacheScope.SHARED)
        mgr.load_world_bundle('bomberman', scope=CacheScope.SHARED)


if __name__ == '__main__':
    BombermanApp().run()
