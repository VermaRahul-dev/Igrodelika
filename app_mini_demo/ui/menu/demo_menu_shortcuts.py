"""
Demo: menus + shortcuts + context menus, with width diagnostics.

- Click 'File'              → dropdown with visible shortcut hints.
- Right-click on log lines  → local context menu.
- Right-click anywhere else → global context menu.
- Press Ctrl+O / Ctrl+S / Ctrl+Shift+S / F2 anywhere → same as menu click.

At startup (and again 1s later) prints per-item width numbers so we can
see why the menu is sized the way it is.

Run:
    python demo_menu_shortcuts.py
"""
from __future__ import annotations

# --- MUST be first kivy import ---
from kivy.config import Config
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from ui_kit.widgets import (
    StyledBoxLayout,
    StyledButton,
    StyledLabel,
    StyledMenu,
    StyledMenuItem,
    StyledScrollView,
)


MENU_DATA = [
    {'text': 'Открыть', 'value': 'open', 'shortcut': 'Ctrl+O'},
    {'text': 'Сохранить', 'value': 'save', 'shortcut': 'Ctrl+S'},
    {'text': 'Сохранить как…', 'value': 'save as', 'shortcut': 'Ctrl+Shift+S'},
    {'kind': 'separator'},
    {'text': 'Справка', 'value': 'help', 'shortcut': 'F2'},
    {'kind': 'separator'},
    {'text': 'Выход', 'value': 'quit', 'style': 'menu-item-danger'},
]


class SandApp(App):
    def build(self):
        self._log_lines: list[str] = []
        self._shortcuts: dict[tuple, str] = {}

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(8),
        )

        # --- toolbar ---
        toolbar = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(48),
            spacing=dp(8),
            style='toolbar',
        )
        self._file_btn = StyledButton(
            text='File', size_hint=(None, None),
            style='tonal-button',
        )
        toolbar.add_widget(self._file_btn)
        toolbar.add_widget(StyledButton(
            text='Clear log', size_hint=(None, None),
            style='text-button', on_release=lambda *_: self._clear_log(),
        ))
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

        # --- dropdown ---
        self._menu = StyledMenu()
        self._menu.on_item_click = self._on_menu_item
        self._menu.load({'items': MENU_DATA})
        self._menu.attach_dropdown(self._file_btn)

        # --- local context menu ---
        self._ctx_local = StyledMenu()
        self._ctx_local.on_item_click = self._on_local_item
        self._ctx_local.load({'items': [
            {'text': 'Копировать', 'value': 'copy', 'shortcut': 'Ctrl+C'},
            {'text': 'Вставить', 'value': 'paste', 'shortcut': 'Ctrl+V'},
            {'kind': 'separator'},
            {'text': 'Очистить лог', 'value': 'clear'},
        ]})
        self._ctx_local.attach_context(self._log_box)

        # --- global context menu ---
        self._ctx_global = StyledMenu()
        self._ctx_global.on_item_click = self._on_global_item
        self._ctx_global.load({'items': [
            {'text': 'Свойства', 'value': 'props'},
            {'text': 'Выход', 'value': 'quit', 'style': 'menu-item-danger'},
        ]})
        self._ctx_global.attach_context(root)

        # --- shortcuts ---
        self._register_shortcuts(self._menu)
        Window.bind(on_keyboard=self._on_keyboard)

        # --- width diagnostics (startup + 1s later) ---
        self._dump_widths('build')
        Clock.schedule_once(lambda dt: self._dump_widths('1s after build'), 1.0)

        self._log('готово — Ctrl+O / Ctrl+S / Ctrl+Shift+S / F2')
        return root

    # ------------------------------------------------------------------ #
    #  Diagnostics
    # ------------------------------------------------------------------ #

    def _dump_widths(self, tag: str):
        menu = self._menu
        print(f'\n=== width dump ({tag}) ===')
        print(f'  menu.width={menu.width:.1f}  '
              f'min_width={menu.min_width:.1f}  '
              f'max_width={menu.max_width:.1f}')
        for e in menu._entries:
            if not isinstance(e, StyledMenuItem):
                print(f'  [non-item] {type(e).__name__}')
                continue
            mw = e.minimum_width()
            sc_w = e._shortcut_label.width if e._shortcut_label else 0
            arrow_w = e._arrow.width if e._arrow else 0
            icon_w = (e.icon_size if e.icon else 0)
            print(
                f'  {e.text!r:20} '
                f'min_w={mw:7.1f} '
                f'sc_w={sc_w:5.1f} '
                f'arrow_w={arrow_w:5.1f} '
                f'icon_w={icon_w:5.1f} '
                f'tc_w={e._text_col.width:6.1f}'
            )
    def _dump_on_open(self, *_):
        # called by the open path; gives us a snapshot after layout
        Clock.schedule_once(lambda dt: self._dump_widths('after open'), 0.1)

    # ------------------------------------------------------------------ #
    #  Shortcuts
    # ------------------------------------------------------------------ #

    def _register_shortcuts(self, menu):
        for item in self._iter_menu_items(menu):
            if not item.shortcut:
                continue
            parsed = self._parse_shortcut(item.shortcut)
            if parsed is None:
                print(f'warning: cannot parse shortcut {item.shortcut!r}')
                continue
            key, mods = parsed
            self._shortcuts[(key, tuple(sorted(mods)))] = item.value

    def _iter_menu_items(self, menu):
        for entry in menu._entries:
            if isinstance(entry, StyledMenuItem):
                yield entry

    @staticmethod
    def _parse_shortcut(text: str):
        if not text:
            return None
        parts = [p.strip().lower() for p in text.split('+') if p.strip()]
        if not parts:
            return None
        mods = set()
        key = None
        for p in parts:
            if p in ('ctrl', 'control'):
                mods.add('ctrl')
            elif p == 'shift':
                mods.add('shift')
            elif p == 'alt':
                mods.add('alt')
            elif p in ('meta', 'cmd', 'super', 'win'):
                mods.add('meta')
            elif len(p) == 1:
                key = p
            elif p in ('f1', 'f2', 'f3', 'f4', 'f5', 'f6',
                       'f7', 'f8', 'f9', 'f10', 'f11', 'f12'):
                key = p
            else:
                return None
        if key is None:
            return None
        return key, mods

    def _on_keyboard(self, window, key, scancode, codepoint, modifiers):
        candidate_key = None
        if codepoint and len(codepoint) == 1:
            candidate_key = codepoint.lower()
        elif 32 <= key < 128:
            candidate_key = chr(key).lower()
        else:
            key_codes = {
                282: 'f1', 283: 'f2', 284: 'f3', 285: 'f4',
                286: 'f5', 287: 'f6', 288: 'f7', 289: 'f8',
                290: 'f9', 291: 'f10', 292: 'f11', 293: 'f12',
            }
            candidate_key = key_codes.get(key)

        if candidate_key is None:
            return False

        mods = set()
        for m in modifiers:
            ml = m.lower()
            if ml in ('ctrl', 'control'):
                mods.add('ctrl')
            elif ml == 'shift':
                mods.add('shift')
            elif ml == 'alt':
                mods.add('alt')
            elif ml in ('meta', 'cmd', 'super', 'win'):
                mods.add('meta')

        combo = (candidate_key, tuple(sorted(mods)))
        value = self._shortcuts.get(combo)
        if value is None:
            return False

        self._trigger_menu_action(value)
        return True

    def _trigger_menu_action(self, value):
        item = self._find_item_by_value(self._menu, value)
        if item is None:
            self._log(f'[shortcut] {value!r} (no item)')
            return
        self._menu._on_item_release(item)

    def _find_item_by_value(self, menu, value):
        for entry in menu._entries:
            if isinstance(entry, StyledMenuItem) and entry.value == value:
                return entry
        return None

    # ------------------------------------------------------------------ #
    #  Callbacks
    # ------------------------------------------------------------------ #

    def _on_menu_item(self, item, path, menu):
        self._log(f'[dropdown] value={item.value!r} text={item.text!r}')
        self._dump_on_open()

    def _on_local_item(self, item, path, menu):
        self._log(f'[local] value={item.value!r} text={item.text!r}')
        if item.value == 'clear':
            self._clear_log()

    def _on_global_item(self, item, path, menu):
        self._log(f'[global] value={item.value!r} text={item.text!r}')

    # ------------------------------------------------------------------ #
    #  Log
    # ------------------------------------------------------------------ #

    def _clear_log(self):
        self._log_box.clear_widgets()
        self._log_lines.clear()

    def _log(self, text: str):
        self._log_lines.append(text)
        lbl = StyledLabel(
            text=text,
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