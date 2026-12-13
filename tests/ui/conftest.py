"""Общие фикстуры для тестов ui.style / ui.style_registry.

Лежит рядом с тестами (tests/ui/), виден только им. Если нужно
шарить между несколькими подпапками tests/ — перенесите в tests/conftest.py.

Импорты точечные (ui.theme, ui.style), но `import ui.theme` всё равно
исполняет ui/__init__.py (Python сначала грузит пакет целиком). Если
ui/__init__.py поднимает Kivy-окно — раскомментируйте блок os.environ
в самом верху (до любых импортов ui.*).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# --- 0. Headless-обвязка ДО импорта Kivy/ui -------------------------- #
# Раскомментируйте, если `import ui.theme` падает с Kivy-ошибкой
# (нет окна, нет GL, SDL не стартует и т.п.). На Windows с реальным
# экраном не нужно, но безвредно.
#
# os.environ.setdefault('KIVY_NO_ARGS', '1')
# os.environ.setdefault('KIVY_NO_CONSOLELOG', '1')
# os.environ.setdefault('KIVY_WINDOW', 'mock')
# os.environ.setdefault('KIVY_GL_BACKEND', 'mock')
# os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
# os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

# --- 1. Корень проекта в sys.path ------------------------------------ #
# conftest.py лежит в tests/ui/ -> parents[0]=ui, [1]=tests, [2]=корень
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# --- 2. Импорты ------------------------------------------------------ #
import pytest

from ui_kit.assets.old.theme import Theme
if Theme.shared is None:
    Theme.shared = Theme(seed='#6750A4', mode='light', name='test-default')

from ui_kit.assets.style import Style


# --- 3. Фикстуры ----------------------------------------------------- #

@pytest.fixture(autouse=True)
def _isolate_style_registry():
    """Бэкап Style._styles до теста, восстановление после.

    Тесты не должны протекать друг в друга через глобальный реестр
    (класс-атрибут Style._styles живёт всё время процесса).
    """
    backup = {k: dict(v) for k, v in Style._styles.items()}
    try:
        yield
    finally:
        Style._styles.clear()
        Style._styles.update(backup)


@pytest.fixture
def theme():
    """Свежая тема, не трогает Theme.shared."""
    return Theme(seed='#6750A4', mode='light', name='test')


@pytest.fixture
def tmp_styles_dir(tmp_path):
    """Пустая временная папка под .json/.theme файлы стилей."""
    d = tmp_path / 'styles'
    d.mkdir()
    return d