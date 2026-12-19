from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

from kivy.app import App
from kivy.core.window import Window

from asset_kit.manager.asset_manager import AssetManager
from draft.studio.model.api import StudioContext

from draft.studio.model.studio_state import StudioState
from draft.studio.view.studio_view import StudioView
from draft.studio.viewmodel.studio_vm import StudioViewModel

BuiltinRegisterFn = Callable[[StudioContext], None]

def _resolve_plugins_dir() -> Path:
    """Resolve external ``plugins/`` folder next to the executable or repository root."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent / 'plugins'
    return Path.cwd() / 'plugins'

class StudioApp(App):
    """Main entry point application for Igrodelika Studio."""

    def __init__(
        self,
        *,
        project_dir: Path | str | None = None,
        plugins_dir: Path | str | None = None,
        builtin_registrars: list[tuple[str, str, BuiltinRegisterFn]] | None = None,
        mdi_font_path: Path | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.title = 'Igrodelika Studio'
        self._initial_project = Path(project_dir) if project_dir is not None else None
        self._plugins_dir = Path(plugins_dir) if plugins_dir is not None else _resolve_plugins_dir()
        self._builtin_registrars = list(builtin_registrars or [])
        self._mdi_font_path = mdi_font_path

        self.state: StudioState | None = None
        self.vm: StudioViewModel | None = None
        self.root_view: StudioView | None = None

    def build(self) -> StudioView:
        """Bootstrap engine backends, initialize MVVM layers, and load plugins."""
        # from backend.kivy.bootstrap import get_kivy_engine

        # get_kivy_engine(mdi_font_path=self._mdi_font_path)

        Window.minimum_width = 960
        Window.minimum_height = 600

        assets = AssetManager.default()
        self.state = StudioState()
        self.vm = StudioViewModel(state=self.state, assets=assets)

        # Регистрируем встроенные инструменты (Sprite, Texture, Anim3D и т.д.)
        for plugin_id, name, reg_fn in self._builtin_registrars:
            self.vm.plugins.register_builtin(plugin_id, name, reg_fn)

        # Загружаем сторонние плагины из папки plugins/ и Python entry_points
        ext_count = self.vm.plugins.load_directory(self._plugins_dir)
        ep_count = self.vm.plugins.load_entry_points()
        if ext_count + ep_count > 0:
            self.vm.log(f'Подключено внешних плагинов: {ext_count + ep_count}', 'info')

        self.root_view = StudioView(self.vm)

        if self._initial_project is not None and self._initial_project.exists():
            self.vm.open_project(self._initial_project)

        self.vm.log('Igrodelika Studio готова к работе.', 'info')
        return self.root_view

def run_studio(
    *,
    project_dir: Path | str | None = None,
    plugins_dir: Path | str | None = None,
    builtin_registrars: list[tuple[str, str, BuiltinRegisterFn]] | None = None,
    mdi_font_path: Path | None = None,
) -> None:
    """Launch Igrodelika Studio desktop window."""
    app = StudioApp(
        project_dir=project_dir,
        plugins_dir=plugins_dir,
        builtin_registrars=builtin_registrars,
        mdi_font_path=mdi_font_path,
    )
    app.run()

if __name__ == '__main__':
    start_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    run_studio(project_dir=start_dir)
