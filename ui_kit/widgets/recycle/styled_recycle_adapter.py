# ui/widgets/recycle/styled_recycle_adapter.py
from __future__ import annotations

from typing import Any

from kivy.animation import Animation
from kivy.event import EventDispatcher
from kivy.metrics import dp
from kivy.uix.widget import Widget

from ui_kit import *


class StyledRecycleAdapter(EventDispatcher):
    """Base adapter, Android RecyclerView.Adapter style.

    Inherits EventDispatcher so subclasses can declare Kivy Properties
    (OptionProperty, ObjectProperty, ...) and use bind()/dispatch().
    """

    def __init__(self, items: list[Any] | None = None, **kwargs):
        super().__init__(**kwargs)
        self.items: list[Any] = list(items) if items is not None else []
        self._rv_ref = None

    @property
    def _rv(self):
        return self._rv_ref() if self._rv_ref is not None else None

    def get_count(self) -> int:
        return len(self.items)

    def get_view_type(self, index: int, item: Any) -> str:
        if isinstance(item, dict):
            return item.get('view_type', 'default')
        return 'default'

    def estimate_height(self, index: int, item: Any, view_type: str) -> float:
        return dp(64)

    def create_view(self, view_type: str) -> Widget:
        raise NotImplementedError('Реализуйте create_view(view_type) в адаптере')

    def bind_view(self, view: Widget, index: int, item: Any) -> None:
        raise NotImplementedError('Реализуйте bind_view(view, index, item) в адаптере')

    def unbind_view(self, view: Widget) -> None:
        Animation.cancel_all(view)
        if hasattr(view, 'hover'):
            view.hover = False
        if hasattr(view, 'selected'):
            view.selected = False

    # --- Data change notifications ---
    def set_items(self, items: list[Any]) -> None:
        self.items = list(items)
        self.notify_data_changed()

    def notify_data_changed(self) -> None:
        if self._rv is not None:
            self._rv.notify_data_changed()

    def notify_item_changed(self, index: int) -> None:
        if self._rv is not None:
            self._rv.notify_item_changed(index)

    def notify_item_inserted(self, index: int) -> None:
        if self._rv is not None:
            self._rv.notify_item_inserted(index)

    def notify_item_removed(self, index: int) -> None:
        if self._rv is not None:
            self._rv.notify_item_removed(index)

    # --- Ranges ---
    def append_items(self, new_items: list[Any]) -> None:
        """Быстро добавить пачку элементов в конец списка (пагинация)."""
        if not new_items:
            return
        start = len(self.items)
        self.items.extend(new_items)
        self.notify_item_range_inserted(start, len(new_items))

    def notify_item_range_inserted(self, start_index: int, count: int) -> None:
        if count > 0 and self._rv is not None:
            self._rv.notify_item_range_inserted(start_index, count)

    def remove_range(self, start_index: int, count: int) -> None:
        """Удалить `count` элементов начиная с `start_index` одним вызовом."""
        if count <= 0 or not (0 <= start_index < len(self.items)):
            return
        actual_count = min(count, len(self.items) - start_index)
        del self.items[start_index: start_index + actual_count]
        self.notify_item_range_removed(start_index, actual_count)

    def notify_item_range_removed(self, start_index: int, count: int) -> None:
        if count > 0 and self._rv is not None:
            self._rv.notify_item_range_removed(start_index, count)