from __future__ import annotations

# Инициализируем AssetManager до импорта Kivy, чтобы настроить аудио-бэкенд (SDL2)
from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()
from typing import Any, Callable
from kivy.app import App

from ui import Theme, UI
from view.minesweeper_screen import MinesweeperScreen
from viewmodel.minesweeper_vm import MinesweeperViewModel


class MinesweeperApp(App):

    def build(self) -> MinesweeperScreen:
        self._preload_assets()

        self.vm = MinesweeperViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return MinesweeperScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        """Единая точка предзагрузки ресурсов (ViewModel далее забирает их из кэша)."""
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound('explosion')
        a = mgr.load_tileset('ms_light', scope=CacheScope.SHARED)
        b = mgr.load_tileset('ms_dark', scope=CacheScope.SHARED)

        print(f"a = mgr.load_tileset('ms_light', scope=CacheScope.SHARED): {a}")
        print(f"b = mgr.load_tileset('ms_dark', scope=CacheScope.SHARED): {b}")
        print("-------------")
        
        _tilesets: dict[str, dict[str, Any]] = {
                    'light': mgr.load_tileset('ms_light', scope=CacheScope.SHARED),
                    'dark':  mgr.load_tileset('ms_dark', scope=CacheScope.SHARED),
                }
        print(f"cached: {_tilesets}")
        

    def on_stop(self) -> None:
        if hasattr(self, 'vm') and self.vm is not None:
            self.vm.dispose()


if __name__ == '__main__':
    MinesweeperApp().run()
