from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
import re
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
from ..screen_metrics import ScreenMetrics
from ..path_resolver import AssetPathResolver
from graphic_kit.textures.texture import Texture
from sound_kit.sound_pool import SoundPool
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.shaders.shader import ShaderAsset

_MDI_BARE_NAME_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9-]*$')


class AssetManager:
    """Unified, platform-agnostic asset manager for game and UI resources."""

    shared: 'AssetManager | None' = None
    _default_factory: Callable[[], 'AssetManager'] | None = None

    @classmethod
    def set_default_factory(cls, factory: Callable[[], 'AssetManager']) -> None:
        """Register lazy bootstrap factory invoked by `AssetManager.default()`."""
        cls._default_factory = factory

    @classmethod
    def default(cls) -> 'AssetManager':
        """Return `AssetManager.shared`, lazily running the bootstrap factory if needed."""
        if cls.shared is not None:
            return cls.shared
        if cls._default_factory is not None:
            return cls._default_factory()
        return cls()

    DEFAULT_ROOTS: tuple[str, ...] = AssetPathResolver.DEFAULT_ROOTS
    EXTS_BY_KIND: dict[str, tuple[str, ...]] = AssetPathResolver.EXTS_BY_KIND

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

        self.l10n = LocalizationStore(
            resolver=self.resolver,
            lang=lang,
            fallback_lang=fallback_lang,
            auto_detect=auto_detect_lang,
        )
        LocalizationStore.shared = self.l10n
        self.l10n.load('ui_builtin')
        self.l10n.subscribe(self._on_context_changed)

        # Active theme state & optional domain hooks (injected at bootstrap)
        self._active_theme: Any = None
        self._theme_fallback_factory: Callable[[str], Any] | None = None
        self._style_applier: Callable[[dict[str, Any]], None] | None = None
        self._style_resetter: Callable[[str | None], None] | None = None

        if AssetManager.shared is None:
            AssetManager.shared = self

    # ------------------------------------------------------------------ #
    #  Domain Hooks Registration (Themes, Styles, Menus, Meshes)
    # ------------------------------------------------------------------ #

    def configure_themes(
        self,
        from_dict: Callable[[dict[str, Any], str], Any],
        to_dict: Callable[[Any], dict[str, Any]] | None = None,
        fallback_factory: Callable[[str], Any] | None = None,
    ) -> None:
        """Register Theme serializer/deserializer and fallback constructor."""
        self.io.register_codec('themes', lambda data: from_dict(data, ''), to_dict)
        self._theme_fallback_factory = fallback_factory

    def configure_styles(
        self,
        apply_dict: Callable[[dict[str, Any]], None],
        reset_fn: Callable[[str | None], None] | None = None,
    ) -> None:
        """Register Style registry hooks so `AssetManager` stays decoupled from UI widgets."""
        self._style_applier = apply_dict
        self._style_resetter = reset_fn

    def configure_menus(
        self,
        parse_fn: Callable[[Any], list[dict[str, Any]]],
        to_dict_fn: Callable[[list[dict[str, Any]]], dict[str, Any]] | None = None,
    ) -> None:
        """Register MenuParser codec under kind='menus'."""
        self.io.register_codec('menus', parse_fn, to_dict_fn)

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
        """Switch language, screen size, and/or density at runtime (great for live debug)."""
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
        """Re-resolve cached file assets when lang/screen/density changes and reload changed files."""
        self.cache.clear_misses()

        for scope in (CacheScope.SHARED, CacheScope.LOCAL):
            for entry in list(self.cache.iter_entries(scope=scope)):
                if entry.origin != AssetOrigin.FILE or not entry.primary_name:
                    continue

                new_path = self.resolver.find(entry.kind, entry.primary_name)
                if new_path is None or new_path == entry.source_path:
                    continue

                if entry.kind in ('textures', 'images', 'icons') and self.io.textures is not None:
                    tex, _ = self.io.load_texture(new_path)
                    tex = tex.clone(name=entry.primary_name)
                    self.cache.put(
                        AssetEntry(
                            kind=entry.kind,
                            origin=AssetOrigin.FILE,
                            value=tex,
                            aliases=entry.aliases,
                            source_path=new_path,
                        ),
                        scope=scope,
                        allow_ambiguous=True,
                    )
                elif entry.kind in ('sfx', 'music') and self.io.sounds is not None:
                    snd, _ = self.io.load_sound(new_path, streaming=(entry.kind == 'music'))
                    self.cache.put(
                        AssetEntry(
                            kind=entry.kind,
                            origin=AssetOrigin.FILE,
                            value=snd,
                            aliases=entry.aliases,
                            source_path=new_path,
                        ),
                        scope=scope,
                        allow_ambiguous=True,
                    )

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
    #  Generic Structured Data & Domain Objects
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
    #  Themes, Styles, Menus & Fonts (SHARED UI Scope)
    # ------------------------------------------------------------------ #

    def load_menubar_from_file(self, path_or_name: str | Path, menubar: Any) -> list[str]:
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


    def load_menubar_from_dir(self, path: str | Path, menubar: Any) -> list[str]:
        """Load every menu file in `path` (sorted) into `menubar` using file stem as menu name."""
        folder = Path(path)
        if not folder.is_dir():
            return
        exts = self.EXTS_BY_KIND['menus']
        names: list[str] =[]
        for p in sorted(folder.iterdir()):
            if not (p.is_file() and p.suffix.lower() in exts):
                continue
            try:
                menubar.add_menu(p.stem, p)
                names.append(p.stem)
            except (ValueError, FileNotFoundError):
                continue
        return names

    @property
    def theme(self) -> Any:
        return self._active_theme

    @theme.setter
    def theme(self, value: Any) -> None:
        self._active_theme = value

    def load_theme(self, name: str, force: bool = False) -> Any:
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
        self,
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

    def list_themes(self) -> list[str]:
        return self.list_assets('themes')

    def invalidate_theme(self, name: str | None = None) -> None:
        self._evict_kind('themes', name)

    def load_styles_from_file(self, path_or_name: str | Path) -> list[str]:
        data, path = self.io.load_dict(path_or_name, kind='styles')
        if self._style_applier is not None:
            self._style_applier(data)
        self._cache_style_rules(data, source_path=path)
        return list(data.keys())

    def load_styles_from_dir(self, path: str | Path | None = None) -> dict[str, dict[str, Any]]:
        dirs = [Path(path)] if path is not None else self.get_paths('styles')
        exts = self.EXTS_BY_KIND['styles']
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

    def save_style(
        self,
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

    def save_styles(self, data: dict[str, dict[str, Any]], path: str | Path) -> Path:
        saved_path = self.io.save_dict(data, Path(path))
        if self._style_applier is not None:
            self._style_applier(data)
        self._cache_style_rules(data, source_path=saved_path)
        return saved_path

    def _cache_style_rules(self, data: dict[str, Any], source_path: Path | None = None) -> None:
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

    def list_styles(self) -> list[str]:
        return self.list_assets('styles')

    def invalidate_style(self, name: str | None = None) -> None:
        self._evict_kind('styles', name)
        if self._style_resetter is not None:
            self._style_resetter(name)

    def load_menu(self, path_or_name: str | Path, force: bool = False) -> list[dict[str, Any]]:
        return self.load_data('menus', path_or_name, scope=CacheScope.SHARED, force=force)

    def save_menu(
        self,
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

    def list_menus(self) -> list[str]:
        return self.list_assets('menus')

    def invalidate_menu(self, name: str | None = None) -> None:
        self._evict_kind('menus', name)

    def load_font(
        self,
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


    # ------------------------------------------------------------------ #
    #  Model
    # ------------------------------------------------------------------ #
    
    def load_model_bundle(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('models', key)
            if cached is not None:
                return cached.value
        parsed = self.load_bundle(target, scope=scope, force=force)
        models_bucket = parsed.get('models', {})
        if key in models_bucket:
            return models_bucket[key]
        stem = Path(key).stem
        if stem in models_bucket:
            return models_bucket[stem]
        if models_bucket:
            return next(iter(models_bucket.values()))
        raise FileNotFoundError(f'No model entries found in bundle {target!r}.')


    def load_model(
        self,
        target: str | Path,
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        load_lods: bool = True,
        lod_distances: tuple[float, ...] = (15.0, 35.0, 70.0),
        max_draw_distance: float | None = None,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Model:
        """Load and cache a 3D Model via `AssetIO`."""
        key = str(target).strip()
        if not force:
            cached = self.cache.get('models', key)
            if cached is not None:
                return cached.value

        model, resolved_path = self.io.load_model(
            target,
            flip_v=flip_v,
            auto_bounds=auto_bounds,
            load_lods=load_lods,
            lod_distances=lod_distances,
            max_draw_distance=max_draw_distance,
            texture_loader=lambda t: self.load_texture(t, scope=scope, force=force),
        )

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='models',
                origin=AssetOrigin.FILE,
                value=model,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return model


    def load_animation3d(
        self,
        target: str | Path,
        *,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        """Load and cache 3D skeletal animation clips from `animations3d/`."""
        key = str(target).strip()
        if not force:
            cached = self.cache.get('animations3d', key)
            if cached is not None:
                return cached.value

        clips, resolved_path = self.io.load_animation3d(target)

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='animations3d',
                origin=AssetOrigin.FILE,
                value=clips,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return clips


    # ------------------------------------------------------------------ #
    #  Audio (SFX & Music)
    # ------------------------------------------------------------------ #

    def load_sound(
        self,
        target: str | Path,
        kind: str = 'sfx',
        streaming: bool = False,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        if self.io.sounds is None:
            return None

        key = str(target).strip()
        if not force:
            cached = self.cache.get(kind, key)
            if cached is not None:
                return cached.value
            if self.cache.is_missed(kind, key):
                return None

        try:
            snd, resolved_path = self.io.load_sound(target, kind=kind, streaming=streaming)
        except Exception:
            self.cache.mark_missed(kind, key)
            return None

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind=kind,
                origin=AssetOrigin.FILE,
                value=snd,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return snd

    def load_music(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        return self.load_sound(target, kind='music', streaming=True, scope=scope, force=force)


    def load_sound_pool(
        self,
        target: str | Path,
        channels: int = 4,
        kind: str = 'sfx',
        volume: float = 1.0,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> SoundPool:
        """
        Загружает пул из N независимых экземпляров звука с кэшированием через AssetEntry.
        Если звук не найден или звуковой бэкенд недоступен, возвращает пустой SoundPool([]).
        """
        if self.io.sounds is None:
            return SoundPool([], volume=volume)

        count = max(1, int(channels))
        base_key = str(target).strip()
        pool_key = f'pool:{count}:{base_key}'

        if not force:
            cached = self.cache.get(kind, pool_key)
            if cached is not None:
                pool: SoundPool = cached.value
                pool.set_volume(volume)
                return pool
            if self.cache.is_missed(kind, base_key):
                return SoundPool([], volume=volume)

        instances: list[Any] = []
        resolved_path: Path | None = None

        try:
            for _ in range(count):
                snd, resolved_path = self.io.load_sound(target, kind=kind, streaming=False)
                if snd is not None:
                    instances.append(snd)
        except Exception:
            if not instances:
                self.cache.mark_missed(kind, base_key)
                return SoundPool([], volume=volume)

        if not instances or resolved_path is None:
            self.cache.mark_missed(kind, base_key)
            return SoundPool([], volume=volume)

        pool = SoundPool(instances, volume=volume)
        aliases = tuple(
            dict.fromkeys((
                pool_key,
                f'pool:{count}:{resolved_path.stem}',
                f'pool:{count}:{resolved_path}',
            ))
        )
        self.cache.put(
            AssetEntry(
                kind=kind,
                origin=AssetOrigin.FILE,
                value=pool,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return pool


    # ------------------------------------------------------------------ #
    #  Textures, Regions & MDI Icons
    # ------------------------------------------------------------------ #

    def _resolve_mdi_icon(
        self,
        key: str,
        scope: CacheScope = CacheScope.SHARED,
        force: bool = False,
    ) -> Texture | None:
        icon_spec = key[4:].strip() if key.startswith('mdi:') else key.strip()
        if not icon_spec:
            return None

        name, sep, size_str = icon_spec.partition('@')
        clean_name = name.strip()
        if not clean_name or '/' in clean_name or '\\' in clean_name or '.' in clean_name:
            return None

        px_size = int(size_str) if (sep and size_str.isdigit() and int(size_str) > 0) else 64
        canonical = f'mdi:{clean_name}@{px_size}'

        if not force:
            cached = self.cache.get('textures', canonical)
            if cached is not None:
                return cached.value
            if self.cache.is_missed('textures', canonical):
                return None

        tex = self.io.render_glyph(clean_name, px_size)
        if tex is None:
            self.cache.mark_missed('textures', canonical)
            return None

        aliases_list = [canonical, key]
        if not sep:
            aliases_list.append(f'mdi:{clean_name}')

        self.cache.put(
            AssetEntry(
                kind='textures',
                origin=AssetOrigin.GLYPH,
                value=tex,
                aliases=tuple(dict.fromkeys(aliases_list)),
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return tex

    def load_texture(
        self,
        target: str | Path,
        kinds: Iterable[str] = ('textures', 'images', 'icons'),
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Texture | None:
        key = str(target).strip()
        if not key:
            return None

        if not force:
            cached = self.cache.get('textures', key)
            if cached is not None:
                return cached.value
            if self.cache.is_missed('textures', key):
                return None

        if key.startswith('mdi:'):
            tex = self._resolve_mdi_icon(key, scope=CacheScope.SHARED, force=force)
            if tex is None:
                self.cache.mark_missed('textures', key)
            return tex

        if self.io.textures is not None:
            resolved: Path | None = None
            if isinstance(target, Path):
                resolved = target if target.is_file() else None
            else:
                for kind in kinds:
                    resolved = self.resolver.find(kind, key)
                    if resolved is not None:
                        break

            if resolved is not None:
                resolved_str = str(resolved)
                if not force:
                    existing = self.cache.get('textures', resolved_str)
                    if existing is not None:
                        return existing.value

                try:
                    tex, _ = self.io.load_texture(resolved)
                except Exception:
                    self.cache.mark_missed('textures', key)
                    return None

                aliases = tuple(dict.fromkeys((key, resolved.stem, resolved_str)))
                self.cache.put(
                    AssetEntry(
                        kind='textures',
                        origin=AssetOrigin.FILE,
                        value=tex,
                        aliases=aliases,
                        source_path=resolved,
                    ),
                    scope=scope,
                    allow_ambiguous=True,
                )
                return tex

        if _MDI_BARE_NAME_RE.fullmatch(key):
            tex = self._resolve_mdi_icon(key, scope=CacheScope.SHARED, force=force)
            if tex is not None:
                return tex

        self.cache.mark_missed('textures', key)
        return None

    def resolve_texture(
        self,
        src: str | Path,
        region: Iterable[int] | None = None,
        origin: str = 'top_left',
        scope: CacheScope = CacheScope.LOCAL,
    ) -> Texture | None:
        key = str(src).strip()
        if not key:
            return None

        if key.startswith('mdi:'):
            return self._resolve_mdi_icon(key, scope=CacheScope.SHARED)

        reg_list = list(region) if region else []
        if len(reg_list) == 4:
            rx, ry, rw, rh = (int(v) for v in reg_list)
            norm_origin = str(origin or 'top_left').strip().lower()
            rect_key = f'{key}#rect:{rx},{ry},{rw},{rh}:{norm_origin}'

            cached_rect = self.cache.get('textures', rect_key)
            if cached_rect is not None:
                return cached_rect.value

            base_tex = self.load_texture(src, scope=scope)
            if base_tex is None or self.io.textures is None:
                return None

            sub_tex = self.io.textures.get_sub_region(
                base_tex, rx, ry, rw, rh, origin=norm_origin, name=rect_key
            )
            if sub_tex is not None:
                self.cache.put(
                    AssetEntry(
                        kind='textures',
                        origin=AssetOrigin.REGION,
                        value=sub_tex,
                        aliases=(rect_key,),
                    ),
                    scope=scope,
                    allow_ambiguous=True,
                )
            return sub_tex

        return self.load_texture(src, scope=scope)

    def save_texture(
        self,
        texture: Texture,
        target: str | Path,
        kind: str = 'textures',
        fmt: str = 'png',
    ) -> Path:
        return self.io.save_texture(texture, target, kind=kind, fmt=fmt)

    def get_region(self, ref: str) -> Texture | None:
        cached = self.cache.get('textures', str(ref).strip())
        return cached.value if cached is not None else None

    def get_animation(self, name: str) -> dict[str, Any] | None:
        cached = self.cache.get('animations', str(name).strip())
        return cached.value if cached is not None else None

    # ------------------------------------------------------------------ #
    #  Bundles & Atlases (AssetManager is the single writer to cache)
    # ------------------------------------------------------------------ #

    def _commit_parsed_bundle(
        self,
        parsed: dict[str, dict[str, Any]],
        *,
        scope: CacheScope = CacheScope.LOCAL,
        source_path: Path | None = None,
    ) -> dict[str, Any]:
        """Group aliases by object identity and commit parsed bundle assets into cache."""
        origin_by_kind = {
            'textures': AssetOrigin.FILE,
            'animations': AssetOrigin.CLIP,
            'tilesets': AssetOrigin.FILE,
            'tilemaps': AssetOrigin.FILE,
            'models': AssetOrigin.FILE,
            'animations3d': AssetOrigin.CLIP,
            'object_types': AssetOrigin.FILE,
            'worlds': AssetOrigin.FILE,
            'shaders': AssetOrigin.FILE,
        }

        worlds_bucket = parsed.get('worlds')
        if isinstance(worlds_bucket, dict):
            for side_key, target_kind in (
                ('__tilesets__', 'tilesets'),
                ('__animations__', 'animations'),
                ('__models__', 'models'),
                ('__textures__', 'textures'),
                ('__animations3d__', 'animations3d'),
                ('__object_types__', 'object_types'),
            ):
                side_data = worlds_bucket.pop(side_key, None)
                if isinstance(side_data, dict):
                    parsed.setdefault(target_kind, {}).update(side_data)

        # Extract side-effect animations emitted inside tilesets
        tileset_bucket = parsed.get('tilesets')
        if isinstance(tileset_bucket, dict):
            for ts_val in tileset_bucket.values():
                if isinstance(ts_val, dict) and '__animations__' in ts_val:
                    side_anims = ts_val.pop('__animations__')
                    if isinstance(side_anims, dict):
                        parsed.setdefault('animations', {}).update(side_anims)

        models_bucket = parsed.get('models')
        if isinstance(models_bucket, dict):
            side_tex = models_bucket.pop('__textures__', None)
            if isinstance(side_tex, dict):
                parsed.setdefault('textures', {}).update(side_tex)
            side_sh = models_bucket.pop('__shaders__', None)
            if isinstance(side_sh, dict):
                parsed.setdefault('shaders', {}).update(side_sh)
            side_a3d = models_bucket.pop('__animations3d__', None)
            if isinstance(side_a3d, dict):
                parsed.setdefault('animations3d', {}).update(side_a3d)

        for kind, entries in parsed.items():
            if not isinstance(entries, dict):
                continue

            grouped: dict[int, tuple[Any, list[str]]] = {}
            for alias, val in entries.items():
                obj_id = id(val)
                if obj_id not in grouped:
                    grouped[obj_id] = (val, [])
                grouped[obj_id][1].append(str(alias))

            default_origin = origin_by_kind.get(kind, AssetOrigin.FILE)
            for val, aliases in grouped.values():
                origin = (
                    AssetOrigin.REGION
                    if (kind == 'textures' and any(':' in a for a in aliases))
                    else default_origin
                )
                self.cache.put(
                    AssetEntry(
                        kind=kind,
                        origin=origin,
                        value=val,
                        aliases=tuple(dict.fromkeys(aliases)),
                        source_path=source_path if origin == AssetOrigin.FILE else None,
                    ),
                    scope=scope,
                    allow_ambiguous=True,
                )

        return parsed


    def load_bundle(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        raw, resolved_path = self.bundles.load(target, force=force)
        parsed = self.bundles.parse(
            raw,
            default_name=resolved_path.stem,
            scope=scope,
            force=force,
            cache=self.cache,
        )
        return self._commit_parsed_bundle(parsed, scope=scope, source_path=resolved_path)

    def load_atlas(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        return self.load_bundle(target, scope=scope, force=force)

    def register_asset_bundle(
        self,
        raw: dict[str, Any],
        default_name: str = 'default',
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        parsed = self.bundles.parse(
            raw,
            default_name=default_name,
            scope=scope,
            force=force,
            cache=self.cache,
        )
        return self._commit_parsed_bundle(parsed, scope=scope)


    def load_world_bundle(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('worlds', key)
            if cached is not None:
                return cached.value
        parsed = self.load_bundle(target, scope=scope, force=force)
        worlds_bucket = parsed.get('worlds', {})
        if key in worlds_bucket:
            return worlds_bucket[key]
        stem = Path(key).stem
        if stem in worlds_bucket:
            return worlds_bucket[stem]
        if worlds_bucket:
            return next(iter(worlds_bucket.values()))
        raise FileNotFoundError(f'No world entries found in bundle {target!r}.')
    
    # ------------------------------------------------------------------ #
    #  Shaders
    # ------------------------------------------------------------------ #
    def load_shader(
        self,
        target: str | Path,
        *,
        scope: CacheScope = CacheScope.SHARED,
        force: bool = False,
    ) -> ShaderAsset:
        """Load and cache a ShaderAsset via `AssetIO`."""
        key = str(target).strip()
        if not force:
            cached = self.cache.get('shaders', key)
            if cached is not None:
                return cached.value

        shader, resolved_path = self.io.load_shader(target)
        aliases = tuple(dict.fromkeys((key, shader.name, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='shaders',
                origin=AssetOrigin.FILE,
                value=shader,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return shader

    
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


    #----------------------------------------------------------
    def has_animation(self, name: str) -> bool:
        """Check whether an animation clip is registered in cache."""
        key = str(name or '').strip()
        if not key:
            return False
        return self.cache.get('animations', key) is not None


    def resolve_visual(
        self,
        src: str | Path,
        *,
        region: Iterable[int] | None = None,
        origin: str = 'top_left',
        preferred_size: int | None = None,
        fallback: str | None = None,
        scope: CacheScope = CacheScope.LOCAL,
    ) -> Texture | None:
        """Unified texture/icon resolver (files, atlas regions, MDI glyphs, fallback)."""
        key = str(src or '').strip()
        if key:
            # Если передано короткое имя (напр. 'home') и указан preferred_size:
            # сначала проверяем файл на диске, если файла нет — рендерим MDI-глиф нужного размера
            if not key.startswith('mdi:') and preferred_size and _MDI_BARE_NAME_RE.fullmatch(key):
                has_file = any(
                    self.resolver.find(k, key) is not None
                    for k in ('icons', 'textures', 'images')
                )
                if not has_file:
                    tex = self._resolve_mdi_icon(f'mdi:{key}@{int(preferred_size)}', scope=CacheScope.SHARED)
                    if tex is not None:
                        return tex

            if key.startswith('mdi:') and '@' not in key and preferred_size:
                key = f'{key}@{int(preferred_size)}'

            tex = self.resolve_texture(key, region=region, origin=origin, scope=scope)
            if tex is not None:
                return tex

        if fallback:
            fb_key = str(fallback).strip()
            if fb_key and fb_key != key:
                return self.resolve_visual(
                    fb_key,
                    preferred_size=preferred_size,
                    fallback=None,
                    scope=CacheScope.SHARED,
                )
        return None


    def resolve_texture_async(
        self,
        src: str | Path,
        callback: Callable[[Texture | None], None],
        *,
        region: Iterable[int] | None = None,
        origin: str = 'top_left',
        preferred_size: int | None = None,
        fallback: str | None = None,
        scope: CacheScope = CacheScope.LOCAL,
    ) -> None:
        """Hook for future HTTP/async asset loading. Resolves immediately for local assets."""
        tex = self.resolve_visual(
            src,
            region=region,
            origin=origin,
            preferred_size=preferred_size,
            fallback=fallback,
            scope=scope,
        )
        callback(tex)


    # ------------------------------------------------------------------ #
    #  TileMaps & Tilesets (Direct IO -> Unwrap -> Single Cache Format)
    # ------------------------------------------------------------------ #

    def load_tileset(
        self,
        name: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(name).strip()
        if not force:
            cached = self.cache.get('tilesets', key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value.get('tileset', cached.value)

        raw, resolved_path = self.io.load_object(name, kind='tilesets')
        data = raw.get('tileset', raw) if isinstance(raw, dict) else {}

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='tilesets',
                origin=AssetOrigin.FILE,
                value=data,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return data

    def load_map_spec(
        self,
        name: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(name).strip()
        if not force:
            cached = self.cache.get('tilemaps', key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value.get('map', cached.value)

        raw, resolved_path = self.io.load_object(name, kind='tilemaps')
        data = raw.get('map', raw) if isinstance(raw, dict) else {}

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='tilemaps',
                origin=AssetOrigin.FILE,
                value=data,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return data

    # ------------------------------------------------------------------ #
    #  Object Types / Prefabs
    # ------------------------------------------------------------------ #

    def load_object_types(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, dict[str, Any]]:
        """Load a manifest containing `object_type` or `object_types` and cache them."""
        parsed = self.load_bundle(target, scope=scope, force=force)
        return dict(parsed.get('object_types', {}))

    def load_object_type(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        """Load and return a single object prefab dict by name or path."""
        key = str(target).strip()
        if not force:
            cached = self.cache.get('object_types', key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value

        loaded = self.load_object_types(target, scope=scope, force=force)
        if key in loaded:
            return loaded[key]
        stem = Path(key).stem
        if stem in loaded:
            return loaded[stem]
        if loaded:
            return next(iter(loaded.values()))
        raise FileNotFoundError(f'No object_type entries found in {target!r}.')

    def get_object_type(self, name: str) -> dict[str, Any] | None:
        """Retrieve a previously cached object prefab dict by name, or None."""
        key = str(name).strip()
        if not key:
            return None
        cached = self.cache.get('object_types', key)
        if cached is not None and isinstance(cached.value, dict):
            return cached.value
        return None



__all__ = [
    'AssetManager',
]
