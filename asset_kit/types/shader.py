from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any


@dataclass(slots=True)
class ShaderAsset:
    """Platform-agnostic shader asset storing GLSL sources, default uniforms, and backend handle."""

    name: str
    vertex_source: str
    fragment_source: str
    uniforms: dict[str, Any] = field(default_factory=dict)
    native: Any = None

    def clone(self, **kwargs: Any) -> ShaderAsset:
        copied = replace(self, **kwargs)
        if 'uniforms' not in kwargs:
            copied.uniforms = dict(self.uniforms)
        return copied
