from __future__ import annotations

from pathlib import Path
import sys

from asset_kit.manager.asset_manager import AssetManager
from asset_kit.path_resolver import AssetPathResolver


def _detect_app_dir() -> Path:
    if sys.argv and sys.argv[0]:
        try:
            p = Path(sys.argv[0]).resolve()
            if p.suffix == '.py' and p.is_file():
                return p.parent
        except OSError:
            pass
    return Path.cwd().resolve()


def bootstrap_assets(
    *,
    app_dir: str | Path | None = None,
    backend: str = 'kivy',
    lang: str | None = None,
    auto_detect_lang: bool = True,
    apply_ui_theme: bool = True,
) -> AssetManager:
    """Idempotent Composition Root for demos, tools, and games."""
    if AssetManager.shared is not None:
        return AssetManager.shared

    project_root = Path(__file__).resolve().parent
    ui_dir = project_root / 'ui'
    resolved_app_dir = Path(app_dir).resolve() if app_dir is not None else _detect_app_dir()

    # 1. Select backend drivers
    if backend == 'kivy':
        from backend.kivy.asset_backends import (
            KivyFontBackend,
            KivyGlyphBackend,
            KivySoundBackend,
            KivyTextureBackend,
        )
        from backend.kivy.metrics_adapter import sync_kivy_metrics

        metrics = sync_kivy_metrics()
        tex_b = KivyTextureBackend()
        snd_b = KivySoundBackend()
        glyph_b = KivyGlyphBackend()
        font_b = KivyFontBackend()
    else:
        # Headless / tests / custom engine
        from asset_kit.screen_metrics import ScreenMetrics

        metrics = ScreenMetrics()
        tex_b = snd_b = glyph_b = font_b = None

    # 2. Configure search paths: app-local -> project-wide -> ui-bundled
    resolver = AssetPathResolver(project_root=project_root, lang=lang)
    resolver.prepend_paths(project_root)
    if resolved_app_dir != project_root:
        resolver.prepend_paths(resolved_app_dir)

    # Add ui/ built-in themes/styles/menus/fonts as lowest-priority fallback
    for kind in ('themes', 'styles', 'menus', 'fonts', 'icons', 'images'):
        paths = resolver.get_paths(kind)
        ui_sub = ui_dir / kind
        if ui_sub not in paths:
            paths.append(ui_sub)
        resolver.set_paths(kind, paths)

    # 3. Create unified AssetManager
    assets = AssetManager(
        resolver=resolver,
        metrics=metrics,
        texture_backend=tex_b,
        sound_backend=snd_b,
        glyph_backend=glyph_b,
        font_backend=font_b,
        lang=lang,
        auto_detect_lang=auto_detect_lang,
    )

    # Keep ScreenMetrics and AssetPathResolver qualifiers synced on window creation/resize
    # if backend == 'kivy':
    #     from kivy.core.window import Window
    #     from kivy.metrics import Metrics

    #     def _on_window_metrics_changed(*_args) -> None:
    #         w, h = Window.size
    #         assets.update_metrics(
    #             width=int(w),
    #             height=int(h),
    #             density=float(Metrics.density),
    #             font_scale=float(Metrics.fontscale),
    #             dpi=float(Metrics.dpi),
    #         )

    #     Window.bind(size=_on_window_metrics_changed)

    # 4. Wire domain codecs & UI styles
    from asset_kit.menu_parser import MenuParser
    from ui.assets import DEFAULT_MODE, DEFAULT_SEED, Style, Theme

    assets.configure_themes(
        from_dict=Theme.from_dict,
        to_dict=lambda t: t.to_dict(),
        fallback_factory=lambda name: Theme(seed=name, name=name),
    )
    assets.configure_styles(
        apply_dict=Style.load_from_dict,
        reset_fn=getattr(Style, 'reset', None),
    )
    assets.configure_menus(
        parse_fn=MenuParser.parse_data,
        to_dict_fn=MenuParser.to_dict,
    )
    assets.load_styles_from_dir()

    # 5. Setup default Theme
    if Theme.shared is None:
        Theme.shared = Theme(seed=DEFAULT_SEED, mode=DEFAULT_MODE, name='default')
    assets.theme = Theme.shared

    if apply_ui_theme and backend == 'kivy':
        from ui.ui import UI
        UI.apply_theme(assets.theme)

    return assets


def get_assets() -> AssetManager:
    """Lazy accessor: returns existing AssetManager.shared or bootstraps Kivy defaults."""
    return AssetManager.shared or bootstrap_assets()


AssetManager.set_default_factory(bootstrap_assets)
