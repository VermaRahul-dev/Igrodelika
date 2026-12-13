from .styled_popup import StyledPopup
from ..widgets.styled_color_picker import StyledColorPicker
from kivy.metrics import dp


class StyledColorDialog(StyledPopup):
    """Modal dialog wrapping StyledColorPicker with localized OK/Cancel buttons."""

    def __init__(
        self,
        color=(0.4, 0.31, 0.64, 1.0),
        *,
        show_alpha: bool = True,
        title: str = 'color_dialog.title',
        on_select=None,
        on_cancel=None,
        on_color_change=None,      # NEW: живое обновление
        theme=None,
        **kwargs,
    ):
        self._picker = StyledColorPicker(
            theme=theme,
            color=list(color),
            show_alpha=show_alpha,
        )
        # Прокидываем живое изменение цвета наружу
        if callable(on_color_change):
            self._picker.color_change = on_color_change

        self._on_select_cb = on_select
        self._on_cancel_cb = on_cancel

        kwargs.setdefault('size_x', dp(360))
        super().__init__(
            theme=theme,
            title=title,
            content_widget=self._picker,
            actions=[
                {
                    'text': 'dialog.btn.cancel',
                    'style': 'text-button',
                    'auto_translate': True,
                    # ВАЖНО: сначала закрываем, потом коллбэк
                    'on_release': self._handle_cancel,
                },
                {
                    'text': 'dialog.btn.ok',
                    'style': 'filled-button',
                    'auto_translate': True,
                    'on_release': self._handle_ok,
                },
            ],
            **kwargs,
        )

    # --- handlers ---
    def _handle_cancel(self, *_args):
        try:
            if callable(self._on_cancel_cb):
                self._on_cancel_cb()
        finally:
            self._close_self()

    def _handle_ok(self, *_args):
        try:
            if callable(self._on_select_cb):
                self._on_select_cb(tuple(self._picker.color))
        finally:
            self._close_self()

    def _close_self(self):
        # Подстрой под API своего StyledPopup: dismiss() / close() / hide()
        for name in ('dismiss', 'close', 'hide'):
            fn = getattr(self, name, None)
            if callable(fn):
                fn()
                return

    @property
    def picker(self) -> StyledColorPicker:
        return self._picker