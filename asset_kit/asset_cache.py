from __future__ import annotations

from collections.abc import Iterator
from enum import StrEnum
from typing import Any

from .asset_entry import AssetEntry


class CacheScope(StrEnum):
    """Lifetime scope for cached assets."""

    SHARED = 'shared'  # Persistent global assets (UI, fonts, common icons, system textures)
    LOCAL = 'local'    # Scene/level-scoped assets (unloaded on level transitions)


class AssetCache:
    """Two-tier asset registry (shared + local) with alias mapping and miss tracking.

    Entries are keyed by `(kind, name)`, e.g. `('textures', 'duck_1')` or
    `('animations', 'duck')`, preventing collisions across different asset kinds.
    """

    def __init__(self) -> None:
        self._shared: dict[tuple[str, str], AssetEntry[Any]] = {}
        self._local: dict[tuple[str, str], AssetEntry[Any]] = {}
        self._misses: set[tuple[str, str]] = set()
        self._ambiguous: set[tuple[str, str]] = set()

    def _bucket(self, scope: CacheScope) -> dict[tuple[str, str], AssetEntry[Any]]:
        return self._shared if scope == CacheScope.SHARED else self._local

    # ------------------------------------------------------------------
    # Lookup & miss checks
    # ------------------------------------------------------------------

    def get(self, kind: str, key: str) -> AssetEntry[Any] | None:
        """Look up an entry in `local` scope first, falling back to `shared`."""
        cache_key = (kind, key)
        entry = self._local.get(cache_key)
        if entry is not None:
            return entry
        return self._shared.get(cache_key)

    def is_missed(self, kind: str, key: str) -> bool:
        """Return True if `(kind, key)` was previously recorded as missing."""
        return (kind, key) in self._misses

    def mark_missed(self, kind: str, key: str) -> None:
        """Record `(kind, key)` as missing to avoid repeated disk lookups."""
        self._misses.add((kind, key))

    # ------------------------------------------------------------------
    # Registration & miss invalidation
    # ------------------------------------------------------------------

    def put(
        self,
        entry: AssetEntry[Any],
        scope: CacheScope = CacheScope.LOCAL,
        *,
        allow_ambiguous: bool = False,
    ) -> None:
        """Register an asset under all of its aliases and clear matching misses.

        Args:
            entry: AssetEntry with at least one alias in `entry.aliases`.
            scope: Target lifetime bucket (`SHARED` or `LOCAL`).
            allow_ambiguous: If False, colliding secondary (short) aliases are evicted
                             and marked ambiguous so callers must use qualified names.
        """
        if not entry.aliases:
            raise ValueError(f'AssetEntry must have at least one alias: {entry!r}')

        bucket = self._bucket(scope)
        primary_alias = entry.aliases[0]

        for alias in entry.aliases:
            cache_key = (entry.kind, alias)

            if alias != primary_alias and not allow_ambiguous:
                if cache_key in self._ambiguous:
                    continue
                existing = self.get(entry.kind, alias)
                if existing is not None and existing is not entry:
                    # Evict colliding short alias and mark it ambiguous
                    self._local.pop(cache_key, None)
                    self._shared.pop(cache_key, None)
                    self._ambiguous.add(cache_key)
                    continue

            bucket[cache_key] = entry
            # Invalidate any prior miss for this alias (e.g. when a bundle loads later)
            self._misses.discard(cache_key)

    # ------------------------------------------------------------------
    # Eviction & cleanup
    # ------------------------------------------------------------------

    def remove(self, kind: str, key: str) -> AssetEntry[Any] | None:
        """Remove an entry and all of its aliases from both cache scopes."""
        entry = self.get(kind, key)
        if entry is None:
            return None

        for alias in entry.aliases:
            cache_key = (kind, alias)
            self._local.pop(cache_key, None)
            self._shared.pop(cache_key, None)
            self._misses.discard(cache_key)
            self._ambiguous.discard(cache_key)
        return entry

    def clear_local(self) -> list[AssetEntry[Any]]:
        """Clear all `local` entries and return unique evicted entries for disposal."""
        unique_entries = list(self._unique_in(self._local))
        self._local.clear()
        self._misses.clear()
        self._ambiguous.clear()
        return unique_entries

    def clear_misses(self, kind: str | None = None) -> None:
        """Clear recorded misses globally or for a specific asset `kind`."""
        if kind is None:
            self._misses.clear()
        else:
            self._misses = {m for m in self._misses if m[0] != kind}

    def clear_all(self) -> list[AssetEntry[Any]]:
        """Clear both `local` and `shared` tiers and return all unique evicted entries."""
        unique_entries = list(self._unique_in(self._local)) + list(self._unique_in(self._shared))
        self._local.clear()
        self._shared.clear()
        self._misses.clear()
        self._ambiguous.clear()
        return unique_entries

    # ------------------------------------------------------------------
    # Introspection & debugging
    # ------------------------------------------------------------------

    @staticmethod
    def _unique_in(bucket: dict[tuple[str, str], AssetEntry[Any]]) -> Iterator[AssetEntry[Any]]:
        seen: set[int] = set()
        for entry in bucket.values():
            obj_id = id(entry)
            if obj_id not in seen:
                seen.add(obj_id)
                yield entry

    def iter_entries(self, scope: CacheScope | None = None) -> Iterator[AssetEntry[Any]]:
        """Yield unique cached entries across the requested scope(s)."""
        if scope in (None, CacheScope.LOCAL):
            yield from self._unique_in(self._local)
        if scope in (None, CacheScope.SHARED):
            yield from self._unique_in(self._shared)

    def stats(self) -> dict[str, int]:
        """Return cache metrics for debug overlays and diagnostics."""
        return {
            'shared_assets': sum(1 for _ in self._unique_in(self._shared)),
            'local_assets': sum(1 for _ in self._unique_in(self._local)),
            'total_aliases': len(self._shared) + len(self._local),
            'misses': len(self._misses),
            'ambiguous': len(self._ambiguous),
        }


__all__ = [
    'CacheScope',
    'AssetCache',
]
