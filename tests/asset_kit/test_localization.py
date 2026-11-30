from __future__ import annotations

from pathlib import Path
from asset_kit.localization import LocalizationStore, _normalize_lang_code, get_plural_category
from asset_kit.path_resolver import AssetPathResolver


def test_normalize_lang_code():
    assert _normalize_lang_code('ru_RU.UTF-8') == 'ru'
    assert _normalize_lang_code('Russian_Russia') == 'ru'
    assert _normalize_lang_code('de-DE') == 'de'
    assert _normalize_lang_code('C') is None


def test_plural_categories_ru_and_en():
    assert get_plural_category(1, 'ru') == 'one'
    assert get_plural_category(21, 'ru') == 'one'
    assert get_plural_category(2, 'ru') == 'few'
    assert get_plural_category(4, 'ru') == 'few'
    assert get_plural_category(5, 'ru') == 'many'
    assert get_plural_category(11, 'ru') == 'many'

    assert get_plural_category(1, 'en') == 'one'
    assert get_plural_category(0, 'en') == 'many'
    assert get_plural_category(2, 'en') == 'many'


def test_bundle_loading_fallback_and_live_switch(tmp_path: Path):
    lang_dir = tmp_path / 'assets' / 'lang'
    (lang_dir / 'en').mkdir(parents=True)
    (lang_dir / 'ru').mkdir(parents=True)

    (lang_dir / 'en' / 'ui.json').write_text(
        '{"hello": "Hello, {name}!", "only_en": "Fallback text"}',
        encoding='utf-8',
    )
    (lang_dir / 'ru' / 'ui.json').write_text(
        '{"hello": "Привет, {name}!", "apples": {"one": "{count} яблоко", "few": "{count} яблока", "many": "{count} яблок"}}',
        encoding='utf-8',
    )

    resolver = AssetPathResolver(project_root=tmp_path, lang='ru')
    resolver.prepend_paths(tmp_path)
    store = LocalizationStore(resolver=resolver, lang='ru', fallback_lang='en', auto_detect=False)
    store.load('ui')

    # Активный язык + фолбэк недостающего ключа на en
    assert store.tr('hello', name='Иван') == 'Привет, Иван!'
    assert store.tr('only_en') == 'Fallback text'
    assert store.trn('apples', count=3) == '3 яблока'

    # Сохраняем ссылку на функцию, так как LocalizationStore использует weakref
    notified_langs: list[str | None] = []

    def on_lang(new_lang: str | None) -> None:
        notified_langs.append(new_lang)

    store.subscribe(on_lang)

    store.lang = 'en'
    assert notified_langs == ['en']
    assert store.tr('hello', name='Ivan') == 'Hello, Ivan!'