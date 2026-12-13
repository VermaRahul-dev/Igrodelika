"""
StyleRegistry: load / save / cache / shared / extends-from-file.

Требует ui/style_registry.py. Модуль целиком скипается, если его нет
(на случай отката). После реализации — все тесты идут.
"""
from __future__ import annotations

import json

import pytest

from ui_kit.assets.style import Style

style_registry = pytest.importorskip(
    'ui.style_registry',
    reason='ui/style_registry.py ещё не создан',
)
StyleRegistry = style_registry.StyleRegistry


# ===================================================================== #
#  1. from_file — все поддерживаемые расширения
# ===================================================================== #

def test_from_file_json(tmp_styles_dir):
    p = tmp_styles_dir / 'demo.json'
    p.write_text(json.dumps({
        'my-btn': {'extends': 'button', 'background_color': 'secondary'},
    }), encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    names = reg.from_file(p)
    assert names == ['my-btn']
    assert Style.has('my-btn')
    assert Style.get('my-btn')['extends'] == 'button'


def test_from_file_style(tmp_styles_dir):
    p = tmp_styles_dir / 'demo.style'
    p.write_text(
        'my-panel:\n'
        '    background_color: surface\n'
        "    padding: ['md', 'md', 'md', 'md']\n",
        encoding='utf-8',
    )
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    names = reg.from_file(p)
    assert names == ['my-panel']
    assert Style.has('my-panel')
    assert Style.get('my-panel')['padding'] == ['md', 'md', 'md', 'md']


def test_from_file_txt(tmp_styles_dir):
    p = tmp_styles_dir / 'demo.txt'
    p.write_text('t-style:\n    color: primary\n', encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    names = reg.from_file(p)
    assert 't-style' in names
    assert Style.has('t-style')


def test_from_file_theme(tmp_styles_dir):
    """`.theme` — алиас .txt, работает для стилей технически."""
    p = tmp_styles_dir / 'demo.theme'
    p.write_text('th-style:\n    color: secondary\n', encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    names = reg.from_file(p)
    assert 'th-style' in names


def test_from_file_multiple_styles_one_file(tmp_styles_dir):
    p = tmp_styles_dir / 'bundle.style'
    p.write_text(
        'a-style:\n    color: primary\n'
        'b-style:\n    color: secondary\n',
        encoding='utf-8',
    )
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    names = reg.from_file(p)
    assert set(names) == {'a-style', 'b-style'}
    assert Style.has('a-style') and Style.has('b-style')


def test_from_file_rejects_non_dict_file(tmp_styles_dir):
    p = tmp_styles_dir / 'bad.json'
    p.write_text(json.dumps([1, 2, 3]), encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    with pytest.raises(ValueError, match='must parse to a dict'):
        reg.from_file(p)


def test_from_file_rejects_non_dict_rules(tmp_styles_dir):
    p = tmp_styles_dir / 'bad.json'
    p.write_text(json.dumps({'x': 'not-a-dict'}), encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    with pytest.raises(ValueError, match="'x' in"):
        reg.from_file(p)


# ===================================================================== #
#  2. from_dir
# ===================================================================== #

def test_from_dir_loads_all_supported_ext(tmp_styles_dir):
    (tmp_styles_dir / 'a.json').write_text(
        json.dumps({'a-style': {'color': 'primary'}}), encoding='utf-8')
    (tmp_styles_dir / 'b.style').write_text(
        'b-style:\n    color: secondary\n', encoding='utf-8')
    (tmp_styles_dir / 'c.txt').write_text(
        'c-style:\n    color: error\n', encoding='utf-8')
    (tmp_styles_dir / 'd.theme').write_text(
        'd-style:\n    color: on_surface\n', encoding='utf-8')
    (tmp_styles_dir / 'ignore.md').write_text('not a style', encoding='utf-8')

    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    loaded = reg.from_dir(tmp_styles_dir)
    assert {'a-style', 'b-style', 'c-style', 'd-style'} <= set(loaded)
    assert 'ignore.md' not in loaded


def test_from_dir_skips_malformed(tmp_styles_dir):
    (tmp_styles_dir / 'good.style').write_text(
        'good-style:\n    color: primary\n', encoding='utf-8')
    (tmp_styles_dir / 'bad.json').write_text('{ broken', encoding='utf-8')

    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    loaded = reg.from_dir(tmp_styles_dir)
    assert 'good-style' in loaded
    assert 'bad-style' not in loaded  # ключ не появился


def test_from_dir_nonexistent_returns_empty(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir / 'no-such'])
    assert reg.from_dir(tmp_styles_dir / 'no-such') == {}


# ===================================================================== #
#  3. get / invalidate / reload
# ===================================================================== #

def test_get_returns_raw_rules(tmp_styles_dir):
    p = tmp_styles_dir / 'x.style'
    p.write_text(
        "raw-style:\n    color: primary\n    padding: ['md', 'sm', 'md', 'sm']\n",
        encoding='utf-8',
    )
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg.from_file(p)
    raw = reg.get('raw-style')
    # get возвращает сырое, не резолвленное:
    assert raw['color'] == 'primary'          # строка, не tuple
    assert raw['padding'] == ['md', 'sm', 'md', 'sm']


def test_get_missing_returns_empty(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    assert reg.get('__no_such__') == {}


def test_invalidate_clears_cache(tmp_styles_dir):
    p = tmp_styles_dir / 'x.style'
    p.write_text('a-style:\n    color: primary\n', encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg.from_file(p)
    assert 'a-style' in reg._cache
    reg.invalidate('a-style')
    assert 'a-style' not in reg._cache


def test_invalidate_all(tmp_styles_dir):
    p = tmp_styles_dir / 'x.style'
    p.write_text('a-style:\n    color: primary\n', encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg.from_file(p)
    reg.invalidate()
    assert reg._cache == {}


def test_reload_rereads_file(tmp_styles_dir):
    p = tmp_styles_dir / 'x.style'
    p.write_text('a-style:\n    color: primary\n', encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg.from_file(p)
    # Меняем файл на диске
    p.write_text('a-style:\n    color: secondary\n', encoding='utf-8')
    reg.reload('a-style')
    assert Style.get('a-style')['color'] == 'secondary'


# ===================================================================== #
#  4. save / save_many
# ===================================================================== #

def test_save_default_fmt_style(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    path = reg.save('danger-button', {
        'extends': 'button',
        'background_color': 'error',
    })
    assert path.suffix == '.style'
    assert path.is_file()
    assert Style.has('danger-button')


def test_save_json(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    path = reg.save('j-style', {'color': 'primary'}, fmt='json')
    assert path.suffix == '.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data == {'j-style': {'color': 'primary'}}


@pytest.mark.parametrize('fmt', ['style', 'txt', 'theme'])
def test_save_text_formats_roundtrip(tmp_styles_dir, fmt):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    rules = {
        'extends': 'button',
        'background_color': 'error',
        'padding': ['lg', 'sm', 'lg', 'sm'],
    }
    path = reg.save('x-style', rules, fmt=fmt)
    assert path.suffix == f'.{fmt}'
    # Сбросим кэш и перечитаем как новый реестр
    reg2 = StyleRegistry(search_paths=[tmp_styles_dir])
    reg2.from_file(path)
    assert Style.get('x-style') == rules


def test_save_invalidates_cache(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg._cache['x'] = {'color': 'old'}
    reg.save('x', {'color': 'new'})
    assert 'x' not in reg._cache


def test_save_rejects_non_dict_rules(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    with pytest.raises(ValueError):
        reg.save('bad', 'not-a-dict')


def test_save_rejects_unknown_fmt(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    with pytest.raises(ValueError, match='Unsupported save format'):
        reg.save('x', {'color': 'primary'}, fmt='yaml')


def test_save_no_search_paths_raises():
    reg = StyleRegistry(search_paths=[])
    with pytest.raises(ValueError, match='No search paths'):
        reg.save('x', {'color': 'primary'})


def test_save_explicit_path(tmp_path):
    reg = StyleRegistry(search_paths=[])
    path = reg.save('x', {'color': 'primary'}, path=tmp_path / 'custom.style')
    assert path == tmp_path / 'custom.style'
    assert path.is_file()


def test_save_many(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    data = {
        'a-style': {'color': 'primary'},
        'b-style': {'color': 'secondary'},
    }
    path = reg.save_many(data, tmp_styles_dir / 'bundle.style')
    assert path.is_file()
    assert 'a-style' not in reg._cache
    assert 'b-style' not in reg._cache
    # Перечитываем
    reg2 = StyleRegistry(search_paths=[tmp_styles_dir])
    loaded = reg2.from_dir(tmp_styles_dir)
    assert {'a-style', 'b-style'} <= set(loaded)


def test_save_many_rejects_non_dict(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    with pytest.raises(ValueError):
        reg.save_many('not-a-dict', tmp_styles_dir / 'x.style')
    with pytest.raises(ValueError):
        reg.save_many({'bad': 'not-a-dict'}, tmp_styles_dir / 'x.style')


# ===================================================================== #
#  5. list_available
# ===================================================================== #

def test_list_available(tmp_styles_dir):
    (tmp_styles_dir / 'a.style').write_text(
        'a-one:\n    color: primary\na-two:\n    color: secondary\n',
        encoding='utf-8',
    )
    (tmp_styles_dir / 'b.json').write_text(
        json.dumps({'b-one': {'color': 'error'}}), encoding='utf-8')
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    names = reg.list_available()
    assert {'a-one', 'a-two', 'b-one'} <= set(names)


def test_list_available_empty_dir(tmp_styles_dir):
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    assert reg.list_available() == []


# ===================================================================== #
#  6. shared
# ===================================================================== #

def test_shared_initialized():
    import ui_kit
    assert getattr(ui_kit, 'StyleRegistry', None) is not None
    assert ui_kit.StyleRegistry.shared is not None
    assert ui_kit.StyleRegistry.shared is ui_kit.StyleRegistry.shared


def test_shared_loads_from_resources_styles():
    """resources/styles/ подхватывается при старте (если папка есть)."""
    import ui_kit
    reg = ui_kit.StyleRegistry.shared
    # example.style / example.theme должен быть в resources/styles/
    # (если вы его создали) — но тест не зависит от содержимого папки.
    # Проверяем только, что search_paths включает resources/styles.
    from pathlib import Path
    assert Path('resources/styles') in reg.search_paths


# ===================================================================== #
#  7. Интеграция: extends из файла + resolve
# ===================================================================== #

def test_extends_from_file_via_resolve(tmp_styles_dir, theme):
    p = tmp_styles_dir / 'x.style'
    p.write_text(
        'base-style:\n'
        '    color: primary\n'
        "    padding: ['md', 'md', 'md', 'md']\n"
        'child-style:\n'
        '    extends: base-style\n'
        '    color: secondary\n',
        encoding='utf-8',
    )
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg.from_file(p)

    r = Style.resolve('child-style', theme=theme)
    assert 'extends' not in r
    assert isinstance(r['color'], tuple)          # secondary резолвнут
    assert r['padding'] == [16, 16, 16, 16]       # унаследован и резолвнут


def test_dotted_style_from_file(tmp_styles_dir, theme):
    """button.danger через точку: base button + overrides."""
    p = tmp_styles_dir / 'x.style'
    p.write_text(
        'button.danger:\n'
        '    extends: button\n'
        '    background_color: error\n'
        '    color: on_error\n',
        encoding='utf-8',
    )
    reg = StyleRegistry(search_paths=[tmp_styles_dir])
    reg.from_file(p)

    r = Style.resolve('button.danger', theme=theme)
    assert 'extends' not in r
    assert isinstance(r['background_color'], tuple)
    # padding унаследован от builtin button и резолвнут
    assert r['padding'] == [16, 8, 16, 8]