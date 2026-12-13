"""
StyledPopup & StyledConfirmDialog — Material 3 modal dialogs built on StyledWidgetMixin.
"""
from __future__ import annotations

from typing import Callable

from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    ListProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.modalview import ModalView

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from ..widgets.layouts import StyledBoxLayout
from ..widgets.styled_button import StyledButton
from ..widgets.styled_label import StyledLabel


class StyledPopup(StyledWidgetMixin, ModalView):
    """Material 3 modal popup dialog with header, content area, and action buttons."""

    title = StringProperty('')
    content_widget = ObjectProperty(None, allownone=True)
    actions = ListProperty()
    overlay_color = ColorProperty((0.0, 0.0, 0.0, 0.45))
    show_close_button = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('auto_dismiss', False)
        kwargs.setdefault('background', '')
        kwargs.setdefault('background_color', (0, 0, 0, 0))
        kwargs.setdefault('border', (0, 0, 0, 0))
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('size_x', dp(420))
        kwargs.setdefault('size_y', 'auto')

        super().__init__(**kwargs)
        self.background_color = (0, 0, 0, 0)
        self._init_style(theme, explicit)
        palette = self._palette()
        surface = tuple(
            palette.get('surface')
            or palette.get('background', (0.96, 0.96, 0.98, 1.0))
        )
        outline = tuple(palette.get('outline_variant', (0.6, 0.6, 0.65, 0.5)))

        is_auto_y = (self.size_y == 'auto')
        self._card = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto' if is_auto_y else 'fill',
            padding=list((dp(20), dp(18), dp(20), dp(16))),
            spacing=dp(14),
            background_color=surface,
            border_color=outline,
            border_width=dp(1),
            border_radius=dp(16),
            elevation=3,
        )
        super().add_widget(self._card)
        self._card.bind(height=self._sync_modal_height)

        # Header
        self._header_box = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=dp(8),
        )
        self._title_lbl = StyledLabel(
            text=self.title,
            auto_translate=self.auto_translate,
            size_x='fill',
            size_y='auto',
            font_size='18sp',
            bold=True,
            halign='left',
            valign='middle',
        )
        self._header_box.add_widget(self._title_lbl)

        self._close_btn = StyledButton(
            text='',
            icon='close',
            icon_size='18dp',
            icon_gravity='center',
            style='icon-button',
            size_x=dp(32),
            size_y=dp(32),
            on_release=lambda *_: self.dismiss(),
        )
        if self.show_close_button:
            self._header_box.add_widget(self._close_btn)

        self._card.add_widget(self._header_box)
        self._sync_header_visibility()

        # Body container
        self._body_box = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto' if is_auto_y else 'fill',
        )
        self._card.add_widget(self._body_box)

        # Footer actions
        self._actions_box = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=dp(8),
        )
        self._card.add_widget(self._actions_box)

        self.bind(
            title=self._on_title_changed,
            auto_translate=self._on_auto_translate_changed,
            show_close_button=self._on_close_btn_changed,
            content_widget=self._on_content_widget_changed,
            actions=self._rebuild_actions,
            size_y=self._on_size_y_changed,
        )

        if self.content_widget is not None:
            self._body_box.add_widget(self.content_widget)
        self._rebuild_actions()
       
        self.background_color = (0, 0, 0, 0)

    def _sync_modal_height(self, _inst, card_h: float):
        if self.size_y == 'auto' and card_h > 0:
            self.height = card_h

    def _sync_header_visibility(self):
        has_header = bool(self.title) or self.show_close_button
        self._header_box.opacity = 1.0 if has_header else 0.0
        self._header_box.disabled = not has_header
        self._header_box.size_y = 'auto' if has_header else 0

    def _on_title_changed(self, _inst, value: str):
        self._title_lbl.text = value
        self._sync_header_visibility()

    def _on_auto_translate_changed(self, _inst, value: bool):
        self._title_lbl.auto_translate = value
        self._rebuild_actions()

    def _on_close_btn_changed(self, _inst, show: bool):
        if show and self._close_btn.parent is None:
            self._header_box.add_widget(self._close_btn)
        elif not show and self._close_btn.parent is not None:
            self._header_box.remove_widget(self._close_btn)
        self._sync_header_visibility()

    def _on_size_y_changed(self, _inst, val):
        mode = 'auto' if val == 'auto' else 'fill'
        self._card.size_y = mode
        self._body_box.size_y = mode

    def _on_content_widget_changed(self, _inst, widget):
        self._body_box.clear_widgets()
        if widget is not None:
            self._body_box.add_widget(widget)

    def set_content(self, widget):
        """Set or replace the central content widget of the popup."""
        self.content_widget = widget

    def _rebuild_actions(self, *_a):
        self._actions_box.clear_widgets()
        if not self.actions:
            self._actions_box.size_y = 0
            return

        self._actions_box.size_y = 'auto'
        spacer = StyledBoxLayout(style='', size_x='fill', size_y=dp(1))
        self._actions_box.add_widget(spacer)

        for act in self.actions:
            btn_text = str(act.get('text', 'OK'))
            btn_style = str(act.get('style', 'text-button'))
            btn_auto_tr = bool(act.get('auto_translate', self.auto_translate))
            cb = act.get('on_release')
            should_dismiss = bool(act.get('dismiss', True))

            def _make_handler(callback, close_after):
                def _handler(*_args):
                    if callable(callback):
                        callback(self)
                    if close_after:
                        self.dismiss()
                return _handler

            btn = StyledButton(
                text=btn_text,
                style=btn_style,
                auto_translate=btn_auto_tr,
                # size_hint=(None, None),
                # width=dp(108),
                # height=dp(36),
                # auto_size_x=True,
                size_x='auto',
                min_size_x = 108,
                size_y=36,
            )
            btn.bind(on_release=_make_handler(cb, should_dismiss))
            self._actions_box.add_widget(btn)

    def open(self, *largs, **kwargs):
        super().open(*largs, **kwargs)
        Window.bind(on_key_down=self._on_popup_key_down)
        return self

    def dismiss(self, *largs, **kwargs):
        Window.unbind(on_key_down=self._on_popup_key_down)
        return super().dismiss(*largs, **kwargs)

    def _on_popup_key_down(self, _window, key, *_args):
        if key == 27 and self.auto_dismiss:  # Esc
            self.dismiss()
            return True
        return False


class StyledConfirmDialog(StyledPopup):
    """Ready-to-use confirmation popup with message and Confirm / Cancel buttons."""

    @classmethod
    def show(
        cls,
        title: str,
        message: str,
        *,
        on_confirm: Callable[[], None] | None = None,
        on_cancel: Callable[[], None] | None = None,
        confirm_text: str = 'dialog.btn.confirm',
        cancel_text: str = 'dialog.btn.cancel',
        confirm_style: str = 'button',
        width: float = 400,
        auto_translate: bool = True,
        tr_args: dict | None = None,
    ) -> StyledConfirmDialog:
        msg_lbl = StyledLabel(
            text=message,
            auto_translate=auto_translate,
            tr_args=tr_args or {},
            size_x='fill',
            size_y='auto',
            font_size='14sp',
            halign='left',
            valign='top',
        )
        dlg = cls(
            title=title,
            auto_translate=auto_translate,
            size_x=dp(width),
            size_y='auto',
            content_widget=msg_lbl,
            actions=[
                {
                    'text': cancel_text,
                    'style': 'text-button',
                    'on_release': (lambda _p: on_cancel()) if callable(on_cancel) else None,
                },
                {
                    'text': confirm_text,
                    'style': confirm_style,
                    'on_release': (lambda _p: on_confirm()) if callable(on_confirm) else None,
                },
            ],
        )
        dlg.open()
        return dlg


Factory.register('StyledPopup', cls=StyledPopup)
Factory.register('StyledConfirmDialog', cls=StyledConfirmDialog)
