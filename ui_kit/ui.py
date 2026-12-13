"""
UI — convenience layer on top of StyledWidget.

Responsibilities:
- `load_theme`: load a theme by name from AssetManager and optionally apply it.
- `apply_theme`: switch the global theme (Theme instance or name), recolor all tracked widgets.
- `switch_mode`: toggle or set 'light' / 'dark' mode on the active theme.
- `refresh_all` / `refresh_widget`: re-apply style on tracked widgets.
- `refresh_style`: re-apply a specific style rule across all matching widgets.
- `style_widget`: best-effort styling of a plain Kivy widget.
"""
from __future__ import annotations

from kivy.core.window import Window

from asset_kit.manager.asset_manager import AssetManager

from .assets import Style, Theme, WidgetTracker
from .widgets import *


class UI:
    """Static API; no instances."""

    # ------------------------------------------------------------------ #
    #  Refresh
    # ------------------------------------------------------------------ #

    @classmethod
    def refresh_widget(cls, widget, theme=None, force: bool = False):
        """Re-apply style on a widget; recurse into containers."""
        if isinstance(widget, StyledWidgetMixin):
            widget.refresh(theme or widget._style_theme, force=force)
        for child in getattr(widget, 'children', ()):
            cls.refresh_widget(child, theme, force)

    @classmethod
    def refresh_all(
        cls,
        theme: Theme,
        force: bool = False,
        only_previous: Theme | None = None,
    ):
        """Re-apply `theme` on all tracked widgets."""
        for w in WidgetTracker.iterate():
            if (
                only_previous is None
                or w._style_theme is only_previous
                or w._style_theme is None
            ):
                w.refresh(theme, force=force)

    @classmethod
    def refresh_style(cls, style_name: str, force: bool = True) -> int:
        """Re-apply `style_name` on every tracked widget that uses it."""
        count = 0
        for w in WidgetTracker.iterate():
            if getattr(w, 'style', None) == style_name:
                w.refresh(w._style_theme, force=force)
                count += 1
        return count

    # ------------------------------------------------------------------ #
    #  Theme Loading & Switching
    # ------------------------------------------------------------------ #

    @classmethod
    def load_theme(
        cls,
        name: str,
        mode: str | bool | None = None,
        apply: bool = True,
    ) -> Theme:
        """Load a theme by name from AssetManager and optionally apply it."""
        if AssetManager.shared is None:
            raise RuntimeError("AssetManager.shared is not configured.")

        theme = AssetManager.shared.load_theme(name)
        if mode is not None:
            theme.switch_mode(mode)
        if apply:
            cls.apply_theme(theme)
        return theme

    @classmethod
    def apply_theme(
        cls,
        theme: Theme | str,
        mode: str | bool | None = None,
    ) -> Theme:
        """Set the global theme (instance or name), update Window.clearcolor, and refresh widgets."""
        if isinstance(theme, str):
            return cls.load_theme(theme, mode=mode, apply=True)

        if mode is not None:
            theme.switch_mode(mode)

        old = Theme.shared
        Theme.shared = theme
        if AssetManager.shared is not None:
            AssetManager.shared.theme = theme

        theme.bind_change(cls._on_theme_mutated)
        Window.clearcolor = theme.palette['surface']
        cls.refresh_all(theme, force=(old is theme), only_previous=old)
        return theme

    @classmethod
    def _on_theme_mutated(cls, theme: Theme) -> None:
        """Called automatically when `theme.switch_mode(...)` mutates an active theme."""
        if theme is Theme.shared:
            Window.clearcolor = theme.palette['surface']
            cls.refresh_all(theme, force=True, only_previous=theme)

    @classmethod
    def switch_mode(
        cls,
        mode: str | bool | None = None,
        is_dark: bool | None = None,
    ) -> Theme | None:
        """Switch 'light' / 'dark' mode on the currently active theme."""
        theme = cls.current_theme()
        if theme is not None:
            theme.switch_mode(mode=mode, is_dark=is_dark)
        return theme

    @staticmethod
    def current_theme() -> Theme | None:
        """Return the currently active global theme."""
        if AssetManager.shared is not None and AssetManager.shared.theme is not None:
            return AssetManager.shared.theme
        return Theme.shared

    # ------------------------------------------------------------------ #
    #  Style a plain Kivy widget (best effort)
    # ------------------------------------------------------------------ #

    @classmethod
    def style_widget(cls, widget, style_name: str, theme: Theme | None = None):
        """Apply `style_name` to any widget, writing only existing attrs."""
        theme = theme or UI.current_theme()
        props = Style.resolve(style_name, theme)
        for name, value in props.items():
            if hasattr(widget, name):
                setattr(widget, name, value)
        return theme

