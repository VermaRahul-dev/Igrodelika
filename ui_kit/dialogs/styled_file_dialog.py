from __future__ import annotations

import shlex
from pathlib import Path
from typing import Callable, Iterable

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, OptionProperty, StringProperty

from ..widgets.file_navigator.file_navigator import FileNavigator
from ..widgets.layouts import StyledBoxLayout
from ..widgets.styled_label import StyledLabel
from ..widgets.styled_text_input import StyledTextInput
from ..widgets.styled_tool_bar import StyledToolBar
from .styled_popup import StyledPopup


class StyledFileDialog(StyledPopup):
    """Modal file/directory dialog powered by VFS FileNavigator and StyledToolBar."""

    mode = OptionProperty('open_file', options=('open_file', 'save_file', 'select_dir'))
    multiple = BooleanProperty(False)
    allow_create_dir = BooleanProperty(False)
    default_filename = StringProperty('')
    default_ext = StringProperty('')
    filters = ListProperty([])  # e.g. ['.json', '.kv', '.png']
    allow_file_operations = BooleanProperty(False)

    def __init__(
        self,
        engine=None,
        *,
        initial_path=None,
        mode: str = 'open_file',
        multiple: bool = False,
        allow_create_dir: bool | None = None,
        title: str = '',
        default_filename: str = '',
        default_ext: str = '',
        filters: Iterable[str] | None = None,
        allow_file_operations: bool = False,
        on_select: Callable | None = None,
        on_cancel: Callable[[], None] | None = None,
        **kwargs,
    ):
        self.mode = str(mode)
        self.multiple = bool(multiple) and self.mode == 'open_file'
        self.allow_create_dir = (
            (self.mode in ('save_file', 'select_dir'))
            if allow_create_dir is None
            else bool(allow_create_dir)
        )
        self.default_filename = str(default_filename)
        self.default_ext = str(default_ext)
        self.filters = [str(f).lower() for f in filters] if filters else []
        self.allow_file_operations = bool(allow_file_operations)
        self._on_select_cb = on_select
        self._on_cancel_cb = on_cancel

        if not title:
            if self.mode == 'open_file' and self.multiple:
                title = 'file_dialog.title.open_files'
            else:
                title = {
                    'open_file': 'file_dialog.title.open_file',
                    'save_file': 'file_dialog.title.save_file',
                    'select_dir': 'file_dialog.title.select_dir',
                }.get(self.mode, 'file_dialog.title.open_file')

        kwargs.setdefault('title', title)
        kwargs.setdefault('size_x', dp(580))
        kwargs.setdefault('size_y', dp(500))

        confirm_label = {
            'open_file': 'file_dialog.btn.open',
            'save_file': 'file_dialog.btn.save',
            'select_dir': 'file_dialog.btn.select',
        }.get(self.mode, 'file_dialog.btn.ok')

        super().__init__(
            actions=[
                {
                    'text': 'file_dialog.btn.cancel',
                    'style': 'text-button',
                    'on_release': lambda _p: self._cancel(),
                },
                {
                    'text': confirm_label,
                    'style': 'button',
                    'dismiss': False,
                    'on_release': lambda _p: self._confirm(),
                },
            ],
            **kwargs,
        )

        root_body = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            spacing=dp(8),
        )

        # Объявляем заранее, т.к. FileNavigator вызывает on_selection_changed прямо в __init__
        self.navigator = None
        self._name_input: StyledTextInput | None = None

        # Center VFS FileNavigator (сам создаёт LocalFileEngine, если engine=None)
        self.navigator = FileNavigator(
            initial_path=initial_path,
            engine=engine,
            allow_operations=self.allow_file_operations,
            confirm_delete=True,
            selection_mode='multiple' if self.multiple else 'single',
            size_x='fill',
            size_y='fill',
            on_selection_changed=self._on_nav_selection,
            on_file_activated=self._on_nav_file_activated,
            on_directory_changed=self._on_nav_dir_changed,
        )

        # Top StyledToolBar: [Up] | [Current Path] | [+ Folder] [Delete]
        toolbar = StyledToolBar(
            height=dp(44),
            padding=[dp(4), dp(4), dp(4), dp(4)],
            spacing=dp(4),
        )
        toolbar.add_tool(
            icon='arrow-up',
            tool_id='up',
            on_release=lambda _id: self.navigator.go_parent_directory(),
        )
        toolbar.add_divider()
        self._path_lbl = toolbar.add_text(
            text=self._current_dir_str(self.navigator.engine),
            auto_translate=False,
            font_size='13sp',
            shorten=True,
            shorten_from='left',
        )
        if self.allow_create_dir or self.allow_file_operations:
            toolbar.add_divider()
        if self.allow_create_dir:
            toolbar.add_tool(
                icon='folder-plus-outline',
                tool_id='new_folder',
                on_release=lambda _id: self.navigator.request_create_folder(force=True),
            )
        if self.allow_file_operations:
            toolbar.add_tool(
                icon='delete-outline',
                tool_id='delete',
                on_release=lambda _id: self.navigator.request_delete_selected(),
            )
        root_body.add_widget(toolbar)
        root_body.add_widget(self.navigator)

        # Bottom filename input (for open_file / save_file)
        if self.mode in ('open_file', 'save_file'):
            bottom_bar = StyledBoxLayout(
                orientation='horizontal',
                style='',
                size_x='fill',
                size_y='auto',
                align_items='center',
                spacing=dp(8),
            )
            name_lbl = StyledLabel(
                text='file_dialog.label.files' if self.multiple else 'file_dialog.label.filename',
                size_x='auto',
                size_y='auto',
                font_size='14sp',
            )
            self._name_input = StyledTextInput(
                text=self.default_filename,
                hint_text='file_dialog.hint.filename',
                size_x='fill',
                size_y=dp(38),
                multiline=False,
            )
            bottom_bar.add_widget(name_lbl)
            bottom_bar.add_widget(self._name_input)
            root_body.add_widget(bottom_bar)

        self.set_content(root_body)
    def open(self, *largs, **kwargs):
        super().open(*largs, **kwargs)
        if self._name_input is not None and self.mode == 'save_file':
            Clock.schedule_once(lambda _dt: setattr(self._name_input, 'focus', True), 0)
        return self

    # ------------------------------------------------------------------ #
    #  Internal helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _current_dir_str(engine) -> str:
        cur = getattr(engine, 'current_node', None)
        if cur is None:
            return ''
        raw = getattr(cur, 'internal_data', None) or getattr(cur, 'path', None) or getattr(cur, 'name', '')
        return str(raw)

    def _on_nav_dir_changed(self, _node):
        self._path_lbl.text = self._current_dir_str(self.navigator.vm.engine)

    def _on_nav_selection(self, nodes: list):
        if self._name_input is None:
            return
        files = [
            n for n in nodes
            if getattr(n, 'name', '') != '..' and not getattr(n, 'is_dir', False)
        ]
        if not files:
            return
        if self.multiple and len(files) > 1:
            self._name_input.text = ' '.join(f'"{f.name}"' for f in files)
        else:
            self._name_input.text = files[0].name

    def _on_nav_file_activated(self, node):
        if self.mode == 'open_file' and not getattr(node, 'is_dir', False):
            if self._name_input is not None:
                self._name_input.text = getattr(node, 'name', '')
            self._confirm()

    def _matches_filter(self, path: Path) -> bool:
        if not self.filters:
            return True
        return path.suffix.lower() in self.filters

    def _resolve_selection(self) -> str | list[str] | None:
        base_dir = Path(self._current_dir_str(self.navigator.vm.engine))
        selected = self.navigator.get_selected_nodes()

        if self.mode == 'select_dir':
            if selected:
                node = selected[0]
                if getattr(node, 'is_dir', False) and getattr(node, 'name', '') != '..':
                    raw = getattr(node, 'internal_data', None)
                    return str(Path(raw)) if raw else str(base_dir / node.name)
            return str(base_dir)

        if self.multiple:
            paths: list[str] = []
            files = [
                n for n in selected
                if getattr(n, 'name', '') != '..' and not getattr(n, 'is_dir', False)
            ]
            if files:
                for n in files:
                    raw = getattr(n, 'internal_data', None)
                    p = Path(raw) if raw else (base_dir / n.name)
                    if p.exists() and self._matches_filter(p):
                        paths.append(str(p))
            elif self._name_input is not None and self._name_input.text.strip():
                try:
                    names = shlex.split(self._name_input.text.strip())
                except ValueError:
                    names = [self._name_input.text.strip()]
                for name in names:
                    p = (base_dir / name).resolve()
                    if p.exists() and p.is_file() and self._matches_filter(p):
                        paths.append(str(p))
            return paths if paths else None

        typed = self._name_input.text.strip() if self._name_input is not None else ''
        if not typed:
            return None

        if self.mode == 'save_file' and self.default_ext and not Path(typed).suffix:
            ext = self.default_ext if self.default_ext.startswith('.') else f'.{self.default_ext}'
            typed += ext

        full_path = base_dir / typed
        if self.mode == 'open_file' and not full_path.exists():
            return None

        if not self._matches_filter(full_path):
            return None

        return str(full_path)

    def _confirm(self):
        result = self._resolve_selection()
        if not result:
            if self._name_input is not None and hasattr(self._name_input, 'shake'):
                self._name_input.shake()
            return
        self.dismiss()
        if callable(self._on_select_cb):
            self._on_select_cb(result)

    def _cancel(self):
        self.dismiss()
        if callable(self._on_cancel_cb):
            self._on_cancel_cb()

    # ------------------------------------------------------------------ #
    #  Ergonomic static constructors
    # ------------------------------------------------------------------ #

    @classmethod
    def open_file(cls, engine=None, *, on_select: Callable[[str], None], **kwargs) -> StyledFileDialog:
        dlg = cls(engine, mode='open_file', multiple=False, on_select=on_select, **kwargs)
        dlg.open()
        return dlg

    @classmethod
    def open_files(cls, engine=None, *, on_select: Callable[[list[str]], None], **kwargs) -> StyledFileDialog:
        dlg = cls(engine, mode='open_file', multiple=True, on_select=on_select, **kwargs)
        dlg.open()
        return dlg

    @classmethod
    def save_file(cls, engine=None, *, on_select: Callable[[str], None], **kwargs) -> StyledFileDialog:
        dlg = cls(engine, mode='save_file', on_select=on_select, **kwargs)
        dlg.open()
        return dlg


class StyledDirDialog(StyledFileDialog):
    """Modal directory chooser dialog."""

    def __init__(self, engine=None, **kwargs):
        kwargs['mode'] = 'select_dir'
        super().__init__(engine, **kwargs)

    @classmethod
    def select_dir(cls, engine=None, *, on_select: Callable[[str], None], **kwargs) -> StyledDirDialog:
        dlg = cls(engine, on_select=on_select, **kwargs)
        dlg.open()
        return dlg


Factory.register('StyledFileDialog', cls=StyledFileDialog)
Factory.register('StyledDirDialog', cls=StyledDirDialog)
