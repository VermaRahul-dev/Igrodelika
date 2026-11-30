from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .asset_cache import AssetCache, CacheScope
from .io.asset_io import AssetIO


@dataclass
class BundleContext:
    """Shared state during the loading of a single bundle manifest."""
    io: AssetIO
    cache: AssetCache
    default_name: str
    scope: CacheScope = CacheScope.LOCAL
    force: bool = False
    tex_names: list[str] = field(default_factory=list)
    sliced_tex_names: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


class BundleSectionHandler(Protocol):
    """Protocol for manifest section handlers."""
    priority: int

    def can_handle(self, section_key: str) -> bool: ...
    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> None: ...
