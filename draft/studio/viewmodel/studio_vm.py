from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from asset_kit.manager.asset_manager import AssetManager
from vfs import FileEngineA, LocalFileEngine, StackFileEngine, VfsNode

from ..model.api import MenuAction, StudioContext, StudioTool
from ..model.plugin_manager import PluginManager
from ..model.project_node import ProjectNode, flatten_visible_nodes
from ..model.studio_state import LogEntry, StudioState

EventCallback = Callable[..., None]

class StudioViewModel:
    """Reactive ViewModel mediating between StudioState, VFS, PluginManager, and UI views."""

    def __init__(
        self,
        state: StudioState | None = None,
        assets: AssetManager | None = None,
    ) -> None:
        self.state: StudioState = state if state is not None else StudioState()
        self.assets: AssetManager = assets or AssetManager.default()
        self.vfs_engine: StackFileEngine | None = None

        self.ctx = StudioContext(self)
        self.plugins = PluginManager(self.ctx, log_fn=self.log)

        # Реестр подписчиков на события ViewModel
        self._listeners: dict[str, list[EventCallback]] = {
            'project_changed': [],
            'tree_changed': [],
            'tools_changed': [],
            'active_tool_changed': [],
            'menu_changed': [],
            'log_added': [],
            'layout_changed': [],
        }

    # ------------------------------------------------------------------ #
    #  Pub/Sub event binding for Views
    # ------------------------------------------------------------------ #

    def subscribe(self, event: str, callback: EventCallback) -> None:
        """Subscribe a UI callback to a ViewModel event."""
        if event in self._listeners and callback not in self._listeners[event]:
            self._listeners[event].append(callback)

    def unsubscribe(self, event: str, callback: EventCallback) -> None:
        """Unsubscribe a previously registered callback."""
        if event in self._listeners and callback in self._listeners[event]:
            self._listeners[event].remove(callback)

    def _emit(self, event: str, *args: Any) -> None:
        for cb in list(self._listeners.get(event, ())):
            cb(*args)

    # ------------------------------------------------------------------ #
    #  Properties exposed to StudioContext & Views
    # ------------------------------------------------------------------ #

    @property
    def project_dir(self) -> Path | None:
        """Return currently opened project directory."""
        return self.state.project_dir

    @property
    def active_tool(self) -> StudioTool | None:
        """Return active ``StudioTool`` instance."""
        return self.state.active_tool

    def get_visible_tree_nodes(self) -> list[ProjectNode]:
        """Return flattened visible project nodes matching the active search filter."""
        return flatten_visible_nodes(self.state.tree_roots, query=self.state.search_query)

    # ------------------------------------------------------------------ #
    #  Project & VFS Navigation Commands
    # ------------------------------------------------------------------ #

    def open_project(self, directory: Path | str) -> bool:
        """Mount ``directory`` into VFS, register it in AssetManager, and rebuild tree."""
        root_path = Path(directory).resolve()
        if not root_path.exists() or not root_path.is_dir():
            self.log(f'Директория проекта не найдена: {root_path}', 'error')
            return False

        # Инициализируем виртуальную ФС с границей песочницы в корне проекта
        local_engine = LocalFileEngine(initial_path=root_path, root_boundary=root_path)
        self.vfs_engine = StackFileEngine(local_engine)

        self.state.project_dir = root_path
        self.state.expanded_paths.clear()
        self.state.selected_path = None
        self.assets.prepend_paths(root_path)

        self.refresh_project_tree()
        self._emit('project_changed', root_path)
        self.log(f'Открыт проект: {root_path.name}', 'info')
        return True

    def refresh_project_tree(self) -> None:
        """Rescan the active project directory into ``ProjectNode`` tree."""
        if self.state.project_dir is None:
            self.state.tree_roots = []
        else:
            self.state.tree_roots = ProjectNode.from_directory(
                self.state.project_dir,
                expanded_paths=self.state.expanded_paths,
            )
        self._emit('tree_changed')

    def set_search_query(self, query: str) -> None:
        """Update tree filter string and notify views."""
        if self.state.search_query != query:
            self.state.search_query = query
            self._emit('tree_changed')

    def toggle_node(self, node: ProjectNode) -> None:
        """Expand/collapse a directory node or open a file node in a matching tool."""
        self.state.selected_path = node.path
        if node.is_dir:
            node.expanded = not node.expanded
            if node.expanded:
                self.state.expanded_paths.add(node.path)
            else:
                self.state.expanded_paths.discard(node.path)
            self._emit('tree_changed')
        else:
            self.open_file(node.path)

    def read_vfs_bytes(self, vfs_node: VfsNode) -> bytes:
        """Read raw bytes from any VFS node (local file or archive entry)."""
        if self.vfs_engine is None:
            return b''
        return self.vfs_engine.read_file_bytes(vfs_node)

    # ------------------------------------------------------------------ #
    #  Tools, Plugins & Document Commands
    # ------------------------------------------------------------------ #

    def register_tool(self, tool: StudioTool) -> None:
        """Register a built-in or plugin tool and bind its ``StudioContext``."""
        if not tool.tool_id:
            raise ValueError(f'StudioTool {tool!r} must define a non-empty tool_id')
        self.state.tools[tool.tool_id] = tool
        tool.bind_context(self.ctx)
        self._emit('tools_changed')

        if self.state.active_tool_id is None:
            self.activate_tool(tool.tool_id)

    def activate_tool(self, tool_id: str) -> bool:
        """Switch active workspace tool by ``tool_id``."""
        target = self.state.tools.get(tool_id)
        if target is None:
            self.log(f'Инструмент {tool_id!r} не найден.', 'warning')
            return False

        if self.state.active_tool_id == tool_id:
            return True

        prev = self.state.active_tool
        if prev is not None:
            prev.on_deactivate()

        self.state.active_tool_id = tool_id
        target.on_activate()
        self._emit('active_tool_changed', target)
        return True

    def open_file(self, path: Path) -> bool:
        """Open ``path`` in the current tool or auto-switch to a tool supporting its extension."""
        resolved = Path(path).resolve()
        self.state.selected_path = resolved

        active = self.state.active_tool
        if active is not None and resolved.suffix.lower() in (e.lower() for e in active.file_extensions):
            if active.open_asset(resolved):
                self.log(f'Открыт файл: {resolved.name}', 'info')
                return True

        candidate = self.state.find_tool_for_extension(resolved.suffix)
        if candidate is not None:
            self.activate_tool(candidate.tool_id)
            if candidate.open_asset(resolved):
                self.log(f'Открыт файл в {candidate.title}: {resolved.name}', 'info')
                return True

        self.log(f'Нет подходящего инструмента для файла: {resolved.name}', 'warning')
        return False

    def save_active(self) -> bool:
        """Trigger save on the currently active tool."""
        active = self.state.active_tool
        if active is None:
            return False
        ok = active.save_active()
        if ok:
            self.log(f'Сохранено ({active.title}).', 'info')
        return ok

    def add_menu_item(self, action: MenuAction) -> None:
        """Register a custom top-menu action from a tool or plugin."""
        self.state.menu_actions.append(action)
        self._emit('menu_changed')

    def toggle_panel(self, panel_name: str) -> None:
        """Toggle visibility of ``browser``, ``inspector``, or ``bottom`` dock panels."""
        attr = f'{panel_name}_visible'
        if hasattr(self.state, attr):
            setattr(self.state, attr, not getattr(self.state, attr))
            self._emit('layout_changed')

    def log(self, message: str, level: str = 'info') -> LogEntry:
        """Append a message to the studio log console and notify listeners."""
        entry = self.state.append_log(message, level=level)
        self._emit('log_added', entry)
        return entry
