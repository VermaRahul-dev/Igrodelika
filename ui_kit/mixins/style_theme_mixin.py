from __future__ import annotations

from typing import Any
from kivy.core.window import Window
from kivy.properties import ObjectProperty, StringProperty
from kivy.animation import Animation
from ..assets import Style, Theme,  WidgetTracker
from asset_kit.manager.asset_manager import AssetManager
from asset_kit.screen_metrics import resolve_metric_deep

_MISSING = object()

_ALL_COLOR_PROPS = frozenset({
    'color', 'background_color', 'border_color', 'tint',
    'pressed_color', 'hover_color', 'focused_color',
    'selected_color', 'activated_color', 'disabled_bg_color',
    'content_pressed_color', 'content_hover_color',
    'content_focused_color', 'content_selected_color',
    'content_activated_color', 'content_disabled_color',
    'pressed_border_color', 'hover_border_color',
    'focused_border_color', 'selected_border_color',
    'activated_border_color', 'disabled_border_color',
})


def _normalize_value(value):
    return list(value) if isinstance(value, tuple) else value


def _values_equal(a, b) -> bool:
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return list(a) == list(b)
    return a == b


class StyleThemeMixin:
    """Theme inheritance, Style resolution, color token resolution, and user override tracking."""

    theme = ObjectProperty(None, allownone=True)
    style = StringProperty('')

    _style_theme = None
    _style_baseline: dict[str, Any] = {}
    _user_overrides: set[str] = set()
    _internal_color_update = False
    _theme_dirty: bool = False
    _pending_theme = None

    def __init__(self, **kwargs):
        self._user_overrides = set()
        resolved_kwargs = {k: resolve_metric_deep(v) for k, v in kwargs.items()}
        super().__init__(**resolved_kwargs)
        WidgetTracker.register(self)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in _ALL_COLOR_PROPS:
            is_internal = getattr(self, '_internal_color_update', False)

            if isinstance(value, str):
                theme = getattr(self, '_style_theme', None) or self._get_active_theme()
                if theme is not None and hasattr(theme, 'resolve_color'):
                    try:
                        resolved = theme.resolve_color(value)
                        tokens = self.__dict__.setdefault('_color_tokens', {})
                        if value in theme.palette:
                            tokens[name] = value
                        else:
                            tokens.pop(name, None)

                        if not is_internal and hasattr(self, '_user_overrides'):
                            self._user_overrides.add(name)

                        super().__setattr__(name, resolved)
                        return
                    except ValueError:
                        pass

            if not is_internal:
                tokens = self.__dict__.get('_color_tokens')
                if tokens is not None:
                    tokens.pop(name, None)
                if hasattr(self, '_user_overrides'):
                    self._user_overrides.add(name)

        super().__setattr__(name, value)

    # ------------------------------------------------------------------ #
    #  Theme & Style Application
    # ------------------------------------------------------------------ #

    def _is_offscreen(self) -> bool:
        return self.get_root_window() is None or getattr(self, 'opacity', 1.0) <= 0

    def _flush_dirty_state(self) -> None:
        if self._is_offscreen():
            return
        if getattr(self, '_theme_dirty', False):
            self._theme_dirty = False
            target = self._pending_theme or self._get_active_theme()
            self._pending_theme = None
            if target is not None and target is not self._style_theme:
                self.apply_style(target, force=True)
            elif self._style_theme is not None:
                self.apply_style(self._style_theme, force=True)
        if getattr(self, '_tr_dirty', False) and hasattr(self, '_update_translation'):
            self._update_translation(force=True)

    def on_opacity(self, instance, value):
        if value > 0:
            self._flush_dirty_state()
        elif getattr(self, 'hover', False):
            self.hover = False

    def on_style(self, instance, value):
        if self._style_theme is not None:
            self.apply_style(self._style_theme, force=True)

    def on_theme(self, instance, value):
        if value is None:
            self._theme_is_explicit = False
            self.apply_style(Theme.shared, force=True)
            return
        theme_obj = self._resolve_theme(value) if isinstance(value, str) else value
        self._theme_is_explicit = True
        self.apply_style(theme_obj, force=True)

    def _resolve_theme(self, name: str) -> Theme:
        AssetManager.default().load_theme(name)
        
    def _apply_default_theme_if_orphan(self):
        if self._style_theme is None and self.parent is None:
            self.apply_style()

    def _get_active_theme(self) -> Theme | None:
        return self._style_theme or AssetManager.default().theme or Theme.shared
    
    def _init_style(self, theme, explicit: dict):
        self._user_overrides = set(explicit.keys())
        target_theme = theme if theme is not None else self._get_active_theme()
        self.apply_style(target_theme, force=True)


    def apply_style(self, theme=None, force: bool = False):
        if theme is None:
            theme = self._get_active_theme()
        elif isinstance(theme, str):
            theme = self._resolve_theme(theme)

        self._theme_dirty = False
        self._pending_theme = None

        props = Style.resolve(self.style, theme)
        self._style_theme = theme
        self._apply_props(props, force=force)

        if hasattr(self, '_sync_border_padding'):
            self._sync_border_padding()
        if hasattr(self, '_apply_content_color'):
            self._apply_content_color()
        if hasattr(self, '_redraw'):
            self._redraw()

        return theme

    def refresh(self, theme=None, force: bool = False):
        target = theme or self._style_theme
        if not force and self._is_offscreen():
            self._theme_dirty = True
            self._pending_theme = target
            return target
        return self.apply_style(target, force=force)

    def _apply_props(self, props: dict[str, Any], force: bool = False) -> None:
        self._internal_color_update = True
        try:
            def _set_prop(prop_name: str, prop_value: Any) -> None:
                if force:
                    Animation.cancel_all(self, prop_name)
                setattr(self, prop_name, prop_value)

            # 1. Применяем свойства из стиля (пропуская ручные переопределения)
            if not self._style_baseline:
                for name, value in props.items():
                    if name in self._user_overrides:
                        continue
                    _set_prop(name, value)
                self._style_baseline = {k: _normalize_value(v) for k, v in props.items()}
            else:
                new_baseline = {k: _normalize_value(v) for k, v in props.items()}
                for name, value in props.items():
                    if name in self._user_overrides:
                        continue
                    current = getattr(self, name, None)
                    old = self._style_baseline.get(name, _MISSING)
                    if force or old is _MISSING or _values_equal(current, old):
                        _set_prop(name, value)
                self._style_baseline = new_baseline

            # 2. Пересчитываем кастомные строковые токены палитры под новую тему
            tokens = self.__dict__.get('_color_tokens')
            if tokens and self._style_theme is not None and hasattr(self._style_theme, 'resolve_color'):
                for prop_name, token in list(tokens.items()):
                    if token in self._style_theme.palette:
                        _set_prop(prop_name, self._style_theme.resolve_color(token))

            color_val = getattr(self, 'color', None)
            if color_val is not None:
                self._base_content_color = list(color_val)
        finally:
            self._internal_color_update = False

    # ------------------------------------------------------------------ #
    #  User Override API & Palette Helpers
    # ------------------------------------------------------------------ #

    def set_override(self, name: str, value) -> None:
        self._user_overrides.add(name)
        setattr(self, name, resolve_metric_deep(value))

    def clear_override(self, name: str) -> None:
        self._user_overrides.discard(name)
        tokens = self.__dict__.get('_color_tokens')
        if tokens is not None:
            tokens.pop(name, None)
        if name in self._style_baseline:
            setattr(self, name, self._style_baseline[name])

    def clear_overrides(self) -> None:
        self._user_overrides.clear()
        tokens = self.__dict__.get('_color_tokens')
        if tokens is not None:
            tokens.clear()

    def refresh_overrides(self) -> None:
        self.apply_style(self._style_theme, force=True)

    def on_parent(self, instance, parent):
        self._disabled_cache = None
        if parent is None:
            return

        if not getattr(self, '_theme_is_explicit', False):
            inherited = False
            node = parent
            while node is not None:
                if node is Window:
                    break
                parent_theme = getattr(node, '_style_theme', None)
                if parent_theme is not None:
                    if parent_theme is not self._style_theme:
                        self.apply_style(parent_theme, force=True)
                    inherited = True
                    break
                node = getattr(node, 'parent', None)

            if not inherited and self._style_theme is None:
                self.apply_style()

        self._flush_dirty_state()

        if self.get_root_window() is not None:
            for child in self.walk(restrict=True):
                if child is not self:
                    flush = getattr(child, '_flush_dirty_state', None)
                    if callable(flush):
                        flush()
        super_on_parent = getattr(super(), 'on_parent', None)
        if callable(super_on_parent):
            super_on_parent(instance, parent)

    def _palette(self) -> dict:
        return self._style_theme.palette if self._style_theme is not None else {}

    def _contrast(self) -> dict:
        return self._style_theme.contrast if self._style_theme is not None else {}

    def _layer_color(self):
        palette = self._palette() or {}
        bg = getattr(self, 'background_color', [0, 0, 0, 0])
        if bg[3] <= 0:
            return palette.get('on_surface', (0, 0, 0, 1))
        lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
        if lum < 0.5:
            return palette.get('on_primary', (1, 1, 1, 1))
        return palette.get('on_surface', (0, 0, 0, 1))