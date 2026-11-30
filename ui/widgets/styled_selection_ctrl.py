# ui/widgets/styled_selection_controls.py
"""
StyledCheckBox & StyledRadioButton — Material 3 selection controls built on
StyledWidgetMixin, AutoSizeMixin, and StyledIcon (MDI glyphs + optional text).
"""
from __future__ import annotations

import weakref

from kivy.factory import Factory
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    StringProperty,
    VariableListProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from ..mixins.auto_size_mixin import AutoSizeMixin
from ..mixins.styled_widget_mixin import StyledWidgetMixin
from .styled_icon import StyledIcon


class _BaseSelectionControl(ButtonBehavior, StyledWidgetMixin, BoxLayout):
    """Shared base for StyledCheckBox and StyledRadioButton."""

    checked = BooleanProperty(False)
    text = StringProperty('')
    color = ColorProperty([0, 0, 0, 1])
    font_size = NumericProperty(0)
    icon_size = NumericProperty(0)
    spacing = NumericProperty(0)
    padding = VariableListProperty([0, 0, 0, 0])

    # MDI glyph names for unchecked / checked states
    icon_unchecked: str = 'checkbox-blank-outline'
    icon_checked: str = 'checkbox-marked'

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('auto_size', True)
        kwargs.setdefault('track_hover', True)
        kwargs.setdefault('allow_ripple', False)
        kwargs.setdefault('icon_size', dp(24))
        kwargs.setdefault('font_size', sp(15))
        kwargs.setdefault('spacing', dp(8))
        kwargs.setdefault('padding', [dp(4), dp(4), dp(8), dp(4)])

        self._icon_widget: StyledIcon | None = None
        self._label: Label | None = None

        super().__init__(**kwargs)

        self._build_children()
        self._bind_content()
        self.activate_auto_size()
        self._init_style(theme, explicit)

        self.bind(
            checked=self._sync_visuals,
            text=self._on_text_changed,
            icon_size=self._on_icon_size_changed,
            font_size=self._on_font_size_changed,
            color=self._sync_visuals,
            disabled=self._sync_visuals,
            hover=self._sync_visuals,
        )

        self._sync_visuals()

    def _build_children(self) -> None:
        self._icon_widget = StyledIcon(
            asset=self.icon_checked if self.checked else self.icon_unchecked,
            icon_size=self.icon_size,
            size_hint=(None, None),
            pos_hint={'center_y': 0.5},
        )
        self.add_widget(self._icon_widget)

        self._label = Label(
            text=self.text,
            font_size=self.font_size,
            halign='left',
            valign='middle',
            size_hint=(None, None),
            pos_hint={'center_y': 0.5},
        )
        self._label.bind(texture_size=self._on_label_texture)
        if self.text:
            self.add_widget(self._label)

    def _resolve_control_color(self) -> tuple[float, float, float, float]:
        palette = self._palette()
        if self._is_disabled():
            base = palette.get('on_surface', self.color)
            return (base[0], base[1], base[2], 0.38)
        if self.checked:
            return tuple(palette.get('primary', self.color))
        return tuple(palette.get('on_surface_variant', self.color))

    def _resolve_label_color(self) -> tuple[float, float, float, float]:
        palette = self._palette()
        if self._is_disabled():
            base = palette.get('on_surface', self.color)
            return (base[0], base[1], base[2], 0.38)
        return tuple(palette.get('on_surface', self.color))

    def _sync_visuals(self, *a) -> None:
        if self._icon_widget is not None:
            self._icon_widget.asset = (
                self.icon_checked if self.checked else self.icon_unchecked
            )
            self._icon_widget.icon_color = self._resolve_control_color()
        if self._label is not None:
            self._label.color = self._resolve_label_color()

    def _apply_content_color(self) -> None:
        self._sync_visuals()

    def _on_text_changed(self, instance, value: str) -> None:
        if self._label is None:
            return
        self._label.text = value
        if value and self._label.parent is None:
            self.add_widget(self._label)
        elif not value and self._label.parent is not None:
            self.remove_widget(self._label)

    def _on_label_texture(self, instance, texture_size) -> None:
        instance.size = texture_size

    def _on_icon_size_changed(self, instance, value: float) -> None:
        if self._icon_widget is not None:
            self._icon_widget.icon_size = value
            self._icon_widget.size = (value, value)

    def _on_font_size_changed(self, instance, value: float) -> None:
        if self._label is not None and value > 0:
            self._label.font_size = value
            self._label.texture_update()

    # --- AutoSizeMixin contract ---

    def _measure_content(self):
        l, t, r, b = self.padding
        iw = self.icon_size
        ih = self.icon_size
        if self.text and self._label is not None:
            tw, th = self._label.texture_size
            w = l + iw + self.spacing + tw + r
            h = t + max(ih, th) + b
        else:
            w = l + iw + r
            h = t + ih + b
        return (w, h)

    def _subscribe_content(self):
        self.bind(
            padding=self._update_size,
            spacing=self._update_size,
            icon_size=self._update_size,
        )
        if self._label is not None:
            self._label.bind(texture_size=self._update_size)

    def _unsubscribe_content(self):
        self.unbind(
            padding=self._update_size,
            spacing=self._update_size,
            icon_size=self._update_size,
        )
        if self._label is not None:
            self._label.unbind(texture_size=self._update_size)



class StyledCheckBox(_BaseSelectionControl):
    """Material 3 CheckBox with optional clickable label."""

    icon_unchecked = 'checkbox-blank-outline'
    icon_checked = 'checkbox-marked'

    def on_release(self):
        self.checked = not self.checked


class StyledRadioButton(_BaseSelectionControl):
    """Material 3 RadioButton with mutual-exclusion `group` support."""

    group = StringProperty('')

    icon_unchecked = 'radiobox-blank'
    icon_checked = 'radiobox-marked'

    _groups: dict[str, list[weakref.ref]] = {}

    def __init__(self, theme=None, **kwargs):
        super().__init__(theme=theme, **kwargs)
        self._register_in_group(self.group)
        self.bind(group=self._on_group_changed)
        if self.checked and self.group:
            self._uncheck_siblings()

    def _register_in_group(self, group_name: str) -> None:
        if not group_name:
            return
        bucket = self._groups.setdefault(group_name, [])
        # Очищаем мёртвые ссылки и проверяем дубликаты
        alive = [ref for ref in bucket if ref() is not None]
        if not any(ref() is self for ref in alive):
            alive.append(weakref.ref(self))
        self._groups[group_name] = alive

    def _unregister_from_group(self, group_name: str) -> None:
        if not group_name or group_name not in self._groups:
            return
        self._groups[group_name] = [
            ref for ref in self._groups[group_name]
            if ref() is not None and ref() is not self
        ]

    def _on_group_changed(self, instance, new_group: str) -> None:
        # Перерегистрируем при смене имени группы
        for gname in list(self._groups.keys()):
            self._unregister_from_group(gname)
        self._register_in_group(new_group)
        if self.checked and new_group:
            self._uncheck_siblings()

    def _uncheck_siblings(self) -> None:
        if not self.group or self.group not in self._groups:
            return
        for ref in list(self._groups[self.group]):
            peer = ref()
            if peer is not None and peer is not self and peer.checked:
                peer.checked = False

    def on_checked(self, instance, value: bool) -> None:
        if value and self.group:
            self._uncheck_siblings()

    def on_release(self):
        # В радиогруппе повторный клик по активному пункту не снимает выбор
        if self.group:
            if not self.checked:
                self.checked = True
        else:
            self.checked = not self.checked


Factory.register('StyledCheckBox', cls=StyledCheckBox)
Factory.register('StyledRadioButton', cls=StyledRadioButton)
