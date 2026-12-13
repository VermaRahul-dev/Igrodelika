from __future__ import annotations

from typing import Callable
from pathlib import Path
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty

from ui_kit import Theme
from ui_kit.widgets.layouts import StyledBoxLayout
from ui_kit.widgets.recycle import StyledRecycleView

from ..recycle.selection_state import SelectionState
from .file_list_adapter import FileListAdapter
from .vfs_list_vm import VfsListViewModel
from vfs.file_engine_a import FileEngineA
from vfs.local_file_engine import LocalFileEngine


class FileNavigator(StyledBoxLayout):
    """VFS file navigator widget in theme style with direct/batch operations and confirmation dialogs."""

    vm = ObjectProperty(None, allownone=True)
    state = ObjectProperty(None, allownone=True)
    allow_operations = BooleanProperty(True)
    confirm_delete = BooleanProperty(True)
    selection_mode = StringProperty('multiple')  # 'single' | 'multiple'

    def __init__(
        self,
        initial_path = None,
        engine: FileEngineA = None,
        vm: VfsListViewModel = None,
        *,
        allow_operations: bool = True,
        confirm_delete: bool = True,
        selection_mode: str = 'multiple',
        operation_mode: str = 'direct',
        on_selection_changed: Callable | None = None,
        on_file_activated: Callable | None = None,
        on_directory_changed: Callable | None = None,
        **kwargs,
    ):
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('style', '')
        super().__init__(**kwargs)
        
        if engine is None:
            if initial_path is None:
                initial_path = Path.cwd().resolve()
            engine = LocalFileEngine(initial_path=initial_path)
        
        self.engine = engine            
        self.allow_operations = bool(allow_operations)
        self.confirm_delete = bool(confirm_delete)
        self.selection_mode = str(selection_mode)
        self.on_selection_changed = on_selection_changed
        self.on_file_activated = on_file_activated
        self.on_directory_changed = on_directory_changed

        self.vm = vm or VfsListViewModel(engine=engine, operation_mode=operation_mode)
        self.state = SelectionState(selection_mode=self.selection_mode)
        self.state.bind(
            selected=self._notify_selection_changed,
            current=self._notify_selection_changed,
        )

        self.adapter = FileListAdapter(
            vm=self.vm,
            selection_state=self.state,
            show_separator=True,
        )
        self.adapter.on_click_item = self._on_item_click

        theme = Theme.shared
        palette = theme.palette
        primary = palette.get('primary', (0.4, 0.3, 0.6, 1))

        self.rv = StyledRecycleView(
            adapter=self.adapter,
            padding_x=dp(0),
            padding_top=dp(0),
            padding_bottom=dp(0),
            spacing=0,
            border_color=(primary[0], primary[1], primary[2], 0.5),
            focused_border_color=(primary[0], primary[1], primary[2], 1),
            border_width=[2, 2, 2, 2],
        )
        self.add_widget(self.rv)

        if self.adapter.items:
            self.state.current = 0

        Window.bind(on_key_down=self._on_key_down)

    # ------------------------------------------------------------------ #
    #  Selection & Active Nodes
    # ------------------------------------------------------------------ #

    def get_selected_nodes(self) -> list:
        total = len(self.adapter.items)
        nodes = [
            self.adapter.items[i]['_node']
            for i in self.state.selected
            if 0 <= i < total and self.adapter.items[i].get('_node') is not None
        ]
        if not nodes and self.state.current is not None and 0 <= self.state.current < total:
            cur_node = self.adapter.items[self.state.current].get('_node')
            if cur_node is not None:
                nodes = [cur_node]
        return nodes

    def _notify_selection_changed(self, *_a):
        if callable(self.on_selection_changed):
            self.on_selection_changed(self.get_selected_nodes())

    # ------------------------------------------------------------------ #
    #  Clicks
    # ------------------------------------------------------------------ #

    def _on_item_click(self, item):
        self._notify_selection_changed()

    # ------------------------------------------------------------------ #
    #  Navigation (keyboard)
    # ------------------------------------------------------------------ #

    def move_cursor_up(self):
        cur = self.state.current
        if cur is None or cur <= 0:
            return

        first_vis, _ = self.rv.get_fully_visible_range()
        target_idx = cur - 1

        if cur <= first_vis:
            self.rv.scroll_to_index_if_needed(target_idx, animate=True)

        self.state.current = target_idx

    def move_cursor_down(self):
        count = len(self.adapter.items)
        cur = self.state.current
        if cur is None or cur >= count - 1:
            return

        _, last_vis = self.rv.get_fully_visible_range()
        target_idx = cur + 1

        if cur >= last_vis:
            self.rv.scroll_to_index_if_needed(target_idx, animate=True)

        self.state.current = target_idx

    def move_cursor_home(self):
        if not self.adapter.items:
            return
        self.state.current = 0
        self.rv.scroll_to_index_if_needed(0, animate=True)

    def move_cursor_end(self):
        if not self.adapter.items:
            return
        last = len(self.adapter.items) - 1
        self.state.current = last
        self.rv.scroll_to_index_if_needed(last, animate=True)

    def go_parent_directory(self) -> bool:
        """Navigate one level up ('..') if possible."""
        for it in self.adapter.items:
            node = it.get('_node')
            if node is not None and getattr(node, 'name', '') == '..':
                self._open_node(node)
                return True
        return False
    # ------------------------------------------------------------------ #
    #  Open node (Enter / Double-click)
    # ------------------------------------------------------------------ #

    def _open_node(self, node):
        if node is None:
            return

        is_dir = bool(getattr(node, 'is_dir', False)) or getattr(node, 'name', '') == '..'
        if not is_dir:
            if callable(self.on_file_activated):
                self.on_file_activated(node)
            return

        if node.name == '..':
            exited_name = self.vm.engine.current_node.name
            opened = self.vm.open_node(node)
            if not opened:
                return
            new_index = 0
            for i, it in enumerate(self.adapter.items):
                if it.get('text') == exited_name:
                    new_index = i
                    break
            self.state.current = new_index
        else:
            opened = self.vm.open_node(node)
            if not opened:
                return
            self.state.current = 0

        self.state.selected = []
        if self.adapter.items:
            self.rv.scroll_to_index_if_needed(self.state.current, animate=False)
        if callable(self.on_directory_changed):
            self.on_directory_changed(self.vm.engine.current_node)

    # ------------------------------------------------------------------ #
    #  Delete & Create Folder with Popups
    # ------------------------------------------------------------------ #

    def request_delete_selected(self):
        """Prompt user confirmation (if enabled) and delete/queue selected VFS nodes."""
        if not self.allow_operations:
            return

        nodes = [n for n in self.get_selected_nodes() if getattr(n, 'name', '') != '..']
        if not nodes:
            return

        def _do_delete():
            self.vm.delete_selected(nodes)
            self.state.selected = []
            if self.adapter.items:
                self.state.current = min(self.state.current or 0, len(self.adapter.items) - 1)

        if not self.confirm_delete:
            _do_delete()
            return

        from ui_kit.dialogs.styled_popup import StyledConfirmDialog

        if len(nodes) == 1:
            StyledConfirmDialog.show(
                title='file_dialog.title.confirm_delete',
                message='file_dialog.msg.confirm_delete_one',
                tr_args={'name': nodes[0].name},
                confirm_text='file_dialog.btn.delete',
                cancel_text='file_dialog.btn.cancel',
                on_confirm=_do_delete,
            )
        else:
            StyledConfirmDialog.show(
                title='file_dialog.title.confirm_delete',
                message='file_dialog.msg.confirm_delete_many',
                tr_args={'count': len(nodes)},
                confirm_text='file_dialog.btn.delete',
                cancel_text='file_dialog.btn.cancel',
                on_confirm=_do_delete,
            )

    def request_create_folder(self, force: bool = False):
        """Open modal input popup and create a new folder in the current directory."""
        if not self.allow_operations and not force:
            return

        from ui_kit.dialogs.styled_popup import StyledPopup
        from ui_kit.widgets.styled_text_input import StyledTextInput

        name_input = StyledTextInput(
            text='',
            hint_text='file_dialog.hint.folder_name',
            size_x='fill',
            size_y=dp(40),
            multiline=False,
        )

        def _create(popup):
            folder_name = name_input.text.strip()
            if not folder_name:
                return
            created = self.vm.create_directory(folder_name)
            if created is None:
                return
            for idx, it in enumerate(self.adapter.items):
                if it.get('text') == folder_name:
                    self.state.current = idx
                    self.rv.scroll_to_index_if_needed(idx, animate=False)
                    break
            popup.dismiss()

        dlg = StyledPopup(
            title='file_dialog.title.new_folder',
            size_x=dp(380),
            size_y='auto',
            auto_dismiss=False,
            content_widget=name_input,
            actions=[
                {'text': 'file_dialog.btn.cancel', 'style': 'text-button'},
                {'text': 'file_dialog.btn.create', 'style': 'button', 'dismiss': False, 'on_release': _create},
            ],
        )
        name_input.bind(on_text_validate=lambda *_: _create(dlg))
        dlg.open()
        Clock.schedule_once(lambda _dt: setattr(name_input, 'focus', True), 0)

    # ------------------------------------------------------------------ #
    #  Keyboard
    # ------------------------------------------------------------------ #

    def _on_key_down(self, window, key, scancode, codepoint, modifiers):
        if not self.rv.focus:
            return False
        is_ctrl = bool(modifiers and ('ctrl' in modifiers or 'meta' in modifiers))
        total = len(self.adapter.items)

        if is_ctrl:
            if not self.allow_operations and key != 97:
                return False
            if key == 118:  # Ctrl+V (works even in empty folders)
                target_dir = None
                if self.state.current is not None and 0 <= self.state.current < total:
                    cur_node = self.adapter.items[self.state.current].get('_node')
                    if (
                        cur_node is not None
                        and getattr(cur_node, 'is_dir', False)
                        and getattr(cur_node, 'name', '') != '..'
                    ):
                        target_dir = cur_node
                self.vm.paste_into(target_dir)
                return True

            if total == 0:
                return False

            if key == 97 and self.selection_mode == 'multiple':  # Ctrl+A
                self.state.selected = list(range(total))
                return True
            elif key == 100:  # Ctrl+D
                self.request_delete_selected()
                return True
            elif key == 99:  # Ctrl+C
                nodes = [n for n in self.get_selected_nodes() if getattr(n, 'name', '') != '..']
                self.vm.copy_selected(nodes)
                return True
            elif key == 120:  # Ctrl+X
                nodes = [n for n in self.get_selected_nodes() if getattr(n, 'name', '') != '..']
                self.vm.cut_selected(nodes)
                return True
            return False

        if key == 288:  # F7 — create folder (works even in empty folders)
            if self.allow_operations:
                self.request_create_folder()
                return True
            return False

        if total == 0:
            return False

        if key == 273:  # Up
            self.move_cursor_up()
            return True
        elif key == 274:  # Down
            self.move_cursor_down()
            return True
        elif key == 278:  # Home
            self.move_cursor_home()
            return True
        elif key == 279:  # End
            self.move_cursor_end()
            return True
        elif key == 32:  # Space
            if self.selection_mode == 'multiple':
                self.state.toggle(self.state.current)
            else:
                self.state.selected = [self.state.current]
            return True
        elif key == 13:  # Enter
            if 0 <= self.state.current < total:
                node = self.adapter.items[self.state.current]['_node']
                self._open_node(node)
            return True
        elif key == 127 or scancode == 76:  # Delete
            if self.allow_operations:
                self.request_delete_selected()
                return True
            return False

        return False
