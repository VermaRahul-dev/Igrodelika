"""Section marker dicts for TextDicLoader.

`SectionDict` marks a block (key with empty value, e.g. `layout:`).
`ValueDict` marks an explicit empty mapping value (`prop: {}`).
Both are plain dict subclasses, so users can ignore them.
"""
from __future__ import annotations


class SectionDict(dict):
    """A block parsed from an empty key (`layout:`, `<MyButton>:`)."""
    is_section = True


class ValueDict(dict):
    """An explicit empty mapping value (`prop: {}`)."""
    is_section = False