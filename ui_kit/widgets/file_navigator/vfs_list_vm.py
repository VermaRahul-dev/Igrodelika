from __future__ import annotations

from pathlib import Path
from typing import Optional

from kivy.event import EventDispatcher
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)

from vfs import FileEngineA, LocalFileEngine, VfsNode


class VfsListViewModel(EventDispatcher):
    """ViewModel for VFS navigation supporting both 'direct' and 'batch' (accumulative) operation modes."""

    ui_items = ListProperty([])
    need_update = BooleanProperty(False, force_dispatch=True)

    # 'direct' = standard immediate operations; 'batch' = accumulative queue across folders
    operation_mode = OptionProperty('direct', options=('direct', 'batch'))
    clipboard_count = NumericProperty(0)

    action_name = StringProperty("")
    action_index = NumericProperty(-1)
    opened_node = ObjectProperty(None, force_dispatch=True, allownone=True)

    def __init__(self, engine: FileEngineA = None, operation_mode: str = 'direct', **kwargs):
        super().__init__(**kwargs)
        self.engine = engine or LocalFileEngine()
        self.operation_mode = operation_mode
        self.accumulative_clipboard: list[tuple[VfsNode, str]] = []
        self.refresh_state()

    def _sync_clipboard_count(self):
        self.clipboard_count = len(self.accumulative_clipboard)

    def refresh_state(self):
        if hasattr(self.engine, '_cached_content'):
            self.engine._cached_content = None
        nodes = self.engine.get_content()
        self.ui_items = [{'node': node} for node in nodes]

    # ------------------------------------------------------------------ #
    #  Navigation
    # ------------------------------------------------------------------ #

    def open_node(self, node: VfsNode) -> bool:
        """Opens a node (navigates into a folder or up for '..')."""
        if node.name == '..':
            self.engine.navigate_up()
            self.refresh_state()
            return True

        is_opened = self.engine.navigate_to(node)
        if is_opened:
            self.refresh_state()
            self.opened_node = node
        return is_opened

    # ------------------------------------------------------------------ #
    #  Clipboard & Batch Queue
    # ------------------------------------------------------------------ #

    def add_selected_to_buffer(self, selected_nodes: list[VfsNode], operation_type: str):
        """Adds or replaces nodes in the clipboard buffer depending on `operation_mode`."""
        valid_nodes = [n for n in selected_nodes if getattr(n, 'name', '') != '..']
        if not valid_nodes:
            return

        if self.operation_mode == 'direct':
            self.accumulative_clipboard = [(node, operation_type) for node in valid_nodes]
        else:
            for node in valid_nodes:
                replaced = False
                for idx, (cached_node, _) in enumerate(self.accumulative_clipboard):
                    if cached_node == node:
                        self.accumulative_clipboard[idx] = (node, operation_type)
                        replaced = True
                        break
                if not replaced:
                    self.accumulative_clipboard.append((node, operation_type))

        self._sync_clipboard_count()

    def clear_clipboard(self):
        self.accumulative_clipboard.clear()
        self._sync_clipboard_count()

    def get_queued_op(self, node: VfsNode) -> str | None:
        for cached_node, op in self.accumulative_clipboard:
            if cached_node == node:
                return op
        return None

    def copy_selected(self, selected_nodes: list[VfsNode]):
        self.add_selected_to_buffer(selected_nodes, 'copy')

    def cut_selected(self, selected_nodes: list[VfsNode]):
        self.add_selected_to_buffer(selected_nodes, 'move')

    def queue_delete_selected(self, selected_nodes: list[VfsNode]):
        self.add_selected_to_buffer(selected_nodes, 'delete')

    # ------------------------------------------------------------------ #
    #  Direct & Batch Execution
    # ------------------------------------------------------------------ #

    def create_directory(self, name: str) -> Optional[VfsNode]:
        """Creates a directory in the current folder and refreshes the list."""
        clean_name = name.strip()
        if not clean_name:
            return None

        if hasattr(self.engine, 'create_dir'):
            node = self.engine.create_dir(clean_name)
        else:
            cur = getattr(self.engine, 'current_dir', None)
            if not cur:
                cur_node = getattr(self.engine, 'current_node', None)
                cur = getattr(cur_node, 'internal_data', None) if cur_node else None
            if not cur:
                return None
            target = Path(cur) / clean_name
            target.mkdir(parents=True, exist_ok=True)
            node = VfsNode(name=clean_name, is_dir=True, internal_data=target)

        if node is not None:
            self.refresh_state()
        return node

    def delete_selected(self, selected_nodes: list[VfsNode]) -> bool:
        """Deletes nodes immediately (in 'direct' mode) or queues them (in 'batch' mode)."""
        valid_nodes = [n for n in selected_nodes if getattr(n, 'name', '') != '..']
        if not valid_nodes:
            return False

        if self.operation_mode == 'batch':
            self.queue_delete_selected(valid_nodes)
            return True

        success_count = 0
        for node in valid_nodes:
            if self.engine.delete_node(node):
                success_count += 1

        self.refresh_state()
        return success_count > 0

    def paste_into(self, target_node: Optional[VfsNode] = None) -> int:
        """Applies all queued operations ('copy', 'move', 'delete') into `target_node` (or current_node)."""
        if not self.accumulative_clipboard:
            return 0

        dest_node = (
            target_node
            if (target_node and getattr(target_node, 'is_dir', False))
            else self.engine.current_node
        )
        target_raw_path = dest_node.internal_data if hasattr(dest_node, 'internal_data') else dest_node
        target_directory = Path(target_raw_path).resolve()

        applied_count = 0
        has_move_or_delete = False

        for node_raw, op in list(self.accumulative_clipboard):
            if op == 'delete':
                if self.engine.delete_node(node_raw):
                    applied_count += 1
                    has_move_or_delete = True
                continue

            path_obj = Path(node_raw.internal_data).resolve()
            source_dir = path_obj.parent

            if source_dir == target_directory:
                continue

            if op == 'move' and node_raw.is_dir and target_directory.is_relative_to(path_obj):
                continue

            if op == 'copy':
                if self.engine.copy_to(src_node=node_raw, dst_dir_node=dest_node):
                    applied_count += 1
            elif op == 'move':
                if self.engine.move_to(src_node=node_raw, dst_dir_node=dest_node):
                    applied_count += 1
                    has_move_or_delete = True

        if self.operation_mode == 'batch' or has_move_or_delete:
            self.clear_clipboard()

        self.refresh_state()
        return applied_count
