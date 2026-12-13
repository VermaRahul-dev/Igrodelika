from __future__ import annotations

import gc
import json
from pathlib import Path
import pytest
from kivy.core.window import Window
from ui_kit.assets import UIAssetManager
from ui_kit.widgets.styled_label import StyledLabel
from game_core.assets.asset_manager import AssetManager
from asset_kit.localization import (
    LocalizationStore,
    _,
    _n,
    get_plural_category,
)
from asset_kit.path_resolver import AssetPathResolver


@pytest.fixture
def l10n_env(tmp_path: Path):
    """Создаёт временную структуру папок для локализации и чистый AssetManager."""
    (tmp_path / 'assets' / 'lang' / 'en').mkdir(parents=True)
    (tmp_path / 'assets' / 'lang' / 'ru').mkdir(parents=True)

    resolver = AssetPathResolver(project_root=tmp_path)
    mgr = AssetManager(resolver=resolver, lang='ru', fallback_lang='en')
    return tmp_path, mgr


# ---------------------------------------------------------------------- #
#  1. Плюрализация (склонения числительных для RU и EN)
# ---------------------------------------------------------------------- #

@pytest.mark.parametrize('count, expected_cat', [
    (0, 'many'),
    (1, 'one'),
    (2, 'few'),
    (3, 'few'),
    (4, 'few'),
    (5, 'many'),
    (11, 'many'),
    (12, 'many'),
    (14, 'many'),
    (21, 'one'),
    (22, 'few'),
    (25, 'many'),
    (101, 'one'),
    (111, 'many'),
    (-2, 'few'),
])
def test_russian_plural_categories(count: int, expected_cat: str):
    assert get_plural_category(count, 'ru') == expected_cat
    assert get_plural_category(count, 'ru_RU') == expected_cat


def test_trn_formatting_and_global_helpers(l10n_env):
    root, mgr = l10n_env
    (root / 'assets' / 'lang' / 'ru' / 'game.json').write_text(
        json.dumps({
            'steps': {
                'one': 'Остался {count} шаг',
                'few': 'Осталось {count} шага',
                'many': 'Осталось {count} шагов',
            },
            'title': 'Сапёр',
        }, ensure_ascii=False),
        encoding='utf-8',
    )

    mgr.load_lang('game')

    assert _('title') == 'Сапёр'
    assert _n('steps', 1) == 'Остался 1 шаг'
    assert _n('steps', 3) == 'Осталось 3 шага'
    assert _n('steps', 11) == 'Осталось 11 шагов'
    assert _n('steps', 21) == 'Остался 21 шаг'


# ---------------------------------------------------------------------- #
#  2. Поключевой фолбэк (EN -> RU) и модульная выгрузка (unload_lang)
# ---------------------------------------------------------------------- #

def test_key_level_fallback_merges_base_and_active_lang(l10n_env):
    root, mgr = l10n_env
    # В английском (базовом) 3 ключа
    (root / 'assets' / 'lang' / 'en' / 'ui.json').write_text(
        json.dumps({
            'start': 'Start Game',
            'settings': 'Settings',
            'new_feature': 'Experimental Mode',
        }),
        encoding='utf-8',
    )
    # В русском переведены только 2 ключа (третий ещё не переведён)
    (root / 'assets' / 'lang' / 'ru' / 'ui.json').write_text(
        json.dumps({
            'start': 'Начать игру',
            'settings': 'Настройки',
        }, ensure_ascii=False),
        encoding='utf-8',
    )

    mgr.load_lang('ui')

    assert mgr.tr('start') == 'Начать игру'
    assert mgr.tr('settings') == 'Настройки'
    # Непереведённый ключ должен взяться из fallback_lang ('en'), а не вернуть сырой ключ!
    assert mgr.tr('new_feature') == 'Experimental Mode'


def test_unload_lang_removes_level_bundle_preserving_common(l10n_env):
    root, mgr = l10n_env
    (root / 'assets' / 'lang' / 'ru' / 'common.json').write_text(
        json.dumps({'ok': 'ОК'}, ensure_ascii=False), encoding='utf-8'
    )
    (root / 'assets' / 'lang' / 'ru' / 'level_1.json').write_text(
        json.dumps({'boss': 'Дракон'}, ensure_ascii=False), encoding='utf-8'
    )

    mgr.load_lang('common')
    mgr.load_lang('level_1')
    assert mgr.tr('ok') == 'ОК'
    assert mgr.tr('boss') == 'Дракон'

    # Выгружаем словарь уровня — общий словарь остаётся
    mgr.unload_lang('level_1')
    assert mgr.tr('ok') == 'ОК'
    assert mgr.tr('boss') == 'boss'


def test_load_lang_dir_loads_all_files_in_folder(l10n_env):
    root, mgr = l10n_env
    custom_dir = root / 'demo_widget' / 'locale'
    (custom_dir / 'ru').mkdir(parents=True)
    (custom_dir / 'en').mkdir(parents=True)

    (custom_dir / 'en' / 'part1.json').write_text(json.dumps({'a': 'A_en', 'only_en': 'EN'}), encoding='utf-8')
    (custom_dir / 'ru' / 'part1.json').write_text(json.dumps({'a': 'А_ру'}), encoding='utf-8')
    (custom_dir / 'ru' / 'part2.json').write_text(json.dumps({'b': 'Б_ру'}), encoding='utf-8')

    mgr.load_lang_dir(custom_dir)
    assert mgr.tr('a') == 'А_ру'
    assert mgr.tr('b') == 'Б_ру'
    assert mgr.tr('only_en') == 'EN'


# ---------------------------------------------------------------------- #
#  3. Наблюдатели (WeakSet) и автоматическая отписка при удалении
# ---------------------------------------------------------------------- #

def test_observers_notified_and_weakly_referenced(l10n_env):
    root, mgr = l10n_env
    (root / 'assets' / 'lang' / 'ru' / 'ui.json').write_text(
        json.dumps({'hello': 'Привет'}, ensure_ascii=False), encoding='utf-8'
    )
    (root / 'assets' / 'lang' / 'en' / 'ui.json').write_text(
        json.dumps({'hello': 'Hello'}), encoding='utf-8'
    )
    mgr.load_lang('ui')

    class DummyWidget:
        def __init__(self):
            self.text = _('hello')

        def _update_translation(self):
            self.text = _('hello')

    w1 = DummyWidget()
    w2 = DummyWidget()
    mgr.l10n.subscribe(w1)
    mgr.l10n.subscribe(w2)

    assert w1.text == 'Привет'
    assert len(mgr.l10n._widget_observers) == 2

    # Удаляем w2 из памяти — WeakSet должен сам очистить ссылку без утечки
    del w2
    gc.collect()
    assert len(mgr.l10n._widget_observers) == 1

    # Переключаем язык — живой виджет w1 обновляется автоматически
    mgr.lang = 'en'
    assert w1.text == 'Hello'



# ---------------------------------------------------------------------- #
#  4. Интеграция StyledWidgetMixin: автоперевод tr_key и ленивый _tr_dirty
# ---------------------------------------------------------------------- #

@pytest.fixture
def ui_l10n_env(tmp_path: Path):
    """Настраивает UIAssetManager.shared со словарями RU/EN для StyledWidgetMixin."""
    (tmp_path / 'assets' / 'lang' / 'en').mkdir(parents=True)
    (tmp_path / 'assets' / 'lang' / 'ru').mkdir(parents=True)

    (tmp_path / 'assets' / 'lang' / 'ru' / 'ui.json').write_text(
        json.dumps({
            'greeting': 'Привет, {name}!',
            'apples': {
                'one': '{count} яблоко',
                'few': '{count} яблока',
                'many': '{count} яблок',
            },
        }, ensure_ascii=False),
        encoding='utf-8',
    )
    (tmp_path / 'assets' / 'lang' / 'en' / 'ui.json').write_text(
        json.dumps({
            'greeting': 'Hello, {name}!',
            'apples': {
                'one': '{count} apple',
                'other': '{count} apples',
            },
        }),
        encoding='utf-8',
    )

    prev_shared = UIAssetManager.shared
    resolver = AssetPathResolver(project_root=tmp_path)
    mgr = UIAssetManager(resolver=resolver, lang='ru')
    UIAssetManager.shared = mgr
    mgr.load_lang('ui')

    yield mgr

    UIAssetManager.shared = prev_shared


def test_styled_widget_auto_translation_and_dynamic_args(ui_l10n_env):
    mgr = ui_l10n_env
    lbl = StyledLabel(tr_key='greeting', tr_args={'name': 'Игрок'})
    Window.add_widget(lbl)
    try:
        assert lbl.text == 'Привет, Игрок!'

        # Переключаем язык на лету — видимый виджет обновляется сразу
        mgr.lang = 'en'
        assert lbl.text == 'Hello, Игрок!'
        assert lbl._tr_dirty is False

        # Меняем аргументы и плюрализацию
        lbl.tr_args = {}
        lbl.tr_key = 'apples'
        lbl.tr_count = 5
        assert lbl.text == '5 apples'

        mgr.lang = 'ru'
        assert lbl.text == '5 яблок'
    finally:
        Window.remove_widget(lbl)


def test_styled_widget_lazy_translation_when_offscreen_or_hidden(ui_l10n_env):
    mgr = ui_l10n_env

    # 1. Виджет вне дерева окна (get_root_window() is None)
    detached_lbl = StyledLabel(tr_key='greeting', tr_args={'name': 'Hero'})
    assert detached_lbl.text == 'Привет, Hero!'

    # 2. Виджет в окне, но скрыт через opacity = 0
    hidden_lbl = StyledLabel(tr_key='greeting', tr_args={'name': 'Mage'}, opacity=0.0)
    Window.add_widget(hidden_lbl)

    try:
        # Меняем язык — оба виджета вне экрана, поэтому выставляют _tr_dirty без пересчёта текста
        mgr.lang = 'en'
        assert detached_lbl._tr_dirty is True
        assert detached_lbl.text == 'Привет, Hero!'

        assert hidden_lbl._tr_dirty is True
        assert hidden_lbl.text == 'Привет, Mage!'

        # Возвращаем detached_lbl в окно — перевод подтягивается автоматически
        Window.add_widget(detached_lbl)
        assert detached_lbl._tr_dirty is False
        assert detached_lbl.text == 'Hello, Hero!'

        # Делаем hidden_lbl видимым (opacity > 0) — перевод также подтягивается
        hidden_lbl.opacity = 1.0
        assert hidden_lbl._tr_dirty is False
        assert hidden_lbl.text == 'Hello, Mage!'
    finally:
        Window.remove_widget(detached_lbl)
        Window.remove_widget(hidden_lbl)
