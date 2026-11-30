from __future__ import annotations

from typing import Dict, Type

from .codegen_base import CodegenBase

_CODEGEN_REGISTRY: Dict[str, Type[CodegenBase]] = {}


def register_codegen(lang: str, cls: Type[CodegenBase]) -> None:
    """Register a CodeGen class for `lang` (e.g. 'py', 'kt', 'cpp')."""
    _CODEGEN_REGISTRY[lang] = cls


def get_codegen(lang: str) -> Type[CodegenBase]:
    """Return registered CodeGen class for `lang`, or raise ValueError."""
    if lang not in _CODEGEN_REGISTRY:
        supported = ", ".join(sorted(_CODEGEN_REGISTRY.keys())) or "<none>"
        raise ValueError(
            f"No codegen registered for language: {lang!r}. Supported: {supported}"
        )
    return _CODEGEN_REGISTRY[lang]


def list_codegens() -> list:
    """Return the list of registered codegen languages."""
    return sorted(_CODEGEN_REGISTRY.keys())