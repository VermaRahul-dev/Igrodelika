from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from kivy.uix.widget import Widget
    from asset_kit.manager.asset_manager import AssetManager

STUDIO_API_VERSION = '1.0'

@dataclass(frozen=True, slots=True)
class PluginManifest:
    """Metadata describing a built-in or third-party studio plugin."""

    plugin_id: str
    name: str
    version: str = '0.1.0'
    api_version: str = STUDIO_API_VERSION
    author: str = ''
    description: str = ''
    entry: str = 'plugin.py'
    root_dir: Path | None = None
    builtin: bool = False

@dataclass(slots=True)
class MenuAction:
    """Declarative menu item registered by a tool or plugin."""

    menu: str
    title: str
    callback: Callable[[], None]
    shortcut: str = ''

class StudioTool(ABC):
    """Base contract for any workspace tool inside Igrodelika Studio."""

    tool_id: str = ''
    title: str = 'Tool'
    icon: str = 'hammer-wrench'
    order: int = 100
    file_extensions: tuple[str, ...] = ()

    def __init__(self) -> None:
        self.ctx: StudioContext | None = None

    def bind_context(self, ctx: StudioContext) -> None:
        self.ctx = ctx
        self.on_register(ctx)

    def on_register(self, ctx: StudioContext) -> None:
        """Called once when the tool is registered in the studio."""

    @abstractmethod
    def build_viewport(self) -> Widget:
        """Return the main central workspace widget for this tool."""

    def build_inspector(self) -> Widget | None:
        """Return the right-hand inspector widget (or None if unused)."""
        return None

    def build_bottom_panel(self) -> Widget | None:
        """Return an optional bottom dock widget (e.g. animation timeline)."""
        return None

    def on_activate(self) -> None:
        """Called when the user switches to this tool."""

    def on_deactivate(self) -> None:
        """Called when the user leaves this tool."""

    def open_asset(self, path: Path) -> bool:
        """Open a project file in this tool. Return True if handled."""
        return False

    def save_active(self) -> bool:
        """Save current document/asset. Return True if saved."""
        return False

class StudioContext:
    """Public facade passed to tools and third-party plugins."""

    def __init__(self, host: Any) -> None:
        self._host = host

    @property
    def api_version(self) -> str:
        return STUDIO_API_VERSION

    @property
    def assets(self) -> AssetManager:
        return self._host.assets

    @property
    def project_dir(self) -> Path | None:
        return self._host.project_dir

    @property
    def theme(self) -> Any:
        return getattr(self._host, 'theme', None)

    def register_tool(self, tool: StudioTool) -> None:
        self._host.register_tool(tool)

    def activate_tool(self, tool_id: str) -> bool:
        return bool(self._host.activate_tool(tool_id))

    def add_menu_item(
        self,
        menu: str,
        title: str,
        callback: Callable[[], None],
        *,
        shortcut: str = '',
    ) -> None:
        self._host.add_menu_item(MenuAction(menu=menu, title=title, callback=callback, shortcut=shortcut))

    def open_file(self, path: Path) -> bool:
        return bool(self._host.open_file(path))

    def refresh_project_tree(self) -> None:
        self._host.refresh_project_tree()

    def log(self, message: str, level: str = 'info') -> None:
        self._host.log(message, level=level)
