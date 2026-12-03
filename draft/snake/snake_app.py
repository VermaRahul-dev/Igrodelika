from __future__ import annotations

# Инициализируем AssetManager до импорта Kivy, чтобы настроить аудио-бэкенд (SDL2)
from asset_kit import get_assets
from asset_kit.asset_cache import CacheScope

mgr = get_assets()

from kivy.app import App

from ui import Theme, UI
from view.snake_screen import SnakeScreen
from viewmodel.snake_vm import SnakeViewModel


class SnakeApp(App):

    def build(self) -> SnakeScreen:
        self._preload_assets()

        self.vm = SnakeViewModel(assets=mgr)
        UI.apply_theme(Theme(seed=self.vm.seed, mode=self.vm.mode))
        return SnakeScreen(vm=self.vm)

    def _preload_assets(self) -> None:
        """Единая точка предзагрузки ресурсов (ViewModel далее забирает их из кэша)."""
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        mgr.load_sound('explosion')
        mgr.load_tileset('snake_light', scope=CacheScope.SHARED)
        mgr.load_tileset('snake_dark', scope=CacheScope.SHARED)


if __name__ == '__main__':
    SnakeApp().run()
