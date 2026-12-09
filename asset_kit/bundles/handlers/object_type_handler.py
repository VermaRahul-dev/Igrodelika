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
    ctx: Any = None,
) -> dict[str, Any]:
    """Normalize a single object prefab dict into standard `GameObject.from_spec` format."""
    spec: dict[str, Any] = dict(raw_spec)

    kind = str(spec.get('kind') or spec.get('name') or name or 'entity').strip()
    spec['kind'] = kind

    entity_type = str(spec.get('entity_type') or 'unit').strip().lower()
    spec['entity_type'] = entity_type

    default_state = str(
        spec.get('initial_state') or spec.get('state') or 'default'
    ).strip().lower()

    # Normalize `visuals` (string shorthand or {state: clip | {clip, loop}})
    raw_visuals = spec.get('visuals')
    if isinstance(raw_visuals, str) and raw_visuals.strip():
        clean_val = raw_visuals.strip().strip('\'"')
        spec['visuals'] = {default_state: clean_val, 'default': clean_val}
    elif isinstance(raw_visuals, dict):
        spec['visuals'] = {
            str(state_key).strip().lower(): (
                clip_val.strip().strip('\'"')
                if isinstance(clip_val, str)
                else dict(clip_val) if isinstance(clip_val, dict) else clip_val
            )
            for state_key, clip_val in raw_visuals.items()
        }

    # Normalize `sounds` (string shorthand or {state: sound | {sound, loop}})
    raw_sounds = spec.get('sounds')
    if isinstance(raw_sounds, str) and raw_sounds.strip():
        clean_snd = raw_sounds.strip().strip('\'"')
        spec['sounds'] = {default_state: clean_snd}
    elif isinstance(raw_sounds, dict):
        norm_sounds: dict[str, Any] = {}
        for state_key, snd_val in raw_sounds.items():
            sk = str(state_key).strip().lower()
            if isinstance(snd_val, str):
                norm_sounds[sk] = snd_val.strip().strip('\'"')
            elif isinstance(snd_val, dict):
                norm_sounds[sk] = {
                    'sound': str(snd_val.get('sound') or snd_val.get('name') or '').strip().strip('\'"'),
                    'loop': bool(snd_val.get('loop', False)),
                }
        spec['sounds'] = norm_sounds

    # Normalize `tags` and `immune_tags`
    for tag_key in ('tags', 'immune_tags'):
        raw_tags = spec.get(tag_key)
        if isinstance(raw_tags, str):
            spec[tag_key] = [t.strip() for t in raw_tags.split(',') if t.strip()]
        elif isinstance(raw_tags, (list, tuple, set)):
            spec[tag_key] = [str(t).strip() for t in raw_tags if str(t).strip()]

    raw_props = spec.get('props')
    spec['props'] = dict(raw_props) if isinstance(raw_props, dict) else {}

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
