from __future__ import annotations

from pathlib import Path
import pytest

from asset_kit.menu_parser import MenuParser
from asset_kit.screen_metrics import (
    ScreenMetrics,
    resolve_metric,
    resolve_metric_deep,
    resolve_relative_metric,
)


def test_screen_metrics_units_and_qualifiers():
    m = ScreenMetrics(width=1280, height=720, density=2.0, font_scale=2.0, dpi=192.0)
    ScreenMetrics.shared = m

    assert resolve_metric('10dp') == 20.0
    assert resolve_metric((14, 'sp')) == 28.0
    assert resolve_metric(8, default_unit='dp') == 16.0
    assert resolve_metric_deep(['5dp', (10, 'px')]) == [10.0, 10.0]
    assert resolve_relative_metric((25, '%'), base_size=400.0) == 100.0

    # min(1280, 720) / 2.0 = 360dp -> ('normal', 'xhdpi')
    assert m.detect_qualifiers() == ('normal', 'xhdpi')

    m_tablet = ScreenMetrics(width=1920, height=1200, density=1.5)
    assert m_tablet.detect_qualifiers() == ('xlarge', 'hdpi')


def test_menu_parser_nested_and_roundtrip(tmp_path: Path):
    nested = {
        'file': {
            'new_game': 'Новая игра',
            'separator': None,
            'export': {
                'text': 'Экспорт',
                'items': {'png': 'В PNG', 'json': 'В JSON'},
            },
        }
    }
    parsed = MenuParser.parse_data(nested)
    assert parsed[0] == {'kind': 'section', 'text': 'File'}
    assert parsed[1] == {'kind': 'action', 'text': 'Новая игра', 'value': 'new_game'}
    assert parsed[2] == {'kind': 'separator'}
    assert parsed[3]['has_submenu'] is True
    assert len(parsed[3]['submenu_data']) == 2

    # Round-trip save -> load
    menu_file = tmp_path / 'main.menu'
    MenuParser.save(parsed, menu_file)
    reloaded = MenuParser.load(menu_file)
    assert reloaded == parsed
