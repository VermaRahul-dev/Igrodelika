"""
StyledCard — modular content feed card with configurable section order,
true zero-gap collapsing sections, animated expandable body text, custom media
slot with click support, and RecycleView view-recycling compatibility.
"""
from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.recycleview.views import RecycleDataViewBehavior
from kivy.uix.stencilview import StencilView
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from .styled_button import StyledButton
from .styled_icon import StyledIcon
from .styled_label import StyledLabel


DEFAULT_SECTION_ORDER = ['title', 'media', 'body', 'meta', 'actions']


class _ClickableText(ButtonBehavior, StyledLabel):
    """Clickable label for 'Read more / Show less' toggle."""
    pass


class _ClickableMediaBox(ButtonBehavior, BoxLayout):
    """Media container that supports on_release while letting child widgets handle touches."""
    def __init__(self, **kwargs):
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (1, None))
        super().__init__(**kwargs)


class _MediaPlaceholder(Widget):
    """Temporary black placeholder for media until image loader is connected."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            Color(0.1, 0.1, 0.1, 1.0)
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_rect, size=self._sync_rect)

    def _sync_rect(self, *args) -> None:
        self._rect.pos = self.pos
        self._rect.size = self.size


class _TextClipper(StencilView):
    """Clips overflowing text cleanly during collapsed state and height animation."""
    def __init__(self, label: StyledLabel, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (1, None)
        self.height = 0
        self.label = label
        self.add_widget(label)
        self.bind(pos=self._sync_label, size=self._sync_label)
        label.bind(height=self._sync_label)

    def _sync_label(self, *args) -> None:
        self.label.x = self.x
        self.label.width = self.width
        self.label.top = self.top


class StyledCard(RecycleDataViewBehavior, StyledWidgetMixin, BoxLayout):
    """Material 3 Feed Card with configurable section order and auto-collapsing empty sections."""

    __events__ = ('on_action_click', 'on_media_click', 'on_expand_change')

    # --- Layout ---
    section_order = ListProperty(list(DEFAULT_SECTION_ORDER))
    section_gap = NumericProperty(dp(8))

    # --- Meta (Source / Author / Date) ---
    source_name = StringProperty('')
    source_icon = StringProperty('')
    author_name = StringProperty('')
    author_icon = StringProperty('')
    date_text = StringProperty('')

    # --- Media ---
    image = StringProperty('')
    media_height = NumericProperty(dp(180))
    media_widget = ObjectProperty(None, allownone=True)

    # --- Title ---
    title = StringProperty('')

    # --- Body ---
    body = StringProperty('')
    collapsed_lines = NumericProperty(3)
    expanded = BooleanProperty(False)
    read_more_text = StringProperty('card.read_more')
    show_less_text = StringProperty('card.show_less')

    # --- Actions ---
    actions = ListProperty([])

    # --- State ---
    value = ObjectProperty(None, allownone=True)
    item_id = StringProperty('')

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', 'card')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_x', 'fill')
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('auto_size_y', False)
        kwargs.setdefault('spacing', kwargs.get('section_gap', dp(8)))
        kwargs.setdefault('padding', [dp(16), dp(14), dp(16), dp(14)])

        self._is_recycling = False
        self._sync_trigger = Clock.create_trigger(self._sync_all, -1)

        super().__init__(**kwargs)

        self.bind(
            section_gap=self.setter('spacing'),
            minimum_height=self._on_minimum_height,
            width=self._on_width_change,
            padding=self._on_width_change,
        )

        self._build_sections()
        self._init_style(theme, explicit)

        self.bind(
            section_order=self._schedule_sync,
            source_name=self._schedule_sync,
            source_icon=self._schedule_sync,
            author_name=self._schedule_sync,
            author_icon=self._schedule_sync,
            date_text=self._schedule_sync,
            image=self._schedule_sync,
            media_height=self._schedule_sync,
            media_widget=self._schedule_sync,
            title=self._schedule_sync,
            body=self._schedule_sync,
            collapsed_lines=self._schedule_sync,
            read_more_text=self._schedule_sync,
            show_less_text=self._schedule_sync,
            actions=self._schedule_sync,
            expanded=self._on_expanded_changed,
        )

        self._sync_all()

    # ------------------------------------------------------------------ #
    #  RecycleView Integration
    # ------------------------------------------------------------------ #

    def refresh_view_attrs(self, rv, index: int, data: dict) -> None:
        """Called by RecycleView when recycling this card for a new data item."""
        self._is_recycling = True
        Animation.cancel_all(self._body_clipper, 'height')

        defaults = {
            'section_order': list(DEFAULT_SECTION_ORDER),
            'source_name': '',
            'source_icon': '',
            'author_name': '',
            'author_icon': '',
            'date_text': '',
            'image': '',
            'media_height': dp(180),
            'media_widget': None,
            'title': '',
            'body': '',
            'collapsed_lines': 3,
            'expanded': False,
            'actions': [],
            'value': None,
            'item_id': '',
        }
        merged = {**defaults, **data}
        super().refresh_view_attrs(rv, index, merged)

        self._is_recycling = False
        self._sync_all(animate_body=False)

    def _on_minimum_height(self, instance, value: float) -> None:
        self.height = value
        if self.parent and hasattr(self.parent, 'trigger_layout'):
            self.parent.trigger_layout()

    def _on_width_change(self, *args) -> None:
        if self.width > 0:
            self._sync_body(animate=False)

    def _schedule_sync(self, *args) -> None:
        if not self._is_recycling:
            self._sync_trigger()

    def _on_expanded_changed(self, instance, value: bool) -> None:
        if self._is_recycling:
            return
        self._sync_body(animate=True)
        self.dispatch('on_expand_change', value)

    # ------------------------------------------------------------------ #
    #  Public Helpers (Actions)
    # ------------------------------------------------------------------ #

    def add_action(self, spec: dict) -> None:
        """Appends a new action button specification and refreshes the actions bar."""
        self.actions = [*self.actions, spec]

    def remove_action(self, action_id: str) -> None:
        """Removes an action button by its 'id' field."""
        self.actions = [a for a in self.actions if a.get('id') != action_id]

    def update_action(self, action_id: str, **updates) -> None:
        """Updates fields (e.g. text, icon, active, style) of an existing action by 'id'."""
        self.actions = [
            {**a, **updates} if a.get('id') == action_id else a
            for a in self.actions
        ]

    # ------------------------------------------------------------------ #
    #  Build Sections
    # ------------------------------------------------------------------ #

    def _build_sections(self) -> None:
        # 1. Meta (Source / Author / Date)
        self._meta_box = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(24),
            spacing=dp(6),
        )
        self._meta_icon = StyledIcon(
            icon_size=dp(20),
            size_x=20,
            size_y=20,
            pos_hint={'center_y': 0.5},
        )
        self._meta_label = StyledLabel(
            text='',
            style='label-medium',
            size_x='fill',
            size_y=22,
            halign='left',
            valign='middle',
            shorten=True,
            shorten_from='right',
            pos_hint={'center_y': 0.5},
        )
        self._meta_date = StyledLabel(
            text='',
            style='body-small',
            size_x='auto',
            size_y=22,
            halign='right',
            valign='middle',
            pos_hint={'center_y': 0.5},
        )
        self._meta_box.add_widget(self._meta_icon)
        self._meta_box.add_widget(self._meta_label)
        self._meta_box.add_widget(self._meta_date)

        # 2. Media
        self._media_box = _ClickableMediaBox(height=dp(180))
        self._media_box.bind(on_release=self._fire_media_click)

        # 3. Title
        self._title_lbl = StyledLabel(
            text='',
            style='card-title',
            size_x='fill',
            size_y='auto',
            halign='left',
            valign='top',
        )

        # 4. Body
        self._body_box = BoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            spacing=dp(4),
        )
        self._body_box.bind(minimum_height=self._body_box.setter('height'))

        self._body_lbl = StyledLabel(
            text='',
            style='card-body',
            size_x='fill',
            size_y='auto',
            halign='left',
            valign='top',
        )
        self._body_clipper = _TextClipper(self._body_lbl)

        self._toggle_lbl = _ClickableText(
            text=self.read_more_text,
            style='label-medium',
            size_x='fill',
            size_y=22,
            halign='left',
            valign='middle',
        )
        self._toggle_lbl.bind(on_release=lambda *_: setattr(self, 'expanded', not self.expanded))

        self._body_box.add_widget(self._body_clipper)

        # 5. Actions
        self._actions_box = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(36),
            spacing=dp(6),
        )

    # ------------------------------------------------------------------ #
    #  Sync Logic
    # ------------------------------------------------------------------ #

    def _sync_all(self, *args, animate_body: bool = False) -> None:
        sections_map = {
            'meta': (self._meta_box, self._sync_meta()),
            'media': (self._media_box, self._sync_media()),
            'title': (self._title_lbl, self._sync_title()),
            'body': (self._body_box, self._sync_body(animate=animate_body)),
            'actions': (self._actions_box, self._sync_actions()),
        }

        desired_sections = []
        for key in self.section_order:
            item = sections_map.get(key)
            if item and item[1]:
                desired_sections.append(item[0])

        current_sections = list(reversed(self.children))
        if current_sections != desired_sections:
            self.clear_widgets()
            for section in desired_sections:
                self.add_widget(section)

    def _sync_meta(self) -> bool:
        icon_src = self.source_icon or self.author_icon
        parts = [p for p in (self.source_name.strip(), self.author_name.strip()) if p]
        meta_str = ' · '.join(parts)
        date_str = self.date_text.strip()

        if not (icon_src or meta_str or date_str):
            return False

        if icon_src:
            self._meta_icon.asset = icon_src
            self._meta_icon.size_x = 20
            self._meta_icon.size_y = 20
            self._meta_icon.opacity = 1.0
        else:
            self._meta_icon.asset = ''
            self._meta_icon.size_x = 0
            self._meta_icon.size_y = 0
            self._meta_icon.opacity = 0.0

        self._meta_label.text = meta_str
        self._meta_date.text = date_str
        self._meta_date.size_x = 'auto' if date_str else 0
        return True

    def _sync_media(self) -> bool:
        self._media_box.clear_widgets()
        if not (self.media_widget or self.image):
            return False

        self._media_box.height = float(self.media_height)

        if self.media_widget is not None:
            w = self.media_widget
            if w.parent is not None:
                w.parent.remove_widget(w)
            w.size_hint = (1, 1)
            self._media_box.add_widget(w)
        elif self.image:
            self._media_box.add_widget(_MediaPlaceholder(size_hint=(1, 1)))
        return True

    def _sync_title(self) -> bool:
        txt = self.title.strip()
        if not txt:
            return False
        self._title_lbl.text = txt
        return True

    def _sync_body(self, animate: bool = False) -> bool:
        txt = self.body.strip()
        if not txt:
            return False

        pad_left = self.padding[0] if len(self.padding) >= 1 else 0
        pad_right = self.padding[2] if len(self.padding) >= 3 else pad_left
        inner_w = max(dp(40), self.width - pad_left - pad_right)

        self._body_lbl.width = inner_w
        self._body_lbl.text = txt
        self._body_lbl.texture_update()

        full_h = self._body_lbl.texture_size[1]
        self._body_lbl.height = full_h

        line_h = float(getattr(self._body_lbl, 'line_height', 1.2) * self._body_lbl.font_size) or sp(18)
        max_collapsed_h = line_h * self.collapsed_lines

        is_overflowing = full_h > (max_collapsed_h + dp(4))

        if is_overflowing:
            self._toggle_lbl.text = self.show_less_text if self.expanded else self.read_more_text
            if self._toggle_lbl.parent is None:
                self._body_box.add_widget(self._toggle_lbl)
            target_h = full_h if self.expanded else max_collapsed_h
        else:
            if self._toggle_lbl.parent is not None:
                self._body_box.remove_widget(self._toggle_lbl)
            target_h = full_h

        Animation.cancel_all(self._body_clipper, 'height')
        if animate and abs(self._body_clipper.height - target_h) > 1:
            Animation(height=target_h, duration=0.22, t='out_cubic').start(self._body_clipper)
        else:
            self._body_clipper.height = target_h

        return True

    def _sync_actions(self) -> bool:
        self._actions_box.clear_widgets()
        items = [s for s in (self.actions or []) if isinstance(s, dict)]
        if not items:
            return False

        for spec in items:
            is_active = bool(spec.get('active', False))
            btn = StyledButton(
                text=str(spec.get('text', '')),
                icon=str(spec.get('icon', '')),
                style=spec.get('style', 'tonal-button' if is_active else 'text-button'),
                auto_translate=bool(spec.get('auto_translate', self.auto_translate)),
                size_x='auto',
                size_y=32,
                padding=[dp(12), 0, dp(12), 0],
                pos_hint={'center_y': 0.5},
            )
            btn.bind(on_release=lambda _b, s=spec: self._fire_action(s))
            self._actions_box.add_widget(btn)
        return True

    # ------------------------------------------------------------------ #
    #  Events & Default Handlers
    # ------------------------------------------------------------------ #

    def _fire_action(self, spec: dict) -> None:
        self.dispatch('on_action_click', spec)

    def _fire_media_click(self, *args) -> None:
        self.dispatch('on_media_click')

    def on_action_click(self, spec: dict) -> None:
        pass

    def on_media_click(self) -> None:
        pass

    def on_expand_change(self, expanded: bool) -> None:
        pass

    # ------------------------------------------------------------------ #
    #  Colors
    # ------------------------------------------------------------------ #

    def _apply_content_color(self) -> None:
        palette = self._palette() or {}
        primary = tuple(palette.get('primary', (0.4, 0.31, 0.64, 1.0)))
        muted = tuple(palette.get('on_surface_variant', (0.45, 0.45, 0.5, 1.0)))
        self._toggle_lbl.color = primary
        self._meta_date.color = muted


Factory.register('StyledCard', cls=StyledCard)
