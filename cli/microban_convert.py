#!/usr/bin/env python3
"""
Конвертер стандартных уровней Sokoban (.txt / .xsb / .slc)
в декларативный формат манифеста sokoban.world.

Использование:
  python convert_sokoban.py levels.txt -o sokoban.world
  python convert_sokoban.py          (интерактивный режим без параметров)
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys


# Символы стандартного формата Sokoban (XSB):
# '#' — стена
# ' ' или '-' или '_' — пол
# '.' — цель (место под ящик)
# '$' — ящик на полу
# '*' — ящик на цели
# '@' — игрок на полу
# '+' — игрок на цели
ALLOWED_CHARS = set("# -_.$*@+")


@dataclass
class ParsedLevel:
    title: str
    rows: int
    cols: int
    board: list[list[int]]
    icons: list[list[int]]
    player_row: int
    player_col: int


def _is_map_line(line: str) -> bool:
    stripped = line.rstrip("\r\n")
    if not stripped or "#" not in stripped:
        return False
    return all(ch in ALLOWED_CHARS for ch in stripped)


def parse_sokoban_file(path: Path) -> list[ParsedLevel]:
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    blocks: list[tuple[str, list[str]]] = []
    current_map: list[str] = []
    pending_title: str = ""

    for line in raw_lines:
        if _is_map_line(line):
            current_map.append(line.rstrip())
        else:
            if current_map:
                blocks.append((pending_title, current_map))
                current_map = []
                pending_title = ""
            text = line.strip()
            if text and not text.startswith(";"):
                pending_title = text
            elif text.startswith(";") and len(text) > 1:
                pending_title = text.lstrip(";").strip()

    if current_map:
        blocks.append((pending_title, current_map))

    levels: list[ParsedLevel] = []
    for idx, (title, map_lines) in enumerate(blocks, start=1):
        parsed = _convert_block(map_lines, title or f"Level {idx}", idx)
        if parsed is not None:
            levels.append(parsed)

    return levels


def _convert_block(lines: list[str], title: str, idx: int) -> ParsedLevel | None:
    rows = len(lines)
    cols = max(len(r) for r in lines)
    if rows < 3 or cols < 3:
        return None

    board = [[0] * cols for _ in range(rows)]
    icons = [[0] * cols for _ in range(rows)]
    player_pos: tuple[int, int] | None = None
    boxes_count = 0
    targets_count = 0

    for r, line in enumerate(lines):
        padded = line.ljust(cols, " ")
        for c, ch in enumerate(padded):
            if ch == "#":
                board[r][c] = 1
            elif ch == ".":
                board[r][c] = 2
                targets_count += 1
            elif ch == "$":
                icons[r][c] = 2
                boxes_count += 1
            elif ch == "*":
                board[r][c] = 2
                icons[r][c] = 3
                boxes_count += 1
                targets_count += 1
            elif ch == "@":
                player_pos = (r, c)
            elif ch == "+":
                board[r][c] = 2
                targets_count += 1
                player_pos = (r, c)

    if player_pos is None:
        print(f"[!] Пропущен уровень #{idx} ({title}): не найден игрок '@'", file=sys.stderr)
        return None
    if boxes_count == 0 or boxes_count != targets_count:
        print(
            f"[!] Предупреждение в уровне #{idx} ({title}): ящиков={boxes_count}, целей={targets_count}",
            file=sys.stderr,
        )

    return ParsedLevel(
        title=title,
        rows=rows,
        cols=cols,
        board=board,
        icons=icons,
        player_row=player_pos[0],
        player_col=player_pos[1],
    )


def format_world_yaml(levels: list[ParsedLevel], max_levels: int | None = None) -> str:
    if max_levels is not None and max_levels > 0:
        levels = levels[:max_levels]

    out: list[str] = [
        "shared:",
        "  fog_enabled: false",
        "  hazards_enabled: false",
        "  tilesets: [sokoban_light, sokoban_dark]",
        "  default_tileset: sokoban_dark",
        "  object_types:",
        "    worker:",
        "      kind: worker",
        "      scale: 0.82",
        "      selectable: false",
        "      show_route: false",
        "      assets: { default: worker_idle, idle: worker_idle, push: worker_push }",
        "  layers:",
        "    shared:",
        "      default: 0",
        "    board: { z_index: 0 }",
        "    icons: { z_index: 1 }",
        "",
        "worlds:",
    ]

    for idx, lvl in enumerate(levels, start=1):
        out.append(f"  level_{idx}:")
        out.append(f"    label: sokoban.level.{idx}")
        out.append(f"    rows: {lvl.rows}")
        out.append(f"    cols: {lvl.cols}")
        out.append("    layers:")
        out.append("      board:")
        out.append("        grid: [")
        for r_idx, row in enumerate(lvl.board):
            comma = "," if r_idx < lvl.rows - 1 else ""
            vals = ", ".join(str(v) for v in row)
            out.append(f"          [ {vals} ]{comma}")
        out.append("        ]")
        out.append("      icons:")
        out.append("        grid: [")
        for r_idx, row in enumerate(lvl.icons):
            comma = "," if r_idx < lvl.rows - 1 else ""
            vals = ", ".join(str(v) for v in row)
            out.append(f"          [ {vals} ]{comma}")
        out.append("        ]")
        out.append("    spawn: [")
        out.append(f"      {{ id: worker, type: worker, row: {lvl.player_row}, col: {lvl.player_col} }}")
        out.append("    ]")
        out.append("")

    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Конвертер уровней Sokoban в формат sokoban.world")
    parser.add_argument("input", nargs="?", help="Путь к файлу уровней (.txt / .xsb)")
    parser.add_argument("-o", "--output", help="Путь к выходному файлу .world")
    parser.add_argument("-n", "--limit", type=int, default=None, help="Ограничить количество уровней")
    args = parser.parse_args()

    # Интерактивный режим, если запущено без параметров
    if not args.input:
        print("=== Конвертер уровней Sokoban -> .world ===")
        raw_in = input("Путь к исходному файлу с уровнями: ").strip().strip('"').strip("'")
        if not raw_in:
            print("Файл не указан. Выход.")
            return
        in_path = Path(raw_in)

        default_out = in_path.with_suffix(".world")
        raw_out = input(f"Путь для сохранения [{default_out}]: ").strip().strip('"').strip("'")
        out_path = Path(raw_out) if raw_out else default_out

        raw_limit = input("Сколько уровней конвертировать (Enter = все): ").strip()
        limit = int(raw_limit) if raw_limit.isdigit() else None
    else:
        in_path = Path(args.input)
        out_path = Path(args.output) if args.output else in_path.with_suffix(".world")
        limit = args.limit

    if not in_path.exists():
        print(f"Ошибка: файл не найден -> {in_path}", file=sys.stderr)
        sys.exit(1)

    levels = parse_sokoban_file(in_path)
    if not levels:
        print("Не удалось распознать ни одного уровня в файле.", file=sys.stderr)
        sys.exit(1)

    yaml_text = format_world_yaml(levels, max_levels=limit)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml_text, encoding="utf-8")

    exported = min(len(levels), limit) if limit else len(levels)
    print(f"Готово! Распознано уровней: {len(levels)}, записано в {out_path}: {exported}.")


if __name__ == "__main__":
    main()