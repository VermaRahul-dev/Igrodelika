"""
Demo: StyledMenuBar with post-open layout dump.

Open 'File' → 0.3s later the app prints layout for every item
(x, width, text_size, halign, font_size, arrow width).
That tells us why letters look misaligned.

Run:
    python demo-ui/demo_menu_panel_asset.py
"""
from __future__ import annotations

from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp

from asset_kit.manager.asset_manager import AssetManager
from ui_kit.widgets import (
    StyledBoxLayout,
    StyledLabel,
    StyledMenuBar,
    StyledScrollView,
)


class SandApp(App):
    def build(self):
        self._log_lines: list[str] = []

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(8),
        )

        self._menubar = StyledMenuBar()
        self._menubar.on_item_click = self._on_menu_item
        root.add_widget(self._menubar)

        # observe button presses to schedule dump
        for name, btn in self._menubar._buttons.items():
            btn.bind(on_release=lambda inst, n=name: self._schedule_dump(n))

        self._log_box = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            auto_size_y=True,
            spacing=dp(2),
        )
        log_scroll = StyledScrollView(style='panel')
        log_scroll.add_widget(self._log_box)
        root.add_widget(log_scroll)

        demo_dir = Path(__file__).resolve().parent
        mgr = AssetManager.default()
        

        try:
            loaded = mgr.load_menubar_from_file('app', self._menubar)
            self._log(f'loaded menus: {loaded}')
        except FileNotFoundError as e:
            self._log(f'ERROR: {e}')

        # hook the newly created buttons too (menubar was empty before load)
        for name, btn in self._menubar._buttons.items():
            if not getattr(btn, '_dump_hooked', False):
                btn.bind(on_release=lambda inst, n=name: self._schedule_dump(n))
                btn._dump_hooked = True

        return root

    # ------------------------------------------------------------------ #
    #  Dump
    # ------------------------------------------------------------------ #

    def _schedule_dump(self, name: str):
        Clock.schedule_once(lambda dt: self._dump_positions(name), 0.3)

    def _dump_positions(self, name: str = 'File', *_):
        menu = self._menubar.get_menu(name)
        if menu is None:
            print(f'no {name} menu')
            return

        print(f'\n=== {name} menu layout (after open) ===')
        print(f'  menu.x={menu.x:.1f}  menu.width={menu.width:.1f}')
        for entry in menu._entries:
            if not hasattr(entry, '_text_col') or entry._text_col is None:
                print(f'  [non-item] {type(entry).__name__}')
                continue
            icon = entry._icon_widget
            tc = entry._text_col
            prim = entry._primary
            arrow = getattr(entry, '_arrow', None)
            arrow_w = arrow.width if arrow is not None else 0
            print(
                f'  text={entry.text!r:16}'
                f' item.x={entry.x:7.1f}'
                f' icon.w={icon.width:5.1f}'
                f' tc.x={tc.x:7.1f}'
                f' tc.w={tc.width:6.1f}'
                f' prim.x={prim.x if prim else 0:7.1f}'
                f' prim.w={prim.width if prim else 0:6.1f}'
                f' prim.ts={prim.text_size if prim else None}'
                f' halign={prim.halign if prim else None!r}'
                f' fs={prim.font_size if prim else None!r}'
                f' arrow.w={arrow_w:5.1f}'
                f' spacing={entry.spacing}'
            )

    # ------------------------------------------------------------------ #
    #  Callback
    # ------------------------------------------------------------------ #

    def _on_menu_item(self, item, path, menu):
        self._log(f'value={item.value!r} text={item.text!r} path={path!r}')

    # ------------------------------------------------------------------ #
    #  Log
    # ------------------------------------------------------------------ #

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