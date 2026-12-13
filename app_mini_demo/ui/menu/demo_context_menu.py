"""
Demo: dropdown + two context menus + all modal dialogs + live RU/EN switching
(StyledFileDialog, StyledDirDialog, StyledConfirmDialog, StyledPopup).
"""
from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')

from pathlib import Path

from kivy.app import App
from kivy.metrics import dp

from vfs.local_file_engine import LocalFileEngine
from asset_kit.manager.asset_manager import AssetManager
from ui_kit.dialogs import (
    StyledConfirmDialog,
    StyledDirDialog,
    StyledFileDialog,
    StyledPopup,
)
from ui_kit.widgets import (
    StyledBoxLayout,
    StyledLabel,
    StyledMenu,
    StyledScrollView,
)
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.widgets.styled_tool_bar import StyledToolBar

DEMO_STRINGS = {
    'ru': {
        'toolbar': {'file': 'Файл', 'clear': 'Очистить лог'},
        'menu': {
            'open': 'Открыть файл...',
            'open_multi': 'Открыть несколько...',
            'save': 'Сохранить файл...',
            'select_dir': 'Выбрать папку...',
            'recent': 'Недавние',
            'quit': 'Выход...',
            'copy': 'Копировать',
            'paste': 'Вставить',
            'clear_log': 'Очистить лог...',
            'props': 'Свойства (StyledPopup)',
        },
        'dlg': {
            'open_file': 'Открыть файл',
            'open_files': 'Выберите несколько файлов (Space / Ctrl+A)',
            'save_file': 'Сохранить документ',
            'select_dir': 'Выберите рабочую папку',
            'clear_title': 'Очистка лога',
            'clear_msg': 'Очистить все записи в журнале ({count} шт.)?',
            'clear_btn': 'Очистить',
            'quit_title': 'Выход из приложения',
            'quit_msg': 'Вы действительно хотите закрыть программу?',
            'quit_btn': 'Выйти',
            'stay_btn': 'Остаться',
            'props_title': 'Свойства окружения',
            'props_body': 'Текущая папка VFS:\n{path}\n\nСтрок в журнале: {count}',
            'close': 'Закрыть',
        },
        'log': {
            'ready': 'Готов к работе! Откройте меню «Файл» для проверки всех диалогов.',
            'selected_file': '[open_file] Выбран: {path}',
            'selected_files': '[open_files] Выбрано ({count}): {names}',
            'saved_file': '[save_file] Путь сохранения: {path}',
            'selected_dir': '[select_dir] Папка: {path}',
            'cancelled': '[{tag}] Отменено',
        },
    },
    'en': {
        'toolbar': {'file': 'File', 'clear': 'Clear log'},
        'menu': {
            'open': 'Open File...',
            'open_multi': 'Open Multiple...',
            'save': 'Save File...',
            'select_dir': 'Select Folder...',
            'recent': 'Recent',
            'quit': 'Exit...',
            'copy': 'Copy',
            'paste': 'Paste',
            'clear_log': 'Clear Log...',
            'props': 'Properties (StyledPopup)',
        },
        'dlg': {
            'open_file': 'Open File',
            'open_files': 'Select Multiple Files (Space / Ctrl+A)',
            'save_file': 'Save Document',
            'select_dir': 'Select Working Directory',
            'clear_title': 'Clear Log',
            'clear_msg': 'Clear all log entries ({count})?',
            'clear_btn': 'Clear',
            'quit_title': 'Exit Application',
            'quit_msg': 'Are you sure you want to close the application?',
            'quit_btn': 'Exit',
            'stay_btn': 'Stay',
            'props_title': 'Environment Properties',
            'props_body': 'Current VFS directory:\n{path}\n\nLog lines: {count}',
            'close': 'Close',
        },
        'log': {
            'ready': 'Ready! Open the File menu to test all dialogs.',
            'selected_file': '[open_file] Selected: {path}',
            'selected_files': '[open_files] Selected ({count}): {names}',
            'saved_file': '[save_file] Save path: {path}',
            'selected_dir': '[select_dir] Directory: {path}',
            'cancelled': '[{tag}] Cancelled',
        },
    },
}


class SandApp(App):
    def build(self):
       
        self._mgr = AssetManager.default()
        self._mgr.lang = 'ru'
        self._load_demo_lang(self._mgr.lang)
        
        self._log_lines: list[str] = []
        self._engine = LocalFileEngine(initial_path=Path.cwd())

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(8),
        )

        # --- toolbar ---
        toolbar = StyledToolBar(height=dp(48))
        self._file_btn = toolbar.add_tool('toolbar.file', style='tonal-button')
        toolbar.add_tool(
            'toolbar.clear',
            style='text-button',
            on_release=lambda *_: self._confirm_clear_log(),
        )
        toolbar.add_widget(StyledBoxLayout(style='', size_x='fill'))
        self._lang_dropdown = StyledDropdown(
            trailing_icon='chevron-down',
            style='outlined-dropdown',
            auto_translate=False,
            size_hint=(None, None),
            width=dp(88),
            height=dp(38),
            auto_size=False,
            menu_width_mode='field',
            value=self._mgr.lang,
            items=[
                {'text': 'RU', 'value': 'ru'},
                {'text': 'EN', 'value': 'en'},
            ],
            on_select=self._on_lang_selected,
        )
        toolbar.add_widget(self._lang_dropdown)
        root.add_widget(toolbar)

        # --- log zone ---
        self._log_box = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            auto_size_y=True,
            spacing=dp(2),
        )
        self._log_scroll = StyledScrollView(style='panel')
        self._log_scroll.add_widget(self._log_box)
        root.add_widget(self._log_scroll)

        # --- dropdown (non-modal) ---
        self._menu = StyledMenu(modal=False)
        self._menu.on_item_click = self._on_menu_item
        self._menu.load({'items': self._menu_items()})
        self._menu.attach_dropdown(self._file_btn)

        # --- local context menu (non-modal) ---
        self._ctx_local = StyledMenu(modal=False)
        self._ctx_local.on_item_click = self._on_local_item
        self._ctx_local.load({'items': [
            {'text': 'menu.copy', 'value': 'copy', 'shortcut': 'Ctrl+C'},
            {'text': 'menu.paste', 'value': 'paste', 'shortcut': 'Ctrl+V'},
            {'kind': 'separator'},
            {'text': 'menu.clear_log', 'value': 'clear'},
        ]})
        self._ctx_local.attach_context(self._log_box)

        # --- global context menu (non-modal) ---
        self._ctx_global = StyledMenu(modal=False)
        self._ctx_global.on_item_click = self._on_global_item
        self._ctx_global.load({'items': [
            {'text': 'menu.props', 'value': 'props'},
            {'text': 'menu.quit', 'value': 'quit', 'style': 'menu-item-danger'},
        ]})
        self._ctx_global.attach_context(root)

        self._log('log.ready')
        return root

    def _on_lang_selected(self, _dropdown, value, _item=None) -> None:
        lang = value.get('value') if isinstance(value, dict) else value
        if not lang or lang == self._mgr.lang:
            return
        self._mgr.lang = lang
        self._load_demo_lang(lang)

    def _load_demo_lang(self, lang: str) -> None:
        self._mgr.l10n.add_dict(DEMO_STRINGS['ru'] if lang == 'ru' else DEMO_STRINGS['en'])

    # ------------------------------------------------------------------ #
    #  Menu data
    # ------------------------------------------------------------------ #

    def _menu_items(self) -> list[dict]:
        icon_dir = Path('resources/icons/day')
        open_icon = str(icon_dir / 'file.png') if (icon_dir / 'file.png').is_file() else ''
        save_icon = str(icon_dir / 'download.png') if (icon_dir / 'download.png').is_file() else ''
        exit_icon = str(icon_dir / 'world.png') if (icon_dir / 'world.png').is_file() else ''

        return [
            {'text': 'menu.open', 'value': 'open', 'icon': open_icon, 'shortcut': 'Ctrl+O'},
            {'text': 'menu.open_multi', 'value': 'open_multi', 'icon': open_icon},
            {'text': 'menu.save', 'value': 'save', 'icon': save_icon, 'shortcut': 'Ctrl+S'},
            {'text': 'menu.select_dir', 'value': 'select_dir'},
            {'kind': 'separator'},
            {'text': 'menu.recent', 'has_submenu': True, 'submenu_data': [
                {'kind': 'action', 'text': 'a.txt', 'value': 'doc1', 'auto_translate': False},
                {'kind': 'action', 'text': 'b.jpg', 'value': 'doc2', 'auto_translate': False},
                {'kind': 'action', 'text': 'c.mp3', 'value': 'doc3', 'auto_translate': False},
            ]},
            {'kind': 'separator'},
            {'text': 'menu.quit', 'value': 'quit', 'icon': exit_icon, 'style': 'menu-item-danger'},
        ]

    # ------------------------------------------------------------------ #
    #  Dialogs launchers
    # ------------------------------------------------------------------ #

    def _open_single_file(self):
        StyledFileDialog.open_file(
            self._engine,
            title='dlg.open_file',
            on_select=lambda path: self._log('log.selected_file', path=path),
            on_cancel=lambda: self._log('log.cancelled', tag='open_file'),
        )

    def _open_multiple_files(self):
        StyledFileDialog.open_files(
            self._engine,
            title='dlg.open_files',
            on_select=lambda paths: self._log(
                'log.selected_files',
                count=len(paths),
                names=', '.join(Path(p).name for p in paths),
            ),
            on_cancel=lambda: self._log('log.cancelled', tag='open_files'),
        )

    def _save_file(self):
        StyledFileDialog.save_file(
            self._engine,
            title='dlg.save_file',
            default_ext='.txt',
            on_select=lambda path: self._log('log.saved_file', path=path),
            on_cancel=lambda: self._log('log.cancelled', tag='save_file'),
        )

    def _select_directory(self):
        StyledDirDialog.select_dir(
            self._engine,
            title='dlg.select_dir',
            on_select=lambda path: self._log('log.selected_dir', path=path),
            on_cancel=lambda: self._log('log.cancelled', tag='select_dir'),
        )

    def _confirm_clear_log(self):
        if not self._log_lines:
            return
        StyledConfirmDialog.show(
            title='dlg.clear_title',
            message='dlg.clear_msg',
            tr_args={'count': len(self._log_lines)},
            confirm_text='dlg.clear_btn',
            cancel_text='file_dialog.btn.cancel',
            on_confirm=self._clear_log,
        )

    def _confirm_quit(self):
        StyledConfirmDialog.show(
            title='dlg.quit_title',
            message='dlg.quit_msg',
            confirm_text='dlg.quit_btn',
            cancel_text='dlg.stay_btn',
            on_confirm=self.stop,
        )

    def _show_properties_popup(self):
        info = StyledLabel(
            text='dlg.props_body',
            tr_args={'path': str(self._engine.current_dir), 'count': len(self._log_lines)},
            size_x='fill',
            size_y='auto',
            font_size='14sp',
            halign='left',
            valign='top',
        )
        StyledPopup(
            title='dlg.props_title',
            size_x=dp(440),
            size_y='auto',
            show_close_button=True,
            content_widget=info,
            actions=[
                {'text': 'dlg.close', 'style': 'button'},
            ],
        ).open()

    # ------------------------------------------------------------------ #
    #  Callbacks
    # ------------------------------------------------------------------ #

    def _on_menu_item(self, item, path, menu):
        val = item.value
        if val == 'open':
            self._open_single_file()
        elif val == 'open_multi':
            self._open_multiple_files()
        elif val == 'save':
            self._save_file()
        elif val == 'select_dir':
            self._select_directory()
        elif val == 'quit':
            self._confirm_quit()
        else:
            self._log(f'[dropdown] value={val!r} text={item.text!r}', auto_translate=False)

    def _on_local_item(self, item, path, menu):
        if item.value == 'clear':
            self._confirm_clear_log()
        else:
            self._log(f'[local] value={item.value!r} text={item.text!r}', auto_translate=False)

    def _on_global_item(self, item, path, menu):
        if item.value == 'props':
            self._show_properties_popup()
        elif item.value == 'quit':
            self._confirm_quit()
        else:
            self._log(f'[global] value={item.value!r} text={item.text!r}', auto_translate=False)

    # ------------------------------------------------------------------ #
    #  Log
    # ------------------------------------------------------------------ #

    def _clear_log(self):
        self._log_box.clear_widgets()
        self._log_lines.clear()

    def _log(self, text: str, *, auto_translate: bool = True, **tr_args):
        self._log_lines.append(text)
        lbl = StyledLabel(
            text=text,
            auto_translate=auto_translate,
            tr_args=tr_args,
            style='card-body',
            size_hint=(1, None),
            auto_size_y=True,
            halign='left',
            valign='top',
        )
        lbl.bind(width=lambda *_: setattr(lbl, 'text_size', (lbl.width, None)))
        self._log_box.add_widget(lbl, index=len(self._log_box.children))


if __name__ == '__main__':
    SandApp().run()
