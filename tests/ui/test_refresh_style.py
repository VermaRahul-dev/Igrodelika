"""UI.refresh_style: точечный refresh виджетов по значению style."""
from __future__ import annotations

import pytest

from ui_kit import UI
from ui_kit.assets import widget_tracker


class _FakeWidget:
    """Минимальный двойник StyledWidgetMixin для проверки логики tracking."""
    def __init__(self, style):
        self.style = style
        self.refreshed = 0
        self.last_force = None
        self._style_theme = object()   # не None, чтобы refresh не падал

    def refresh(self, theme=None, force=False):
        self.refreshed += 1
        self.last_force = force
        return theme


@pytest.fixture
def cleanup_tracking():
    """Снимает фейковые виджеты после теста."""
    created = []
    def reg(w):
        widget_tracker.register(w)
        created.append(w)
        return w
    try:
        yield reg
    finally:
        for w in created:
            widget_tracker.unregister(w)


def test_refresh_style_only_matching(cleanup_tracking):
    w1 = cleanup_tracking(_FakeWidget('button'))
    w2 = cleanup_tracking(_FakeWidget('label'))
    w3 = cleanup_tracking(_FakeWidget('button'))

    count = UI.refresh_style('button')

    assert count == 2
    assert w1.refreshed == 1 and w1.last_force is True
    assert w2.refreshed == 0
    assert w3.refreshed == 1 and w3.last_force is True


def test_refresh_style_no_match(cleanup_tracking):
    w = cleanup_tracking(_FakeWidget('label'))
    count = UI.refresh_style('button')
    assert count == 0
    assert w.refreshed == 0


def test_refresh_style_empty_tracking():
    # ничего не зарегистрировано — не падает, возвращает 0
    assert UI.refresh_style('button') == 0


def test_refresh_style_force_false(cleanup_tracking):
    w = cleanup_tracking(_FakeWidget('button'))
    UI.refresh_style('button', force=False)
    assert w.refreshed == 1
    assert w.last_force is False


def test_refresh_style_skips_widgets_without_style(cleanup_tracking):
    """Объект без .style не должен ломать обход (защита getattr)."""
    class NoStyle:
        def refresh(self, *a, **kw):
            raise AssertionError('не должен вызываться')
    cleanup_tracking(NoStyle())
    # Не падает, не вызывает refresh у объекта без style
    assert UI.refresh_style('button') == 0