"""
Style — registry of named style rules.
"""
from __future__ import annotations

from typing import Any
from asset_kit.screen_metrics import is_unit_tuple, resolve_metric
from .defaults.styles import BUILTIN_STYLES
from .theme import Theme


class Style:
    """Registry of style rules. Rules are theme-agnostic; theme passed to resolve()."""

    _styles: dict[str, dict[str, Any]] = {
        k: dict(v) for k, v in BUILTIN_STYLES.items()
    }

    @classmethod
    def resolve(cls, name: str, theme: Theme | None = None) -> dict[str, Any]:
        theme = theme or Theme.shared
        if not cls.has(name) and '.' not in name:
            return {}
        merged = cls._resolve_dotted(name, visited=set())
        if not merged:
            return {}
        return cls._resolve_rules(merged, theme)

    @classmethod
    def resolve_rules(cls, rules: dict[str, Any], theme: Theme | None = None) -> dict[str, Any]:
        theme = theme or Theme.shared
        return cls._resolve_rules(dict(rules), theme)

    # ------------------------------------------------------------------ #
    #  extends / dotted-name resolution
    # ------------------------------------------------------------------ #

    @classmethod
    def _resolve_dotted(cls, name: str, visited: set[str]) -> dict[str, Any]:
        if '.' in name:
            root, _, _tail = name.partition('.')
            base = (
                cls._resolve_dotted(root, visited)
                if cls.has(root)
                else {}
            )
            if cls.has(name):
                child = cls._resolve_extends(name, visited)
                base.update(child)
            return base

        return cls._resolve_extends(name, visited)

    @classmethod
    def _resolve_extends(cls, name: str, visited: set[str]) -> dict[str, Any]:
        if name not in cls._styles:
            raise ValueError(
                f"Style {name!r} extends unknown parent: not registered"
            )
        if name in visited:
            raise ValueError(
                f"Circular extends detected at {name!r}; "
                f"chain: {' -> '.join(sorted(visited))} -> {name}"
            )
        visited = visited | {name}

        raw = dict(cls._styles[name])
        parent = raw.pop('extends', None)
        if parent is None:
            return raw

        if not isinstance(parent, str) or not parent:
            raise ValueError(
                f"Style {name!r}: 'extends' must be a non-empty string, "
                f"got {parent!r}"
            )

        base = cls._resolve_extends(parent, visited)
        base.update(raw)
        return base

    # ------------------------------------------------------------------ #
    #  CRUD & Registry Management
    # ------------------------------------------------------------------ #

    @classmethod
    def get(cls, name: str) -> dict[str, Any]:
        return cls._styles.get(name, {})

    @classmethod
    def register(cls, name: str, rules: dict[str, Any]) -> None:
        cls._styles[name] = dict(rules)

    @classmethod
    def update(cls, name: str, rules: dict[str, Any]) -> None:
        cls._styles.setdefault(name, {}).update(rules)

    @classmethod
    def has(cls, name: str) -> bool:
        return name in cls._styles

    @classmethod
    def list_styles(cls) -> list[str]:
        return sorted(cls._styles.keys())

    @classmethod
    def load_from_dict(cls, data: dict[str, dict[str, Any]]) -> None:
        for name, rules in data.items():
            if not isinstance(rules, dict):
                raise ValueError(
                    f"Style {name!r} must be a dict of rules, "
                    f"got {type(rules).__name__}"
                )
            cls.register(name, rules)

    @classmethod
    def reset(cls, name: str | None = None) -> None:
        """Reset one style or all styles back to BUILTIN_STYLES defaults."""
        if name is None:
            cls._styles = {k: dict(v) for k, v in BUILTIN_STYLES.items()}
        elif name in BUILTIN_STYLES:
            cls._styles[name] = dict(BUILTIN_STYLES[name])
        else:
            cls._styles.pop(name, None)

    # ------------------------------------------------------------------ #
    #  Token & Image Resolution
    # ------------------------------------------------------------------ #

    @classmethod
    def _resolve_value(
        cls,
        value: Any,
        palette: dict,
        spacing: dict,
        background_images: dict,
        typography: dict,
        icons: dict,
    ) -> Any:
        # 1. Размерный кортеж от TextDicLoader: (10, 'dp'), (16, 'sp'), (50, '%')
        if is_unit_tuple(value):
            return resolve_metric(value)

        # 2. Строки: пути картинок, токены темы или строковые метрики ('12dp')
        if isinstance(value, str):
            if value.startswith('background_images.'):
                resolved = cls._resolve_image(value, background_images)
                return resolved if resolved is not None else value
            if value in palette:
                return palette[value]
            if value in spacing:
                return spacing[value]
            if value in typography:
                return typography[value]
            if value in icons:
                return icons[value]
            return resolve_metric(value)

        # 3. Контейнеры значений (например, padding: [(10, 'dp'), 'md'])
        if isinstance(value, list):
            return [
                cls._resolve_value(v, palette, spacing, background_images, typography, icons)
                for v in value
            ]
        if isinstance(value, tuple):
            return tuple(
                cls._resolve_value(v, palette, spacing, background_images, typography, icons)
                for v in value
            )

        return value

    @staticmethod
    def _resolve_image(path: str, background_images: dict) -> str | None:
        if not background_images:
            return None
        parts = path.split('.')
        if not parts or parts != 'background_images':
            return None

        node: Any = background_images
        for part in parts[1:]:
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return None

        return node if isinstance(node, str) else None

    @classmethod
    def _resolve_rules(cls, rules: dict[str, Any], theme: Theme | None) -> dict[str, Any]:
        if theme is None:
            return dict(rules)

        palette = theme.palette
        spacing = theme.spacing
        typography = theme.typography
        icon_sizes = theme.icon_sizes
        background_images = theme.background_images

        return {
            key: cls._resolve_value(
                value, palette, spacing, background_images, typography, icon_sizes
            )
            for key, value in rules.items()
        }
