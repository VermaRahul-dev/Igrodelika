from __future__ import annotations

from kivy.properties import BooleanProperty, DictProperty, NumericProperty

from asset_kit.manager.asset_manager import AssetManager

class LocalizationMixin:
    """
    Zero-config declarative auto-translation for `text` and `hint_text`.

    - Pass translation keys directly to `text` / `hint_text`.
    - Set `auto_translate=False` for dynamic data from DB/API.
    - Use `tr_args` and `tr_count` for formatting and pluralization.
    - For `TextInput`-based widgets, only `hint_text` is auto-translated.
    """

    auto_translate = BooleanProperty(True)
    tr_args = DictProperty({})
    tr_count = NumericProperty(None, allownone=True)

    _raw_text: str | None = None
    _raw_hint_text: str | None = None
    _applying_tr: bool = False
    _tr_dirty: bool = False
    _l10n_subscribed: bool = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        has_text = self._should_translate_text()
        has_hint = hasattr(self, 'hint_text')
        has_hook = callable(getattr(self, 'retranslate_ui', None))

        if not (has_text or has_hint or has_hook):
            return

        if has_text:
            self._raw_text = self.text or ''
            self.bind(text=self._on_external_text_changed)

        if has_hint:
            self._raw_hint_text = self.hint_text or ''
            self.bind(hint_text=self._on_external_hint_changed)

        self.bind(
            auto_translate=self._on_l10n_config_changed,
            tr_args=self._on_l10n_config_changed,
            tr_count=self._on_l10n_config_changed,
        )

        if self._needs_l10n():
            self._ensure_l10n_subscribed()
            self._update_translation(force=True)

    # ------------------------------------------------------------------ #
    #  Internal state & subscription helpers
    # ------------------------------------------------------------------ #

    def _should_translate_text(self) -> bool:
        return hasattr(self, 'text') and not hasattr(self, 'insert_text')

    def _needs_l10n(self) -> bool:
        if not self.auto_translate:
            return callable(getattr(self, 'retranslate_ui', None))
        return bool(
            (self._should_translate_text() and self._raw_text and self._raw_text.strip())
            or (hasattr(self, 'hint_text') and self._raw_hint_text and self._raw_hint_text.strip())
            or callable(getattr(self, 'retranslate_ui', None))
        )

    def _ensure_l10n_subscribed(self) -> None:
        if self._l10n_subscribed:
            return
        store = AssetManager.default().l10n
        store.subscribe(self)
        self._l10n_subscribed = True

    def _ensure_l10n_unsubscribed(self) -> None:
        if not self._l10n_subscribed:
            return
        AssetManager.default().l10n.unsubscribe(self)
        self._l10n_subscribed = False

    # ------------------------------------------------------------------ #
    #  Property observers & store contract
    # ------------------------------------------------------------------ #

    def on_locale_changed(self, _lang: str | None = None) -> None:
        """Observer hook called by `LocalizationStore` when active language changes."""
        self._update_translation()

    def _on_external_text_changed(self, _instance, value: str) -> None:
        if self._applying_tr:
            return
        self._raw_text = value or ''
        if self._needs_l10n():
            self._ensure_l10n_subscribed()
            self._update_translation(force=True)
        else:
            self._tr_dirty = False

    def _on_external_hint_changed(self, _instance, value: str) -> None:
        if self._applying_tr:
            return
        self._raw_hint_text = value or ''
        if self._needs_l10n():
            self._ensure_l10n_subscribed()
            self._update_translation(force=True)
        else:
            self._tr_dirty = False

    def _on_l10n_config_changed(self, *_args) -> None:
        if not self.auto_translate:
            self._tr_dirty = False
            self._apply_raw_values()
            if not callable(getattr(self, 'retranslate_ui', None)):
                self._ensure_l10n_unsubscribed()
            return

        if self._needs_l10n():
            self._ensure_l10n_subscribed()
            self._update_translation(force=True)
        else:
            self._tr_dirty = False

    def on_parent(self, instance, parent) -> None:
        try:
            if parent is not None:
                if self._needs_l10n():
                    self._ensure_l10n_subscribed()
                if self._tr_dirty:
                    self._update_translation(force=True)
        finally:
            super_on_parent = getattr(super(), 'on_parent', None)
            if callable(super_on_parent):
                super_on_parent(instance, parent)

    def on_opacity(self, instance, value: float) -> None:
        try:
            if value > 0 and self._tr_dirty:
                self._update_translation(force=True)
        finally:
            super_on_opacity = getattr(super(), 'on_opacity', None)
            if callable(super_on_opacity):
                super_on_opacity(instance, value)

    # ------------------------------------------------------------------ #
    #  Translation & Geometry Refresh
    # ------------------------------------------------------------------ #

    def _apply_raw_values(self) -> None:
        self._applying_tr = True
        try:
            if self._should_translate_text() and self._raw_text is not None and self.text != self._raw_text:
                self.text = self._raw_text
            if hasattr(self, 'hint_text') and self._raw_hint_text is not None and self.hint_text != self._raw_hint_text:
                self.hint_text = self._raw_hint_text
        finally:
            self._applying_tr = False

    def _resolve_string(self, store, raw: str, args: dict) -> str:
        if not store.has_translations:
            return self._format_fallback(raw, args)

        if self.tr_count is not None:
            return store.trn(raw, self.tr_count, default=raw, **args)
        return store.tr(raw, default=raw, **args)

    def _format_fallback(self, raw: str, args: dict) -> str:
        if self.tr_count is None and not args:
            return raw
        fmt_args = {'count': self.tr_count, **args} if self.tr_count is not None else args
        try:
            return raw.format(**fmt_args)
        except (KeyError, ValueError):
            return raw

    def _update_translation(self, *_args, force: bool = False) -> None:
        hook = getattr(self, 'retranslate_ui', None)
        has_hook = callable(hook)

        if not self.auto_translate and not has_hook:
            self._tr_dirty = False
            return

        raw_text = (self._raw_text or '') if (self.auto_translate and self._should_translate_text()) else ''
        raw_hint = (self._raw_hint_text or '') if (self.auto_translate and hasattr(self, 'hint_text')) else ''

        if not raw_text and not raw_hint and not has_hook:
            self._tr_dirty = False
            return

        # Lazy deferral for off-screen or invisible widgets
        if not force and (self.get_root_window() is None or getattr(self, 'opacity', 1.0) <= 0):
            self._tr_dirty = True
            return

        store = AssetManager.default().l10n
        self._ensure_l10n_subscribed()
        self._tr_dirty = False
        args = dict(self.tr_args) if self.tr_args else {}
        text_changed = False

        self._applying_tr = True
        try:
            if raw_text:
                translated = self._resolve_string(store, raw_text, args)
                if self.text != translated:
                    self.text = translated
                    text_changed = True

            if raw_hint:
                translated_hint = self._resolve_string(store, raw_hint, args)
                if self.hint_text != translated_hint:
                    self.hint_text = translated_hint
                    text_changed = True
        finally:
            self._applying_tr = False

        if text_changed:
            self._refresh_widget_layout()

        if has_hook:
            hook()

    def _refresh_widget_layout(self) -> None:
        """Recalculate widget size and parent layout after translated text changes."""
        if hasattr(self, 'texture_update'):
            self.texture_update()
        inner_label = getattr(self, '_label', None)
        if inner_label is not None and hasattr(inner_label, 'texture_update'):
            inner_label.texture_update()
        update_size = getattr(self, '_update_size', None)
        if callable(update_size):
            update_size()
