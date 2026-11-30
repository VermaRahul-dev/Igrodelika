from __future__ import annotations

from pathlib import Path
from typing import Any

from .io.text_asset_io import TextAssetIO

_MENU_EXTS = ('.json', '.txt', '.menu')



class MenuParser:
    """Parser and serializer for flat and nested menu definitions."""

    @classmethod
    def load(cls, path: str | Path) -> list[dict]:
        """Load a menu file (.json / .txt / .menu) and return entry specs."""
        p = Path(path)
        if p.suffix.lower() not in _MENU_EXTS:
            raise ValueError(
                f"Unsupported menu file extension: {p.suffix!r} "
                f"(expected {_MENU_EXTS})"
            )
        data = TextAssetIO.load(p)
        return cls.parse_data(data)

    @classmethod
    def save(cls, entries: list[dict], path: str | Path) -> Path:
        """Write flat entry list under `items:` (round-trips with parse)."""
        p = Path(path)
        if p.suffix.lower() not in _MENU_EXTS:
            raise ValueError(
                f"Unsupported menu file extension: {p.suffix!r} "
                f"(expected {_MENU_EXTS})"
            )
        return TextAssetIO.save(cls.to_dict(entries), p)

    @staticmethod
    def to_dict(entries: list[dict]) -> dict[str, Any]:
        """Serialize flat entry list into a dictionary structure."""
        return {'items': list(entries)}

    @classmethod
    def parse_data(cls, data: Any) -> list[dict]:
        """Parse nested or flat menu data into a flat list of entry specs."""
        if isinstance(data, list):
            return cls._parse_flat(data)
        if not isinstance(data, dict):
            raise ValueError(
                f"Menu data must be a dict or list, got {type(data).__name__}"
            )
        if 'items' in data and isinstance(data['items'], (list, dict)):
            return cls._parse_flat(cls._normalize_items(data['items']))
        return cls._parse_nested(data)

    @classmethod
    def parse_items_dict(cls, d: dict) -> list[dict]:
        """Parse a {key: value} dict of items (no section headers) into entry specs."""
        parsed: list[dict] = []
        for key, value in d.items():
            parsed.extend(cls._parse_entry(key, value))
        return parsed

    # ------------------------------------------------------------------ #
    #  Flat form helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _normalize_items(items: Any) -> list:
        """Accept list or dict with int-like keys (TextDicLoader 'items:' form)."""
        if isinstance(items, list):
            return items
        if isinstance(items, dict):
            if not items:
                return []
            try:
                keys = sorted(items.keys(), key=lambda k: int(k))
            except (ValueError, TypeError):
                return list(items.values())
            return [items[k] for k in keys]
        raise ValueError(
            f"'items' must be list or dict, got {type(items).__name__}"
        )

    @classmethod
    def _parse_flat(cls, items: list) -> list[dict]:
        parsed = []
        for i, raw in enumerate(items):
            if not isinstance(raw, dict):
                raise ValueError(f"Menu entry #{i} must be a dict, got {raw!r}")

            kind = raw.get('kind', 'action')
            if kind == 'separator':
                parsed.append({'kind': 'separator'})
                continue
            if kind == 'section':
                text = raw.get('text', '')
                if not text:
                    raise ValueError(f"Section #{i} requires 'text'")
                parsed.append({'kind': 'section', 'text': text})
                continue

            entry = {'kind': 'action', **{
                k: v for k, v in raw.items() if k != 'kind'
            }}
            if 'items' in entry:
                sub_raw = entry.pop('items')
                entry['has_submenu'] = True
                entry['submenu_data'] = cls._parse_submenu_items(sub_raw)
            parsed.append(entry)
        return parsed

    @classmethod
    def _parse_submenu_items(cls, sub_raw: Any) -> list[dict]:
        """Parse a nested 'items' payload (dict sections or flat list)."""
        if isinstance(sub_raw, dict):
            if cls._looks_like_sections(sub_raw):
                return cls._parse_nested(sub_raw)
            return cls._parse_flat([
                {'kind': 'action', 'value': key,
                 **(cls._entry_value_to_kwargs(key, val))}
                for key, val in sub_raw.items()
            ])
        if isinstance(sub_raw, list):
            return cls._parse_flat(sub_raw)
        raise ValueError(f"Submenu 'items' must be dict or list, got {sub_raw!r}")

    @staticmethod
    def _looks_like_sections(d: dict) -> bool:
        """True if any value is a dict without 'text' (i.e. a section)."""
        for val in d.values():
            if isinstance(val, dict) and 'text' not in val and val.get('kind') != 'separator':
                return True
        return False

    # ------------------------------------------------------------------ #
    #  Nested form helpers (sections as dict values)
    # ------------------------------------------------------------------ #

    @classmethod
    def _parse_nested(cls, data: dict) -> list[dict]:
        parsed = []
        for key, value in data.items():
            if cls._is_section(key, value):
                parsed.append({'kind': 'section', 'text': cls._humanize(key)})
                for sub_key, sub_val in (value or {}).items():
                    if sub_key == 'kind':
                        continue
                    parsed.extend(cls._parse_entry(sub_key, sub_val))
            else:
                parsed.extend(cls._parse_entry(key, value))
        return parsed

    @staticmethod
    def _is_section(key: str, value: Any) -> bool:
        if not isinstance(value, dict):
            return False
        if value.get('kind') == 'section':
            return True
        if value.get('kind') in ('action', 'separator'):
            return False
        return 'text' not in value

    @classmethod
    def _parse_entry(cls, key: str, value: Any) -> list[dict]:
        if key == 'separator':
            return [{'kind': 'separator'}]
        if isinstance(value, dict) and value.get('kind') == 'separator':
            return [{'kind': 'separator'}]

        if value is None or value == {}:
            return [{'kind': 'action', 'text': cls._humanize(key), 'value': key}]
        if isinstance(value, str):
            return [{'kind': 'action', 'text': value, 'value': key}]

        if isinstance(value, dict):
            d = dict(value)
            d.pop('kind', None)
            d.setdefault('value', key)
            d.setdefault('text', cls._humanize(key))
            if 'items' in d:
                d['has_submenu'] = True
                d['submenu_data'] = cls._parse_submenu_items(d.pop('items'))
            return [{'kind': 'action', **d}]

        raise ValueError(f"Unsupported menu entry {key!r}: {value!r}")

    @classmethod
    def _entry_value_to_kwargs(cls, key: str, val: Any) -> dict:
        """Normalize a {key: value} pair inside a submenu dict to entry kwargs."""
        if val is None or val == {}:
            return {'text': cls._humanize(key), 'value': key}
        if isinstance(val, str):
            return {'text': val, 'value': key}
        if isinstance(val, dict):
            d = dict(val)
            d.pop('kind', None)
            d.setdefault('value', key)
            d.setdefault('text', cls._humanize(key))
            if 'items' in d:
                d['has_submenu'] = True
                d['submenu_data'] = cls._parse_submenu_items(d.pop('items'))
            return d
        return {'text': str(val), 'value': key}

    @staticmethod
    def _humanize(key: str) -> str:
        return key.replace('_', ' ').capitalize()
