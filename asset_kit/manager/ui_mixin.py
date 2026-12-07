from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..asset_cache import CacheScope
from ..asset_entry import AssetEntry, AssetOrigin
from ._protocol import AssetManagerProtocol


class UIAssetsMixin:
    """Themes, UI styles, menubars, menus and fonts management."""

    def _init_mixins(self: AssetManagerProtocol) -> None:
        self._active_theme: Any = None
        self._theme_fallback_factory: Callable[[str], Any] | None = None
        self._style_applier: Callable[[dict[str, Any]], None] | None = None
        self._style_resetter: Callable[[str | None], None] | None = None

        super_init = getattr(super(), '_init_mixins', None)
        if callable(super_init):
            super_init()

    # ------------------------------------------------------------------ #
    #  Domain Hooks Registration
    # ------------------------------------------------------------------ #

    def configure_themes(
        self: AssetManagerProtocol,
        from_dict: Callable[[dict[str, Any], str], Any],
        to_dict: Callable[[Any], dict[str, Any]] | None = None,
        fallback_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.io.register_codec('themes', lambda data: from_dict(data, ''), to_dict)
        self._theme_fallback_factory = fallback_factory

    def configure_styles(
        self: AssetManagerProtocol,
        apply_dict: Callable[[dict[str, Any]], None],
        reset_fn: Callable[[str | None], None] | None = None,
    ) -> None:
        self._style_applier = apply_dict
        self._style_resetter = reset_fn

    def configure_menus(
        self: AssetManagerProtocol,
        parse_fn: Callable[[Any], list[dict[str, Any]]],
        to_dict_fn: Callable[[list[dict[str, Any]]], dict[str, Any]] | None = None,
    ) -> None:
        self.io.register_codec('menus', parse_fn, to_dict_fn)

    # ------------------------------------------------------------------ #
    #  Menubars & Menus
    # ------------------------------------------------------------------ #

    def load_menubar_from_file(
        self: AssetManagerProtocol,
        path_or_name: str | Path,
        menubar: Any,
    ) -> list[str]:
        from ..menu_parser import MenuParser

        data, _ = self.io.load_dict(path_or_name, kind='menus')
        loaded: list[str] = []
        for name, value in data.items():
            if not isinstance(value, dict):
                continue
            try:
                entries = MenuParser.parse_items_dict(value)
                menubar.add_menu(name, entries)
                loaded.append(name)
            except (ValueError, FileNotFoundError):
                continue
        return loaded

    def load_menubar_from_dir(
        self: AssetManagerProtocol,
        path: str | Path,
        menubar: Any,
    ) -> list[str]:
        folder = Path(path)
        if not folder.is_dir():
            return []
        exts = self.resolver.EXTS_BY_KIND['menus']
        names: list[str] = []
        for p in sorted(folder.iterdir()):
            if not (p.is_file() and p.suffix.lower() in exts):
                continue
            try:
                menubar.add_menu(p.stem, p)
                names.append(p.stem)
            except (ValueError, FileNotFoundError):
                continue
        return names

    def load_menu(
        self: AssetManagerProtocol,
        path_or_name: str | Path,
        force: bool = False,
    ) -> list[dict[str, Any]]:
        return self.load_data('menus', path_or_name, scope=CacheScope.SHARED, force=force)

    def save_menu(
        self: AssetManagerProtocol,
        name: str,
        entries: list[dict[str, Any]],
        path: str | Path | None = None,
        fmt: str = 'menu',
    ) -> Path:
        target: str | Path = Path(path) if path is not None else name
        saved_path = self.save_data(entries, target, kind='menus', fmt=fmt)
        self.cache.put(
            AssetEntry(
                kind='menus',
                origin=AssetOrigin.FILE,
                value=entries,
                aliases=tuple(dict.fromkeys((name, saved_path.stem, str(saved_path)))),
                source_path=saved_path,
            ),
            scope=CacheScope.SHARED,
            allow_ambiguous=True,
        )
        return saved_path

    def list_menus(self: AssetManagerProtocol) -> list[str]:
        return self.list_assets('menus')

    def invalidate_menu(self: AssetManagerProtocol, name: str | None = None) -> None:
        self._evict_kind('menus', name)
    # ------------------------------------------------------------------ #
    #  Themes
    # ------------------------------------------------------------------ #

    @property
    def theme(self) -> Any:
        return self._active_theme

    @theme.setter
    def theme(self, value: Any) -> None:
        self._active_theme = value

    def load_theme(self: AssetManagerProtocol, name: str, force: bool = False) -> Any:
        if not force:
            cached = self.cache.get('themes', name)
            if cached is not None:
                return cached.value
        try:
            return self.load_data('themes', name, scope=CacheScope.SHARED, force=force)
        except FileNotFoundError:
            if self._theme_fallback_factory is None:
                raise
            theme = self._theme_fallback_factory(name)
            self.cache.put(
                AssetEntry(
                    kind='themes',
                    origin=AssetOrigin.PROCEDURAL,
                    value=theme,
                    aliases=(name,),
                ),
                scope=CacheScope.SHARED,
                allow_ambiguous=True,
            )
            return theme

    def save_theme(
        self: AssetManagerProtocol,
        name: str,
        theme: Any,
        path: str | Path | None = None,
        fmt: str = 'json',
    ) -> Path:
        if hasattr(theme, 'name'):
            theme.name = name
        target: str | Path = Path(path) if path is not None else name
        saved_path = self.save_data(theme, target, kind='themes', fmt=fmt)
        self.cache.put(
            AssetEntry(
                kind='themes',
                origin=AssetOrigin.FILE,
                value=theme,
                aliases=tuple(dict.fromkeys((name, saved_path.stem, str(saved_path)))),
                source_path=saved_path,
            ),
            scope=CacheScope.SHARED,
            allow_ambiguous=True,
        )
        return saved_path

    def list_themes(self: AssetManagerProtocol) -> list[str]:
        return self.list_assets('themes')

    def invalidate_theme(self: AssetManagerProtocol, name: str | None = None) -> None:
        self._evict_kind('themes', name)

    # ------------------------------------------------------------------ #
    #  Styles (Loading)
    # ------------------------------------------------------------------ #

    def load_styles_from_file(self: AssetManagerProtocol, path_or_name: str | Path) -> list[str]:
        data, path = self.io.load_dict(path_or_name, kind='styles')
        if self._style_applier is not None:
            self._style_applier(data)
        self._cache_style_rules(data, source_path=path)
        return list(data.keys())

    def load_styles_from_dir(
        self: AssetManagerProtocol,
        path: str | Path | None = None,
    ) -> dict[str, dict[str, Any]]:
        dirs = [Path(path)] if path is not None else self.get_paths('styles')
        exts = self.resolver.EXTS_BY_KIND['styles']
        loaded: dict[str, dict[str, Any]] = {}

        for folder in dirs:
            if not folder.is_dir():
                continue
            for file_path in sorted(folder.iterdir()):
                if file_path.is_file() and file_path.suffix.lower() in exts:
                    try:
                        data, _ = self.io.load_dict(file_path)
                        if self._style_applier is not None:
                            self._style_applier(data)
                        self._cache_style_rules(data, source_path=file_path)
                        loaded.update(data)
                    except Exception:
                        continue
        return loaded

    # ------------------------------------------------------------------ #
    #  Styles (Saving & Eviction)
    # ------------------------------------------------------------------ #

    def save_style(
        self: AssetManagerProtocol,
        name: str,
        rules: dict[str, Any],
        path: str | Path | None = None,
        fmt: str = 'style',
    ) -> Path:
        target: str | Path = Path(path) if path is not None else name
        saved_path = self.io.save_dict({name: rules}, target, kind='styles', fmt=fmt)
        if self._style_applier is not None:
            self._style_applier({name: rules})
        self._cache_style_rules({name: rules}, source_path=saved_path)
        return saved_path

    def save_styles(
        self: AssetManagerProtocol,
        data: dict[str, dict[str, Any]],
        path: str | Path,
    ) -> Path:
        saved_path = self.io.save_dict(data, Path(path))
        if self._style_applier is not None:
            self._style_applier(data)
        self._cache_style_rules(data, source_path=saved_path)
        return saved_path

    def _cache_style_rules(
        self: AssetManagerProtocol,
        data: dict[str, Any],
        source_path: Path | None = None,
    ) -> None:
        for style_name, rules in data.items():
            if isinstance(rules, dict):
                self.cache.put(
                    AssetEntry(
                        kind='styles',
                        origin=AssetOrigin.FILE,
                        value=dict(rules),
                        aliases=(str(style_name),),
                        source_path=source_path,
                    ),
                    scope=CacheScope.SHARED,
                    allow_ambiguous=True,
                )

    def list_styles(self: AssetManagerProtocol) -> list[str]:
        return self.list_assets('styles')

    def invalidate_style(self: AssetManagerProtocol, name: str | None = None) -> None:
        self._evict_kind('styles', name)
        if self._style_resetter is not None:
            self._style_resetter(name)

    # ------------------------------------------------------------------ #
    #  Fonts
    # ------------------------------------------------------------------ #

    def load_font(
        self: AssetManagerProtocol,
        font_name: str,
        path_or_name: str | Path | None = None,
        *,
        bold: str | Path | None = None,
        italic: str | Path | None = None,
        bold_italic: str | Path | None = None,
        scope: CacheScope = CacheScope.SHARED,
        force: bool = False,
    ) -> Path:
        if not force:
            cached = self.cache.get('fonts', font_name)
            if cached is not None:
                return cached.value

        target = path_or_name if path_or_name is not None else font_name
        path = target if isinstance(target, Path) else self.resolve_path('fonts', target)

        bold_p = (bold if isinstance(bold, Path) else self.resolve_path('fonts', bold)) if bold else None
        italic_p = (italic if isinstance(italic, Path) else self.resolve_path('fonts', italic)) if italic else None
        bi_p = (
            (bold_italic if isinstance(bold_italic, Path) else self.resolve_path('fonts', bold_italic))
            if bold_italic
            else None
        )

        if getattr(self.io, 'fonts', None) is not None:
            self.io.fonts.register(
                font_name,
                path,
                bold=bold_p,
                italic=italic_p,
                bold_italic=bi_p,
            )

        self.cache.put(
            AssetEntry(
                kind='fonts',
                origin=AssetOrigin.FILE,
                value=path,
                aliases=(font_name,),
                source_path=path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return path
