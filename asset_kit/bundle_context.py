from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .asset_cache import CacheScope
from .io.asset_io import AssetIO
from .types.texture import Texture


@dataclass
class BundleContext:
    """Read-only context and shared state during parsing of a single bundle manifest."""
    io: AssetIO
    default_name: str
    scope: CacheScope = CacheScope.LOCAL
    force: bool = False
    resolve_texture: Callable[[str], Texture | None] = lambda _name: None
    tex_names: list[str] = field(default_factory=list)
    sliced_tex_names: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


class BundleSectionHandler(Protocol):
    """Protocol for stateless manifest section parsers."""
    priority: int
    kind: str

    def can_handle(self, section_key: str) -> bool: ...
    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]: ...
