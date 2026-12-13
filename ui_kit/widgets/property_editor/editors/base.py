from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol
from kivy.uix.widget import Widget


@dataclass
class EditorContext:
    """Context passed to every property editor factory."""
    key: str
    kind: str
    value: Any
    theme: Any = None
    auto_translate: bool = True
    options: list[Any] = field(default_factory=list)
    min_val: float = 0.0
    max_val: float = 100.0
    step: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)
    on_change: Callable[[Any], None] = lambda _v: None
    get_current_value: Callable[[], Any] = lambda: None


EditorBuildResult = tuple[Widget, Callable[[Any], None]]


class PropertyEditorFactory(Protocol):
    def __call__(self, ctx: EditorContext) -> EditorBuildResult: ...
