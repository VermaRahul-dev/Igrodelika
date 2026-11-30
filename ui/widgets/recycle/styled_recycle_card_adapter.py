"""
StyledRecycleCardAdapter — adapter for StyledRecycleView / StyledCarousel
rendering StyledCard instances with safe pool recycling and per-item expanded state.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty

from ..styled_card import StyledCard
from .styled_recycle_adapter import StyledRecycleAdapter


class StyledRecycleCardAdapter(StyledRecycleAdapter):
    """Adapter binding dict items to StyledCard views in a virtualized list or carousel."""

    card_style = StringProperty('card')
    auto_translate = BooleanProperty(True)

    on_action_click = ObjectProperty(None, allownone=True)   # (index, item_dict, card, action_dict)
    on_media_click = ObjectProperty(None, allownone=True)    # (index, item_dict, card)

    def __init__(
        self,
        items: list[dict] | None = None,
        *,
        card_style: str = 'card',
        auto_translate: bool = True,
        on_action_click: Optional[Callable[[int, dict, StyledCard, dict], None]] = None,
        on_media_click: Optional[Callable[[int, dict, StyledCard], None]] = None,
        card_factory: Optional[Callable[[], StyledCard]] = None,
        card_binder: Optional[Callable[[StyledCard, int, dict], None]] = None,
    ):
        super().__init__(items)
        self.card_style = card_style
        self.auto_translate = bool(auto_translate)
        self.on_action_click = on_action_click
        self.on_media_click = on_media_click
        self._custom_card_factory = card_factory
        self._custom_card_binder = card_binder

    def get_view_type(self, index: int, item: Any) -> str:
        if isinstance(item, dict):
            return item.get('type', 'card')
        return 'card'

    def estimate_height(self, index: int, item: Any, view_type: str) -> float:
        if not isinstance(item, dict):
            return dp(120)

        h = dp(28)  # padding top + bottom
        has_header = bool(item.get('source_name') or item.get('author_name') or item.get('date_text'))
        has_media = bool(item.get('image') or item.get('media_widget'))
        has_title = bool(item.get('title'))
        has_body = bool(item.get('body'))
        has_actions = bool(item.get('actions'))

        sections = 0
        if has_header:
            h += dp(24)
            sections += 1
        if has_media:
            h += float(item.get('media_height', dp(180)))
            sections += 1
        if has_title:
            h += dp(26)
            sections += 1
        if has_body:
            lines = int(item.get('collapsed_lines', 3))
            h += dp(20) * (lines + 1 if item.get('expanded') else lines)
            sections += 1
        if has_actions:
            h += dp(36)
            sections += 1

        if sections > 1:
            h += dp(8) * (sections - 1)
        return max(dp(64), h)

    def create_view(self, view_type: str) -> StyledCard:
        if self._custom_card_factory:
            return self._custom_card_factory()
        return StyledCard(
            style=self.card_style,
            size_hint=(None, None),
            auto_size_y=True,
            auto_translate=self.auto_translate,
        )

    def bind_view(self, view: StyledCard, index: int, item: Any) -> None:
        self.unbind_view(view)
        view._recycle_index = index

        if self._custom_card_binder:
            self._custom_card_binder(view, index, item)
            return

        if not isinstance(item, dict):
            return

        # 1. Reset localization flags BEFORE assigning strings (pool safety)
        view.tr_args = dict(item.get('tr_args') or {})
        view.tr_count = item.get('tr_count', None)
        view.auto_translate = bool(item.get('auto_translate', self.auto_translate))

        # 2. Bind sections (missing keys reset to empty -> sections auto-collapse)
        view.style = item.get('style', self.card_style)
        view.value = item.get('value', index)
        view.item_id = str(item.get('item_id', item.get('value', f'card-{index}')))

        view.source_name = item.get('source_name', '')
        view.source_icon = item.get('source_icon', '')
        view.author_name = item.get('author_name', '')
        view.author_icon = item.get('author_icon', '')
        view.date_text = item.get('date_text', '')

        view.media_height = float(item.get('media_height', dp(180)))
        view.media_widget = item.get('media_widget', None)
        view.image = item.get('image', '')

        view.title = item.get('title', '')
        view.collapsed_lines = int(item.get('collapsed_lines', 3))
        view.expanded = bool(item.get('expanded', False))
        view.body = item.get('body', '')

        view.actions = list(item.get('actions') or [])

        # 3. Persist expanded state back into dict & forward callbacks
        view.bind(expanded=self._on_card_expanded)
        view.on_action_click = self._handle_action_click
        view.on_media_click = self._handle_media_click

    def unbind_view(self, view: StyledCard) -> None:
        super().unbind_view(view)
        try:
            view.unbind(expanded=self._on_card_expanded)
        except Exception:
            pass
        view.on_action_click = None
        view.on_media_click = None
        if getattr(view, 'media_widget', None) is not None:
            view.media_widget = None

    def _on_card_expanded(self, card: StyledCard, expanded: bool) -> None:
        idx = getattr(card, '_recycle_index', -1)
        if 0 <= idx < len(self.items) and isinstance(self.items[idx], dict):
            self.items[idx]['expanded'] = bool(expanded)

    def _handle_action_click(self, card: StyledCard, action: dict) -> None:
        idx = getattr(card, '_recycle_index', -1)
        if callable(self.on_action_click) and 0 <= idx < len(self.items):
            self.on_action_click(idx, self.items[idx], card, action)

    def _handle_media_click(self, card: StyledCard) -> None:
        idx = getattr(card, '_recycle_index', -1)
        if callable(self.on_media_click) and 0 <= idx < len(self.items):
            self.on_media_click(idx, self.items[idx], card)
