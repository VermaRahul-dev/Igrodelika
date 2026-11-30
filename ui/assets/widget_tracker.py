"""
WidgetTracker — process-wide weak registry of live Styled* widgets.

Purpose:
    Allows global theme updates (UI.apply_theme / UI.refresh_all) to reach
    every live styled widget without manual factory calls or memory leaks.
"""
from __future__ import annotations

import weakref
from typing import Any, Iterator


class WidgetTracker:
    """Weak-reference registry of active styled widgets."""

    _widgets: weakref.WeakSet[Any] = weakref.WeakSet()

    @classmethod
    def register(cls, widget: Any) -> None:
        """Add a widget to the registry. Safe to call multiple times."""
        cls._widgets.add(widget)

    @classmethod
    def unregister(cls, widget: Any) -> None:
        """Explicitly remove a widget (GC removes dead widgets automatically)."""
        cls._widgets.discard(widget)

    @classmethod
    def iterate(cls) -> Iterator[Any]:
        """Yield a safe snapshot of all live widgets (immune to set mutation)."""
        yield from list(cls._widgets)

    @classmethod
    def clear(cls) -> None:
        """Drop all tracked widgets (useful for tests or app restart)."""
        cls._widgets.clear()

    @classmethod
    def count(cls) -> int:
        """Return the number of currently alive tracked widgets."""
        return len(cls._widgets)
