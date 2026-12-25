from __future__ import annotations

from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App
from kivy.core.window import Window
from ui_kit import Theme, UI
from app_games.arkanoid.view.arkanoid_screen import ArkanoidScreen
from app_games.arkanoid.viewmodel.arkanoid_vm import ArkanoidViewModel
from di.engine import Engine

class ArkanoidApp(App):

    def build(self) -> ArkanoidScreen:
        self._preload_assets()
        print(f"GLLLL: {Engine.gl}")
        self.vm = ArkanoidViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        self.title = mgr.tr("app.title")
        return ArkanoidScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound('explosion')
        a = mgr.load_world_bundle('arkanoid')
        


if __name__ == '__main__':
    ArkanoidApp().run()
