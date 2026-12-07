"""
StyledMenuBar — horizontal desktop-style menubar.

A row of StyledButton entries ("File", "Edit", ...). Each entry owns a
non-modal StyledMenu (modal=False) that opens under the button on click.

Because the menu is non-modal, clicking another entry while a menu is
open:
    - closes the current menu (StyledMenu._on_window_touch, no swallow)
    - lets the click reach the new button
    - opens the new menu in one click

Behaviour:
    click button         → open its menu under the button (toggle)
    click another button → close current, open the new one
    click the same again → close
    click outside        → close (click passes through)
    Esc                  → close

Menus are loaded from files (.json / .menu / .txt) or built inline.
One file = one menu; file stem = menu name (e.g. File.menu → "File").

Callback:
    on_item_click(item, path, menu) — same shape as StyledMenu.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from kivy.metrics import dp
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout

from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..styled_button import StyledButton
from .menu import StyledMenu
from asset_kit.manager.asset_manager import AssetManager
from asset_kit.menu_parser import MenuParser


class StyledMenuBar(StyledWidgetMixin, BoxLayout):
    """Horizontal row of menus (File / Edit / View / Help)."""

    on_item_click = ObjectProperty(None, allownone=True)
    button_style = StringProperty('menubar-item')

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'menubar')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (1, None))
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('height', dp(32))
        kwargs.setdefault('spacing', 0)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._menus: dict[str, StyledMenu] = {}
        self._buttons: dict[str, StyledButton] = {}
        self._current: str | None = None

        super().__init__(**kwargs)

        self.bind(pos=self._redraw, size=self._redraw)
        self._init_style(theme, explicit)

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def add_menu(self, name: str, data_or_entries: Any) -> StyledMenu:
        """Add a menu under a new menubar button.

        data_or_entries:
            str | Path         — asset name or path to .json / .menu / .txt
            list[dict]         — pre-parsed entry specs
            dict               — raw menu data ({"items": [...]})
        """
        if isinstance(data_or_entries, (str, Path)):
            entries = AssetManager.default().load_menu(data_or_entries)
        elif isinstance(data_or_entries, list):
            entries = data_or_entries
        else:
            entries = MenuParser.parse_data(data_or_entries)

        btn = StyledButton(
            text=name,
            style=self.button_style,
            theme=self._style_theme,
            size_hint=(None, None),
            auto_size=True,
        )
        btn.bind(on_release=lambda inst, n=name: self._on_button_release(n))
        self.add_widget(btn)
        self._buttons[name] = btn

        menu = StyledMenu(theme=self._style_theme, modal=False)
        menu.on_item_click = self._forward_item_click
        menu.load_entries(entries)
        # keep _current in sync when the menu closes on its own
        menu.bind(is_open=lambda inst, val, n=name: self._on_menu_open_changed(n, val))
        self._menus[name] = menu

        return menu

    def load_from_dir(self, path: str | Path) -> list[str]:
        """Load one menu per file in `path` (sorted). File stem = menu name."""
        return AssetManager.default().load_menubar_from_dir(path, self)

    def close_all(self) -> None:
        self._close_current()

    def get_menu(self, name: str) -> StyledMenu | None:
        return self._menus.get(name)

    def get_button(self, name: str) -> StyledButton | None:
        return self._buttons.get(name)

    # ------------------------------------------------------------------ #
    #  Internals
    # ------------------------------------------------------------------ #

    def _on_button_release(self, name: str) -> None:
        same = (self._current == name)
        self._close_current()
        if same:
            return

        menu = self._menus.get(name)
        btn = self._buttons.get(name)
        if menu is None or btn is None:
            return

        menu.open_at(btn, align='left', offset=(0, -dp(2)))
        self._current = name
        self._set_button_active(name, True)

    def _close_current(self) -> None:
        if self._current is None:
            return
        name = self._current
        self._current = None
        self._set_button_active(name, False)
        menu = self._menus.get(name)
        if menu is not None and menu.is_open:
            menu.close_all()

    def _on_menu_open_changed(self, name: str, is_open: bool) -> None:
        # If the menu closed itself (outside click / Esc / item click),
        # drop the menubar's notion of the current menu too.
        if not is_open and self._current == name:
            self._current = None
            self._set_button_active(name, False)

    def _set_button_active(self, name: str, active: bool) -> None:
        btn = self._buttons.get(name)
        if btn is None:
            return
        btn.style = 'menubar-item-active' if active else self.button_style

    def _forward_item_click(self, item, path, menu) -> None:
        cb = self.on_item_click
        if callable(cb):
            cb(item, path, menu)


from kivy.factory import Factory
Factory.register('StyledMenuBar', cls=StyledMenuBar)