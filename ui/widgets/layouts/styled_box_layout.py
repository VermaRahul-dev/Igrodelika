"""
StyledBoxLayout — BoxLayout with style-driven background, main-axis `justify`,
and cross-axis `align_items` support.
"""
from __future__ import annotations

from kivy.factory import Factory
from kivy.properties import OptionProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from ...mixins.auto_size_mixin import AutoSizeMixin
from ...mixins.styled_widget_mixin import StyledWidgetMixin


class StyledBoxLayout(StyledWidgetMixin, BoxLayout):
    """BoxLayout with style-driven background, justify, and cross-axis alignment."""

    # Main axis justification
    justify = OptionProperty('start', options=('start', 'center', 'end'))

    # Cross axis alignment (None = respect child's own pos_x / pos_y / pos_hint)
    align_items = OptionProperty(
        None, options=('start', 'center', 'end', 'stretch'), allownone=True
    )

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}
        kwargs.setdefault('style', 'container')
        self._watched_children: list[Widget] = []
        super().__init__(**kwargs)
        if theme is not None:
            self.theme = theme

        self.bind(
            children=self._on_children_changed,
            orientation=self._on_orientation_changed,
            align_items=self._apply_cross_alignment,
        )

        self._init_style(theme, explicit)
        self.activate_auto_size()
        self._rebuild_spacers()

    # ------------------------------------------------------------------ #
    #  AutoSizeMixin contract
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        return self.minimum_size

    def _subscribe_content(self):
        self.bind(minimum_size=self._on_minimum_size)

    def _unsubscribe_content(self):
        self.unbind(minimum_size=self._on_minimum_size)

    def _on_minimum_size(self, *a):
        self._update_size()

    # ------------------------------------------------------------------ #
    #  Cross-axis alignment (align_items)
    # ------------------------------------------------------------------ #

    def _apply_cross_alignment(self, *a):
        mode = self.align_items
        if mode is None:
            return

        is_vert = (self.orientation == 'vertical')

        for child in self.children:
            if getattr(child, '_is_spacer', False):
                continue

            # Respect explicit pos_x / pos_y set on the child via AutoSizeMixin
            if is_vert and getattr(child, 'pos_x', None) is not None:
                continue
            if not is_vert and getattr(child, 'pos_y', None) is not None:
                continue

            if is_vert:
                if mode == 'stretch':
                    child.size_hint_x = 1
                    continue
                if child.size_hint_x == 1:
                    continue

                hint = dict(child.pos_hint or {})
                for k in ('x', 'center_x', 'right'):
                    hint.pop(k, None)

                if mode == 'start':
                    hint['x'] = 0.0
                elif mode == 'center':
                    hint['center_x'] = 0.5
                elif mode == 'end':
                    hint['right'] = 1.0
                child.pos_hint = hint
            else:
                if mode == 'stretch':
                    child.size_hint_y = 1
                    continue
                if child.size_hint_y == 1:
                    continue

                hint = dict(child.pos_hint or {})
                for k in ('y', 'center_y', 'top'):
                    hint.pop(k, None)

                if mode == 'start':
                    hint['top'] = 1.0
                elif mode == 'center':
                    hint['center_y'] = 0.5
                elif mode == 'end':
                    hint['y'] = 0.0
                child.pos_hint = hint

        self.do_layout()

    # ------------------------------------------------------------------ #
    #  Main-axis justification (justify)
    # ------------------------------------------------------------------ #

    def on_justify(self, instance, value):
        self._rebuild_spacers()

    def justify_to(self, value):
        self.justify = value

    def _on_orientation_changed(self, *a):
        self._rebuild_spacers()
        self._apply_cross_alignment()

    def _on_children_changed(self, instance, value):
        if getattr(self, '_rebuilding_spacers', False):
            return
        self._sync_child_watchers()
        self._rebuild_spacers()
        self._apply_cross_alignment()

    def _rebuild_spacers(self, *a):
        self._rebuilding_spacers = True
        try:
            for child in list(self.children):
                if getattr(child, '_is_spacer', False):
                    self.remove_widget(child)

            real_children = [
                c for c in self.children
                if not getattr(c, '_is_spacer', False)
            ]
            if not real_children:
                self.do_layout()
                return

            is_vert = (self.orientation == 'vertical')
            if is_vert:
                if getattr(self, 'auto_size_y', False) or any(
                    c.size_hint_y is not None for c in real_children
                ):
                    self.do_layout()
                    return
            else:
                if getattr(self, 'auto_size_x', False) or any(
                    c.size_hint_x is not None for c in real_children
                ):
                    self.do_layout()
                    return

            mode = self.justify
            if is_vert:
                top = Widget(size_hint=(1, 1)); top._is_spacer = True
                bottom = Widget(size_hint=(1, 1)); bottom._is_spacer = True
                if mode == 'start':
                    self.add_widget(bottom)
                elif mode == 'end':
                    self.add_widget(top, index=len(self.children))
                elif mode == 'center':
                    self.add_widget(top, index=len(self.children))
                    self.add_widget(bottom)
            else:
                left = Widget(size_hint=(1, 1)); left._is_spacer = True
                right = Widget(size_hint=(1, 1)); right._is_spacer = True
                if mode == 'start':
                    self.add_widget(right)
                elif mode == 'end':
                    self.add_widget(left, index=len(self.children))
                elif mode == 'center':
                    self.add_widget(left, index=len(self.children))
                    self.add_widget(right)

            self.do_layout()
        finally:
            self._rebuilding_spacers = False


    def _sync_child_watchers(self):
        current = [c for c in self.children if not getattr(c, '_is_spacer', False)]
        for old in self._watched_children:
            if old not in current:
                old.unbind(size_hint_x=self._rebuild_spacers, size_hint_y=self._rebuild_spacers)
        for child in current:
            if child not in self._watched_children:
                child.bind(size_hint_x=self._rebuild_spacers, size_hint_y=self._rebuild_spacers)
        self._watched_children = current
        
Factory.register('StyledBoxLayout', cls=StyledBoxLayout)
