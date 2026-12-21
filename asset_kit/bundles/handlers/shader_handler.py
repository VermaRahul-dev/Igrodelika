from __future__ import annotations

from pathlib import Path
from typing import Any

from ..context import BundleContext
from graphic_kit.shaders.shader import ShaderAsset


class ShaderSectionHandler:
    priority: int = 15
    kind: str = 'shaders'

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('shader', 'shaders')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if section_key == 'shader':
            if isinstance(value, str):
                name = Path(value.strip()).stem or ctx.default_name
                items: dict[str, Any] = {name: value}
            elif isinstance(value, dict):
                name = str(value.get('id') or value.get('name') or ctx.default_name).strip()
                items = {name: value}
            else:
                return {}
        elif isinstance(value, dict):
            items = value
        else:
            return {}

        out: dict[str, Any] = {}
        for alias, entry in items.items():
            key = str(alias).strip()
            if not key:
                continue
            shader = self._load_entry(key, entry, ctx)
            if shader is not None:
                out[key] = shader
                if shader.name and shader.name != key:
                    out[shader.name] = shader

        return out

    @staticmethod
    def _load_entry(alias: str, entry: Any, ctx: BundleContext) -> ShaderAsset | None:
        if isinstance(entry, str):
            target = entry.strip()
            if not target:
                return None
            shader, _ = ctx.io.load_shader(target)
            return shader

        if isinstance(entry, dict):
            target = str(entry.get('source') or entry.get('file') or entry.get('shader') or alias).strip()
            shader, _ = ctx.io.load_shader(target)
            raw_uniforms = entry.get('uniforms')
            if isinstance(raw_uniforms, dict) and raw_uniforms:
                shader = shader.clone(uniforms={**shader.uniforms, **raw_uniforms})
            return shader

        return None
