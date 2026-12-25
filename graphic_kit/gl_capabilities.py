# graphic_kit/gl_capabilities.py
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class GLCapabilities:
    backend_name: str = "headless"
    version_str: str = "0.0"
    glsl_version_str: str = "0.0"
    renderer_str: str = "None"
    major: int = 0
    minor: int = 0
    is_es: bool = False
    supports_instancing: bool = False
