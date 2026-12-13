"""Style + loader + extends. Без StyleRegistry — он в отдельном файле."""
from __future__ import annotations

import json

import pytest

from ui_kit.assets.style import Style
from ui_kit.loader import load_asset_file, save_asset_file


# --- 1. Style builtin + базовый API ---------------------------------- #

def test_builtin_button_exists():
    assert Style.has('button')


def test_resolve_builtin_button_resolves_palette(theme):
    r = Style.resolve('button', theme=theme)
    bg = r['background_color']
    assert isinstance(bg, tuple) and len(bg) == 4, f'bg={bg!r}'
    assert r['padding'] == [16, 8, 16, 8], f"padding={r['padding']!r}"


def test_load_from_dict_registers():
    Style.load_from_dict({
        '__loaded__': {'color': 'primary', 'padding': ['md', 'sm', 'md', 'sm']},
    })
    assert Style.has('__loaded__')


def test_resolve_loaded_resolves_palette(theme):
    Style.load_from_dict({
        '__loaded__': {'color': 'primary', 'padding': ['md', 'sm', 'md', 'sm']},
    })
    r = Style.resolve('__loaded__', theme=theme)
    assert isinstance(r['color'], tuple)
    assert r['padding'] == [16, 8, 16, 8]


def test_resolve_missing_returns_empty(theme):
    assert Style.resolve('__no_such_style__', theme=theme) == {}


def test_load_from_dict_rejects_non_dict():
    with pytest.raises(ValueError):
        Style.load_from_dict({'__bad__': 'not-a-dict'})


# --- 2. extends — цель задачи, xfail до реализации ------------------- #
def test_extends_merges_and_drops_key(theme):
    Style.load_from_dict({
        '__base__':  {'color': 'primary', 'padding': ['md', 'md', 'md', 'md']},
        '__child__': {'extends': '__base__', 'color': 'secondary'},
    })
    r = Style.resolve('__child__', theme=theme)
    assert 'extends' not in r
    assert isinstance(r['color'], tuple)
    assert r['padding'] == [16, 16, 16, 16]

def test_extends_cycle_raises(theme):
    Style.load_from_dict({
        '__a__': {'extends': '__b__', 'color': 'primary'},
        '__b__': {'extends': '__a__', 'color': 'secondary'},
    })
    with pytest.raises(ValueError, match='[Cc]ircular|cycle'):
        Style.resolve('__a__', theme=theme)

def test_extends_unknown_parent_raises(theme):
    Style.load_from_dict({
        '__c__': {'extends': '__no_such_parent__', 'color': 'primary'},
    })
    with pytest.raises((ValueError, KeyError)):
        Style.resolve('__c__', theme=theme)


# --- 3. .txt / .theme парсер ------------------------------------------ #
def test_txt_list_with_quotes(tmp_styles_dir):
    p = tmp_styles_dir / 'x.theme'
    p.write_text("s:\n    padding: ['lg', 'sm', 'lg', 'sm']\n", encoding='utf-8')
    data = load_asset_file(p)
    assert data['s']['padding'] == ['lg', 'sm', 'lg', 'sm']

@pytest.mark.xfail(
    strict=False,
    reason='.txt: строки в списках без кавычек не парсятся в list '
           '(формат требует кавычек, см. StyleRegistry docstring)',
)
def test_txt_list_without_quotes(tmp_styles_dir):
    """Диагностический: покажет фактическое поведение [lg, sm] без кавычек."""
    p = tmp_styles_dir / 'x.theme'
    p.write_text('s:\n    padding: [lg, sm, lg, sm]\n', encoding='utf-8')
    data = load_asset_file(p)
    pad = data['s']['padding']
    assert isinstance(pad, list), (
        f'padding={pad!r} (type={type(pad).__name__}) — '
        f'в .txt строки в списках нужны в кавычках'
    )


def test_json_list(tmp_styles_dir):
    p = tmp_styles_dir / 'x.json'
    p.write_text(json.dumps({'s': {'padding': ['lg', 'sm', 'lg', 'sm']}}),
                 encoding='utf-8')
    data = load_asset_file(p)
    assert data['s']['padding'] == ['lg', 'sm', 'lg', 'sm']


@pytest.mark.parametrize('fmt,filename', [
    ('json', 'x.json'),
    ('txt',  'x.theme'),
])
def test_roundtrip_save_load(tmp_styles_dir, fmt, filename):
    original = {
        's': {
            'background_color': 'primary',
            'padding': ['md', 'sm', 'md', 'sm'],
            'border_radius': ['sm', 'sm', 'sm', 'sm'],
            'font_size': 16,
            'bold': False,
            'elevation': 0,
        }
    }
    p = tmp_styles_dir / filename
    save_asset_file(original, p)
    loaded = load_asset_file(p)
    assert loaded == original, f'loaded={loaded!r}'