"""Bundle section handler for declarative entity prefab definitions (`object_type` / `object_types`)."""

from __future__ import annotations

from typing import Any

from ..context import BundleContext


def _resolve_asset_entry(value: Any, ctx: BundleContext) -> Any:
    """Resolve direct texture file references inside an asset state entry."""
    if isinstance(value, str):
        lower = value.lower()
        if lower.endswith(('.png', '.jpg', '.jpeg', '.webp', '.atlas')):
            tex = ctx.resolve_texture(value)
            return tex if tex is not None else value
        return value

    if isinstance(value, dict):
        entry = dict(value)
        if 'texture' in entry and isinstance(entry['texture'], str):
            tex = ctx.resolve_texture(entry['texture'])
            if tex is not None:
                entry['texture'] = tex
        return entry

    if isinstance(value, list):
        return [_resolve_asset_entry(item, ctx) for item in value]

    return value


def normalize_object_type_spec(
    name: str,
    raw_spec: dict[str, Any],
    ctx: BundleContext | None = None,
) -> dict[str, Any]:
    """Normalize a single entity prefab dictionary and resolve embedded texture paths."""
    spec: dict[str, Any] = dict(raw_spec)
    spec.setdefault('name', name)
    spec.setdefault('kind', name)

    raw_assets = spec.get('assets')
    if isinstance(raw_assets, dict) and ctx is not None:
        spec['assets'] = {
            str(state_key).strip().lower(): _resolve_asset_entry(asset_val, ctx)
            for state_key, asset_val in raw_assets.items()
        }

    raw_overlays = spec.get('overlay_layers')
    if isinstance(raw_overlays, list) and ctx is not None:
        spec['overlay_layers'] = [_resolve_asset_entry(item, ctx) for item in raw_overlays]

    return spec


class ObjectTypeSectionHandler:
    """Parse ``object_type`` (single) and ``object_types`` (multiple) manifest sections."""

    priority: int = 35
    kind: str = 'object_types'
    SECTIONS: frozenset[str] = frozenset({'object_type', 'object_types'})

    def can_handle(self, section_key: str) -> bool:
        return section_key in self.SECTIONS

    def handle(
        self,
        section_key: str,
        value: Any,
        ctx: BundleContext,
    ) -> dict[str, dict[str, Any]]:
        loaded: dict[str, dict[str, Any]] = {}

        if section_key == 'object_type':
            if not isinstance(value, dict):
                raise TypeError(f"'object_type' section must be a dict, got {type(value).__name__}")
            name = str(value.get('name') or value.get('kind') or ctx.default_name).strip()
            if not name:
                raise ValueError("Unnamed 'object_type' section without 'name', 'kind', or default_name")
            loaded[name] = normalize_object_type_spec(name, value, ctx)
            return loaded

        if isinstance(value, dict):
            for raw_name, raw_spec in value.items():
                if not isinstance(raw_spec, dict):
                    raise TypeError(
                        f"Object type {raw_name!r} must be a dict, got {type(raw_spec).__name__}"
                    )
                name = str(raw_name).strip()
                loaded[name] = normalize_object_type_spec(name, raw_spec, ctx)
            return loaded

        if isinstance(value, list):
            for idx, item in enumerate(value):
                if not isinstance(item, dict):
                    raise TypeError(
                        f"Object type entry #{idx} must be a dict, got {type(item).__name__}"
                    )
                name = str(item.get('name') or item.get('kind') or '').strip()
                if not name:
                    raise ValueError(f"Object type entry #{idx} must define 'name' or 'kind'")
                loaded[name] = normalize_object_type_spec(name, item, ctx)
            return loaded

        raise TypeError(
            f"'object_types' section must be a dict or list of dicts, got {type(value).__name__}"
        )
