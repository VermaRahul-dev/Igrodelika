from __future__ import annotations

import importlib
import pkgutil
from typing import Callable

from .base import EditorBuildResult, EditorContext, PropertyEditorFactory


class PropertyEditorRegistry:
    """Registry mapping property kind names ('bool', 'range', 'color', ...) to factories."""

    _factories: dict[str, PropertyEditorFactory] = {}
    _discovered: bool = False

    @classmethod
    def register(cls, *kinds: str) -> Callable[[PropertyEditorFactory], PropertyEditorFactory]:
        """Decorator to register an editor factory for one or more property kinds."""
        def _decorator(fn: PropertyEditorFactory) -> PropertyEditorFactory:
            for k in kinds:
                cls._factories[k.lower().strip()] = fn
            return fn
        return _decorator

    @classmethod
    def get(cls, kind: str) -> PropertyEditorFactory:
        cls._ensure_discovered()
        normalized = kind.lower().strip()
        if normalized in cls._factories:
            return cls._factories[normalized]
        if 'text' in cls._factories:
            return cls._factories['text']
        raise KeyError(f"No property editor registered for kind='{kind}'")

    @classmethod
    def available_kinds(cls) -> list[str]:
        cls._ensure_discovered()
        return sorted(cls._factories.keys())

    @classmethod
    def _ensure_discovered(cls) -> None:
        if cls._discovered:
            return
        cls._discovered = True
        package_path = __path__
        for _, module_name, _ in pkgutil.iter_modules(package_path):
            if module_name != 'base':
                importlib.import_module(f"{__name__}.{module_name}")


register_editor = PropertyEditorRegistry.register

__all__ = [
    'EditorBuildResult',
    'EditorContext',
    'PropertyEditorFactory',
    'PropertyEditorRegistry',
    'register_editor',
]
