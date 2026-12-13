from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..asset_cache import CacheScope
from ..io.asset_io import AssetIO
from graphic_kit.textures.texture import Texture


@dataclass
class BundleParseState:
    """Mutable accumulator populated by section handlers during a single manifest parse."""
    tex_names: list[str] = field(default_factory=list)
    sliced_tex_names: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BundleContext:
    """Immutable run configuration paired with a mutable parse state accumulator."""
    io: AssetIO
    default_name: str
    scope: CacheScope = CacheScope.LOCAL
    force: bool = False
    resolve_texture: Callable[[str], Texture | None] = lambda _name: None
    state: BundleParseState = field(default_factory=BundleParseState)

    @property
    def tex_names(self) -> list[str]:
        return self.state.tex_names

    @property
    def sliced_tex_names(self) -> list[str]:
        return self.state.sliced_tex_names

    @property
    def extra(self) -> dict[str, Any]:
        return self.state.extra


class BundleSectionHandler(Protocol):
    """Protocol for stateless manifest section parsers."""
    priority: int
    kind: str

    def can_handle(self, section_key: str) -> bool: ...
    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]: ...
