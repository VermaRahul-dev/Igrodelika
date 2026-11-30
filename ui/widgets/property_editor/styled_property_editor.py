"""
StyledPropertyEditor — two-column Property Inspector with draggable column split,
collapsible sections, automatic localization, and modular value editors.
"""
from __future__ import annotations

from typing import Any, Callable
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import NumericProperty, ObjectProperty, BooleanProperty
from kivy.uix.boxlayout import BoxLayout

from kivy.uix.widget import Widget

from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..list.styled_section import StyledSection
from ..styled_label import StyledLabel
from ._property_row import _PropertyRow
from ._section_body import _SectionBody
from .editors import EditorContext, PropertyEditorRegistry



class StyledPropertyEditor(StyledWidgetMixin, BoxLayout):
    """Two-column Property Inspector with draggable column split and collapsible sections."""

    split_ratio = NumericProperty(0.42)
    value_changed = ObjectProperty(None, allownone=True)  # (prop_key, new_value)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', 'panel')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (1, None))
        kwargs.setdefault('spacing', 0)
        kwargs.setdefault('padding', 0)

        super().__init__(**kwargs)

        self._rows: dict[str, _PropertyRow] = {}
        self._values: dict[str, Any] = {}
        self._setters: dict[str, Callable[[Any], None]] = {}
        self._sections: list[StyledSection] = []
        self._current_body: _SectionBody | None = None
        self._last_row_in_section: _PropertyRow | None = None

        self._init_style(theme, explicit)
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            split_ratio=self._sync_split_ratio,
            minimum_height=self._sync_height,
        )
        Clock.schedule_once(self._sync_height, 0)

    def _sync_height(self, *_args):
        self.height = self.minimum_height

    def _sync_split_ratio(self, _inst, ratio: float):
        for row in self._rows.values():
            row.split_ratio = ratio

    def _on_divider_dragged(self, start_ratio: float, dx: float):
        avail = max(dp(80), self.width - dp(40))
        new_ratio = start_ratio + (dx / avail)
        self.split_ratio = max(0.2, min(0.8, new_ratio))

    # ------------------------------------------------------------------ #
    #  Public API: Sections & Properties
    # ------------------------------------------------------------------ #

    def add_section(
        self,
        title: str,
        *,
        icon: str = '',
        allow_folding: bool = True,
        collapsed: bool = False,
    ) -> StyledSection:
        if self._last_row_in_section is not None:
            self._last_row_in_section.show_separator = False
            self._last_row_in_section = None
        sec = StyledSection(
            text=title,
            icon=icon,
            style='list-section',
            theme=self._style_theme,
            allow_folding=allow_folding,
            collapsed=collapsed,
            auto_translate=self.auto_translate,
        )
        sec.bind(on_collapse=self._on_section_collapse)
        self._sections.append(sec)
        self.add_widget(sec)

        body = _SectionBody(spacing=0)
        if collapsed:
            body._locked = True
            body.height = 0
            body.opacity = 0.0
        sec._body = body
        self._current_body = body
        self.add_widget(body)
        return sec

    def add_property(
        self,
        key: str,
        label: str,
        value: Any = None,
        *,
        kind: str = 'text',
        options: list[Any] | None = None,
        min_val: float = 0.0,
        max_val: float = 100.0,
        step: float = 0.0,
        auto_translate: bool | None = None,
        editor_widget: Widget | None = None,
        **extra: Any,
    ) -> _PropertyRow:
        """Add a typed property row under the current section (or root)."""
        use_tr = self.auto_translate if auto_translate is None else bool(auto_translate)
        self._values[key] = value

        if editor_widget is not None:
            editor = editor_widget
            setter = lambda _v: None
        else:
            factory = PropertyEditorRegistry.get(kind)
            ctx = EditorContext(
                key=key,
                kind=kind,
                value=value,
                theme=self._style_theme,
                auto_translate=use_tr,
                options=list(options) if options else [],
                min_val=min_val,
                max_val=max_val,
                step=step,
                extra=extra,
                on_change=lambda new_val, k=key: self._emit_change(k, new_val),
                get_current_value=lambda k=key: self._values.get(k),
            )
            editor, setter = factory(ctx)

        self._setters[key] = setter
        row = _PropertyRow(
            owner_grid=self,
            name=label,
            editor=editor,
            auto_translate=use_tr,
            split_ratio=self.split_ratio,
        )
        self._rows[key] = row
        self._rows[key] = row
        self._last_row_in_section = row

        target = self._current_body if self._current_body is not None else self
        target.add_widget(row)
        return row

    def get_value(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def set_value(self, key: str, value: Any) -> None:
        self._values[key] = value
        setter = self._setters.get(key)
        if callable(setter):
            setter(value)

    def clear_properties(self) -> None:
        self.clear_widgets()
        self._rows.clear()
        self._values.clear()
        self._setters.clear()
        self._sections.clear()
        self._current_body = None

    def _emit_change(self, key: str, new_val: Any) -> None:
        if self._values.get(key) == new_val:
            return
        self._values[key] = new_val
        if callable(self.value_changed):
            self.value_changed(key, new_val)

    # ------------------------------------------------------------------ #
    #  Accordion Collapse
    # ------------------------------------------------------------------ #

    def _on_section_collapse(self, section: StyledSection, collapsed: bool) -> None:
        body = getattr(section, '_body', None)
        if body is None:
            return
        Animation.cancel_all(body)
        body._locked = True
        target_h = 0 if collapsed else body.minimum_height
        target_op = 0.0 if collapsed else 1.0
        anim = Animation(height=target_h, opacity=target_op, duration=0.18, t='out_cubic')
        if not collapsed:
            anim.bind(on_complete=lambda *_a: setattr(body, '_locked', False))
        anim.start(body)


Factory.register('StyledPropertyEditor', cls=StyledPropertyEditor)

