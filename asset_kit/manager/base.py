from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ..asset_cache import AssetCache, CacheScope
from ..asset_entry import AssetEntry, AssetOrigin
from ..bundles.loader import BundleLoader
from ..io.asset_io import AssetIO
from graphic_kit.textures.texture_backend import TextureBackend
from sound_kit.sound_backend import SoundBackend
from font_kit.font_backend import FontBackend
from font_kit.glyph_backend import GlyphBackend

from ..localization import LocalizationStore
from ..path_resolver import AssetPathResolver
from ..screen_metrics import ScreenMetrics
from ._protocol import ReloadHandler


class BaseAssetManager:
    """Core lifecycle, context qualifiers, resolver/l10n facades and hot-reload registry."""

    shared: Any = None
    _default_factory: Callable[[], Any] | None = None

    DEFAULT_ROOTS: tuple[str, ...] = AssetPathResolver.DEFAULT_ROOTS
    EXTS_BY_KIND: dict[str, tuple[str, ...]] = AssetPathResolver.EXTS_BY_KIND

    @classmethod
    def set_default_factory(cls, factory: Callable[[], Any]) -> None:
        """Register lazy bootstrap factory invoked by `AssetManager.default()`."""
        cls._default_factory = factory

    @classmethod
    def default(cls) -> Any:
        if cls.shared is not None:
            return cls.shared
        if cls._default_factory is not None:
            instance = cls._default_factory()
            if cls.shared is None:
                cls.shared = instance
            return instance
        return cls()

    def __init__(
        self,
        roots: Iterable[str | Path] | None = None,
        extra_paths: dict[str, Iterable[str | Path]] | None = None,
        *,
        resolver: AssetPathResolver | None = None,
        io: AssetIO | None = None,
        cache: AssetCache | None = None,
        metrics: ScreenMetrics | None = None,
        texture_backend: TextureBackend | None = None,
        sound_backend: SoundBackend | None = None,
        glyph_backend: GlyphBackend | None = None,
        font_backend: FontBackend | None = None,
        theme_paths: Iterable[str | Path] | None = None,
        style_paths: Iterable[str | Path] | None = None,
        menu_paths: Iterable[str | Path] | None = None,
        lang: str | None = None,
        fallback_lang: str | None = 'en',
        auto_detect_lang: bool = False,
        screen: str | None = None,
        density: str | None = None,
    ) -> None:
        self.metrics = metrics or ScreenMetrics.shared or ScreenMetrics()
        ScreenMetrics.shared = self.metrics

        self.metrics = metrics if metrics is not None else ScreenMetrics()
        ScreenMetrics.shared = self.metrics

        auto_screen, auto_density = self.metrics.detect_qualifiers()
        if screen is None:
            screen = auto_screen
        if density is None:
            density = auto_density

        self.resolver = resolver or AssetPathResolver(
            roots=roots,
            extra_paths=extra_paths,
            lang=lang,
            screen=screen,
            density=density,
        )
        AssetPathResolver.shared = self.resolver

        if theme_paths is not None:
            self.resolver.set_paths('themes', theme_paths)
        if style_paths is not None:
            self.resolver.set_paths('styles', style_paths)
        if menu_paths is not None:
            self.resolver.set_paths('menus', menu_paths)

        self.io = io or AssetIO(
            resolver=self.resolver,
            texture_backend=texture_backend,
            sound_backend=sound_backend,
            glyph_backend=glyph_backend,
            font_backend=font_backend,
        )
        if self.io.resolver is None:
            self.io.resolver = self.resolver

        self.cache = cache or AssetCache()
        self.bundles = BundleLoader(io=self.io)
        self._reload_handlers: dict[str, ReloadHandler] = {}

        self.l10n = LocalizationStore(
            resolver=self.resolver,
            lang=lang,
            fallback_lang=fallback_lang,
            auto_detect=auto_detect_lang,
        )
        LocalizationStore.shared = self.l10n
        self.l10n.load('ui_builtin')
        self.l10n.subscribe(self._on_context_changed)

        self._init_mixins()

        cls = type(self)
        if cls.shared is None:
            cls.shared = self

    def _init_mixins(self) -> None:
        """Cooperative initialization hook for mixins."""
        super_init = getattr(super(), '_init_mixins', None)
        if callable(super_init):
            super_init()

    def register_reload_handler(self, kinds: Iterable[str], handler: ReloadHandler) -> None:
        """Register a hot-reload callback for one or more asset kinds."""
        for kind in kinds:
            self._reload_handlers[kind] = handler

        # ------------------------------------------------------------------ #
    #  Runtime Context (Lang, Screen, Density, Metrics) & Hot Reload
    # ------------------------------------------------------------------ #

    @property
    def lang(self) -> str | None:
        return self.l10n.lang

    @lang.setter
    def lang(self, value: str | None) -> None:
        self.l10n.lang = value

    @property
    def fallback_lang(self) -> str | None:
        return self.l10n.fallback_lang

    @fallback_lang.setter
    def fallback_lang(self, value: str | None) -> None:
        self.l10n.fallback_lang = value

    @property
    def screen(self) -> str | None:
        return self.resolver.screen

    @screen.setter
    def screen(self, value: str | None) -> None:
        if self.resolver.screen != value:
            self.resolver.screen = value
            self._on_context_changed()

    @property
    def density(self) -> str | None:
        return self.resolver.density

    @density.setter
    def density(self, value: str | None) -> None:
        if self.resolver.density != value:
            self.resolver.density = value
            self._on_context_changed()

    def set_context(
        self,
        lang: str | None = None,
        screen: str | None = None,
        density: str | None = None,
    ) -> None:
        """Switch language, screen size, and/or density at runtime."""
        self.resolver.screen = screen
        self.resolver.density = density
        if self.l10n.lang != lang:
            self.l10n.lang = lang
        else:
            self._on_context_changed()

    def update_metrics(
        self,
        width: int | None = None,
        height: int | None = None,
        density: float | None = None,
    ) -> None:
        """Update ScreenMetrics and re-resolve screen/density asset qualifiers."""
        if width is not None:
            self.metrics.width = width
        if height is not None:
            self.metrics.height = height
        if density is not None:
            self.metrics.density = density

        new_screen, new_density = self.metrics.detect_qualifiers()
        self.set_context(lang=self.lang, screen=new_screen, density=new_density)

    def _on_context_changed(self, _lang: str | None = None) -> None:
        """Re-resolve cached file assets when lang/screen/density changes."""
        self.cache.clear_misses()

        for scope in (CacheScope.SHARED, CacheScope.LOCAL):
            for entry in list(self.cache.iter_entries(scope=scope)):
                if entry.origin != AssetOrigin.FILE or not entry.primary_name:
                    continue

                handler = self._reload_handlers.get(entry.kind)
                if handler is None:
                    continue

                new_path = self.resolver.find(entry.kind, entry.primary_name)
                if new_path is None or new_path == entry.source_path:
                    continue

                handler(entry, new_path, scope)

    # ------------------------------------------------------------------ #
    #  Path Resolver Facade
    # ------------------------------------------------------------------ #

    def prepend_paths(self, app_dir: str | Path, kinds: Iterable[str] | None = None) -> None:
        self.resolver.prepend_paths(app_dir, kinds=kinds)
        self.cache.clear_misses()

    def get_paths(self, kind: str) -> list[Path]:
        return self.resolver.get_paths(kind)

    def resolve_path(self, kind: str, path_or_name: str | Path) -> Path:
        return self.resolver.resolve(kind, path_or_name)

    def find_path(self, kind: str, path_or_name: str | Path) -> Path | None:
        return self.resolver.find(kind, path_or_name)

    def list_assets(self, kind: str) -> list[str]:
        return self.resolver.list_assets(kind)

    def resolve_icon(self, path_or_name: str | Path) -> Path:
        return self.resolve_path('icons', path_or_name)

    def find_icon(self, path_or_name: str | Path) -> Path | None:
        return self.find_path('icons', path_or_name)

    def resolve_image(self, path_or_name: str | Path) -> Path:
        return self.resolve_path('images', path_or_name)

    def find_image(self, path_or_name: str | Path) -> Path | None:
        return self.find_path('images', path_or_name)

    # ------------------------------------------------------------------ #
    #  Localization Facade
    # ------------------------------------------------------------------ #

    def load_lang(self, bundle_name: str | Path = 'strings') -> dict[str, str]:
        return self.l10n.load(bundle_name)

    def unload_lang(self, bundle_name: str | Path) -> None:
        self.l10n.unload(bundle_name)

    def load_lang_dir(self, dir_path: str | Path) -> dict[str, str]:
        return self.l10n.load_dir(dir_path)

    def tr(self, key: str, default: str | None = None, **kwargs: Any) -> str:
        return self.l10n.tr(key, default=default, **kwargs)

    def trn(self, key: str, count: int | float, default: str | None = None, **kwargs: Any) -> str:
        return self.l10n.trn(key, count=count, default=default, **kwargs)

    # ------------------------------------------------------------------ #
    #  Generic Structured Data
    # ------------------------------------------------------------------ #

    def load_data(
        self,
        kind: str,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        key = str(target).strip()
        if not force:
            cached = self.cache.get(kind, key)
            if cached is not None:
                return cached.value

        obj, resolved_path = self.io.load_object(target, kind=kind)
        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind=kind,
                origin=AssetOrigin.FILE,
                value=obj,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return obj

    def save_data(
        self,
        obj: Any,
        target: str | Path,
        kind: str,
        fmt: str = 'json',
    ) -> Path:
        return self.io.save_object(obj, target, kind=kind, fmt=fmt)

    # ------------------------------------------------------------------ #
    #  Lifecycle & Eviction
    # ------------------------------------------------------------------ #

    def _evict_kind(self, kind: str, name: str | None = None) -> None:
        if name is not None:
            self.cache.remove(kind, name)
            return
        for entry in list(self.cache.iter_entries()):
            if entry.kind == kind and entry.primary_name:
                self.cache.remove(kind, entry.primary_name)

    def unload_level(self) -> list[AssetEntry[Any]]:
        """Evict all `LOCAL` scene/level assets while keeping `SHARED` UI/system assets."""
        self.bundles.clear_manifest_history()
        return self.cache.clear_local()

    def invalidate_all(self) -> list[AssetEntry[Any]]:
        """Clear both `LOCAL` and `SHARED` caches completely."""
        self.bundles.clear_manifest_history()
        return self.cache.clear_all()
