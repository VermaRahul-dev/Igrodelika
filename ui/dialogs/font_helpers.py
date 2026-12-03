from __future__ import annotations

import os
from pathlib import Path
import re
import sys

FONT_EXTENSIONS: tuple[str, ...] = ('.ttf', '.otf', '.ttc')

# Токены начертаний (в порядке убывания длины)
_STYLE_TOKENS: tuple[str, ...] = (
    'bolditalic',
    'boldoblique',
    'semibolditalic',
    'extrabolditalic',
    'lightitalic',
    'mediumitalic',
    'thinitalic',
    'blackitalic',
    'regular',
    'normal',
    'book',
    'roman',
    'bold',
    'semibold',
    'demibold',
    'extrabold',
    'ultrabold',
    'heavy',
    'black',
    'italic',
    'oblique',
    'light',
    'extralight',
    'ultralight',
    'thin',
    'medium',
)


def parse_font_stem(stem: str) -> tuple[str, str]:
    """
    Разбирает имя файла шрифта (поддерживает и дефисы/подчёркивания, и CamelCase).
    Возвращает (family_name, style_slot), где style_slot:
    'regular' | 'bold' | 'italic' | 'bold_italic' | 'other'.

    Примеры:
      'Roboto-BoldItalic' -> ('Roboto', 'bold_italic')
      'RobotoBold'        -> ('Roboto', 'bold')
      'FiraCodeRegular'   -> ('FiraCode', 'regular')
      'Arial'             -> ('Arial', 'regular')
    """
    # 1. Разбиваем по '-', '_' и границам CamelCase ('RobotoBoldItalic' -> ['Roboto', 'Bold', 'Italic'])
    raw_parts = re.split(r'[-_\s]+', stem.strip())
    tokens: list[str] = []
    for part in raw_parts:
        camel_parts = re.findall(r'[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+', part)
        tokens.extend(camel_parts if camel_parts else [part])

    # 2. Срезаем хвостовые токены начертания, отделяя имя семейства
    style_parts: list[str] = []
    while len(tokens) > 1 and tokens[-1].lower() in _STYLE_TOKENS:
        style_parts.insert(0, tokens.pop().lower())

    family_name = ''.join(tokens) if len(raw_parts) == 1 else '-'.join(
        p for p in raw_parts if p.lower() not in _STYLE_TOKENS
    )
    if not family_name:
        family_name = stem

    joined_style = ''.join(style_parts)
    has_bold = any(k in joined_style for k in ('bold', 'heavy', 'black'))
    has_italic = any(k in joined_style for k in ('italic', 'oblique'))

    if has_bold and has_italic:
        slot = 'bold_italic'
    elif has_bold:
        slot = 'bold'
    elif has_italic:
        slot = 'italic'
    elif not joined_style or any(k in joined_style for k in ('regular', 'normal', 'book', 'roman')):
        slot = 'regular'
    else:
        slot = 'other'

    return family_name, slot


def discover_font_family(selected_file: Path) -> dict[str, Path | str]:
    """
    По одному выбранному файлу находит все основные начертания семейства в той же папке.
    Возвращает словарь: {'name': str, 'regular': Path, 'bold': Path | None, 'italic': Path | None, 'bold_italic': Path | None}.
    """
    family_name, selected_slot = parse_font_stem(selected_file.stem)
    slots: dict[str, Path | None] = {
        'regular': None,
        'bold': None,
        'italic': None,
        'bold_italic': None,
    }
    if selected_slot in slots:
        slots[selected_slot] = selected_file

    parent = selected_file.parent
    if parent.is_dir():
        for candidate in parent.iterdir():
            if not candidate.is_file() or candidate.suffix.lower() not in FONT_EXTENSIONS:
                continue
            cand_family, cand_slot = parse_font_stem(candidate.stem)
            if cand_family.lower() == family_name.lower() and cand_slot in slots:
                if slots[cand_slot] is None:
                    slots[cand_slot] = candidate

    # Если Regular не найден, но выбран был, например, только Bold — используем выбранный файл как опорный
    if slots['regular'] is None:
        slots['regular'] = selected_file

    return {
        'name': family_name,
        'regular': slots['regular'],
        'bold': slots['bold'],
        'italic': slots['italic'],
        'bold_italic': slots['bold_italic'],
    }


def get_system_font_locations(extra_dirs: list[tuple[str, Path]] | None = None) -> list[dict[str, str]]:
    """Возвращает список существующих директорий шрифтов для текущей ОС (Windows / macOS / Linux)."""
    candidates: list[tuple[str, Path]] = []
    if extra_dirs:
        candidates.extend(extra_dirs)

    home = Path.home()
    if sys.platform.startswith('win'):
        win_dir = Path(os.environ.get('WINDIR', r'C:\Windows'))
        local_app = Path(os.environ.get('LOCALAPPDATA', str(home / 'AppData' / 'Local')))
        candidates.extend([
            ('Windows Fonts', win_dir / 'Fonts'),
            ('User Fonts', local_app / 'Microsoft' / 'Windows' / 'Fonts'),
        ])
    elif sys.platform == 'darwin':
        candidates.extend([
            ('System Fonts', Path('/System/Library/Fonts')),
            ('Library Fonts', Path('/Library/Fonts')),
            ('User Fonts', home / 'Library' / 'Fonts'),
        ])
    else:
        candidates.extend([
            ('System Fonts (/usr/share)', Path('/usr/share/fonts')),
            ('Local Fonts (/usr/local)', Path('/usr/local/share/fonts')),
            ('User Fonts (~/.local)', home / '.local' / 'share' / 'fonts'),
            ('User Fonts (~/.fonts)', home / '.fonts'),
        ])

    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, p in candidates:
        try:
            if p.exists() and p.is_dir():
                resolved = str(p.resolve())
                if resolved not in seen:
                    seen.add(resolved)
                    result.append({'text': label, 'value': resolved})
        except OSError:
            continue
    return result
