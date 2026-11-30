"""
tree_snapshot.py — snapshot a directory tree (structure only, no file contents).

Two modes:
  1) CLI:
        python -m cli.tree_snapshot save --src ui --dst ui_tree.txt
        python -m cli.tree_snapshot restore --src ui_tree.txt --dst restored_ui

  2) Interactive (no args):
        python -m cli.tree_snapshot

Snapshot format (plain text, indentation-based, easy to read):

    # === TREE SNAPSHOT ===
    # root:       ui
    # dirs:       5
    # files:      23
    # ======================

    widgets/
        list/
            __init__.py
            styled_list.py
            styled_list_item.py
        __init__.py
        styled_button.py
    __init__.py
    style.py
    theme.py

Conventions:
    - A line ending with '/' is a directory.
    - Any other line is a file (empty by default on restore).
    - Indentation = 4 spaces per level (configurable).

Restore:
    Creates directories and empty files (or files with a placeholder comment).
    Does NOT restore file contents — use bundle.py for that.

Defaults:
    src_dir     = "."
    dst_file    = "tree_snapshot.txt"
    recursive   = True
    ignore_dirs = {"__pycache__", ".git", ".venv", "venv", "node_modules",
                   "build", "dist", ".idea", ".vscode", ".pytest_cache",
                   ".mypy_cache", ".svn", ".hg"}
    restore dst = "restored_tree"
    indent      = "    "   (4 spaces)
    placeholder = ""       (пустой файл; можно задать "# TODO\n")
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #

DEFAULT_SRC_DIR = "."
DEFAULT_DST_FILE = "tree_snapshot.txt"
DEFAULT_RESTORE_DIR = "restored_tree"
DEFAULT_INDENT = "    "
DEFAULT_PLACEHOLDER = ""   # "" = пустые файлы; "# TODO\n" = с комментарием
DEFAULT_IGNORE_DIRS = {
    "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env",
    "node_modules", ".idea", ".vscode",
    ".pytest_cache", ".mypy_cache", "build", "dist",
}

HEADER_START = "# === TREE SNAPSHOT ==="
HEADER_END = "# ======================"


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return val or default


def _ask_bool(prompt: str, default: bool = True) -> bool:
    d = "Y/n" if default else "y/N"
    raw = _ask(f"{prompt} ({d})", "").lower()
    if not raw:
        return default
    return raw in ("y", "yes", "д", "да", "true", "1")


def _ask_int(prompt: str, default: int) -> int:
    raw = _ask(prompt, str(default))
    try:
        return int(raw)
    except ValueError:
        return default


# --------------------------------------------------------------------------- #
#  Save (snapshot)
# --------------------------------------------------------------------------- #

def _scan_tree(root: Path, ignore_dirs: set[str]) -> tuple[list[str], list[str]]:
    """
    Возвращает (dirs, files) — относительные пути (posix), отсортированные.
    """
    dirs: list[str] = []
    files: list[str] = []
    for dirpath, dirnames, filenames in root.walk() if hasattr(root, 'walk') else _walk(root):
        # dirnames уже отфильтрованы в _walk
        rel_dir = dirpath.relative_to(root)
        if rel_dir.parts:  # не корень
            dirs.append(rel_dir.as_posix() + "/")
        for fn in sorted(filenames):
            files.append((rel_dir / fn).as_posix())
    return dirs, files


def _walk(root: Path):
    """Совместимость: os.walk-подобный обход без импорта os."""
    import os
    for dirpath, dirnames, filenames in os.walk(root):
        yield Path(dirpath), dirnames, filenames


def cmd_save(src_dir: str, dst_file: str,
             ignore_dirs: set[str] | None = None,
             indent: str = DEFAULT_INDENT,
             header: bool = True) -> int:
    root = Path(src_dir).resolve()
    if not root.is_dir():
        print(f"[save] not a directory: {root}", file=sys.stderr)
        return 1
    ignore_dirs = ignore_dirs or DEFAULT_IGNORE_DIRS

    import os
    lines: list[str] = []
    dir_count = 0
    file_count = 0

    def _walk_dir(current: Path, depth: int) -> None:
        nonlocal dir_count, file_count
        try:
            entries = sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name))
        except PermissionError:
            return
        for entry in entries:
            if entry.is_dir():
                if entry.name in ignore_dirs:
                    continue
                dir_count += 1
                lines.append(f"{indent * depth}{entry.name}/")
                _walk_dir(entry, depth + 1)
            elif entry.is_file():
                file_count += 1
                lines.append(f"{indent * depth}{entry.name}")

    _walk_dir(root, 0)

    out_lines: list[str] = []
    if header:
        out_lines.extend([
            HEADER_START,
            f"# root:       {root.name}",
            f"# dirs:       {dir_count}",
            f"# files:      {file_count}",
            f"# indent:     {len(indent)} spaces",
            HEADER_END,
            "",
        ])
    out_lines.extend(lines)

    dst = Path(dst_file)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    print(f"[save] {root} -> {dst}")
    print(f"  dirs:  {dir_count}")
    print(f"  files: {file_count}")
    return 0


# --------------------------------------------------------------------------- #
#  Restore (skeleton)
# --------------------------------------------------------------------------- #

def _parse_snapshot(text: str, indent: str = DEFAULT_INDENT) -> list[str]:
    """
    Парсит snapshot обратно в список строк (без header).
    Возвращает список строк, как они были (с отступами).
    """
    lines: list[str] = []
    in_header = False
    for line in text.splitlines():
        if line.startswith(HEADER_START):
            in_header = True
            continue
        if in_header and line.startswith(HEADER_END):
            in_header = False
            continue
        if in_header:
            continue
        if line.strip():
            lines.append(line)
    return lines


def cmd_restore(snapshot_file: str, dst_dir: str | None,
                overwrite: bool = False,
                placeholder: str = DEFAULT_PLACEHOLDER,
                indent: str = DEFAULT_INDENT) -> int:
    src = Path(snapshot_file)
    if not src.is_file():
        print(f"[restore] snapshot not found: {src}", file=sys.stderr)
        return 1

    text = src.read_text(encoding="utf-8")
    lines = _parse_snapshot(text, indent)

    # Определяем корень из header (если есть) или используем dst_dir
    root_name = None
    for line in text.splitlines():
        if line.startswith("# root:"):
            root_name = line.split(":", 1)[1].strip()
            break

    target = Path(dst_dir) if dst_dir else Path(root_name or DEFAULT_RESTORE_DIR)
    target.mkdir(parents=True, exist_ok=True)

    created_dirs: list[str] = []
    created_files: list[str] = []
    skipped: list[str] = []
    errors: list[tuple[str, str]] = []

    indent_len = len(indent)

    for line in lines:
        # Считаем глубину по отступам
        stripped = line.lstrip(" ")
        depth = (len(line) - len(stripped)) // indent_len
        name = stripped.rstrip("/")
        is_dir = stripped.endswith("/")

        # Собираем путь от target
        # depth — уровень вложенности относительно корня; нужно восстановить
        # цепочку директорий. Но проще: пройтись по строкам, поддерживая стек.
        # (см. ниже — переписал через стек)
        pass

    # --- Переписываем через стек ---
    stack: list[str] = []   # имена директорий на текущем уровне
    prev_depth = -1

    for line in lines:
        stripped = line.lstrip(" ")
        depth = (len(line) - len(stripped)) // indent_len
        name = stripped.rstrip("/")
        is_dir = stripped.endswith("/")

        # Обрезаем стек до текущей глубины
        while len(stack) > depth:
            stack.pop()
        # Если глубина больше стека — ошибка в snapshot
        while len(stack) < depth:
            stack.append("<unknown>")

        full_rel = "/".join(stack + [name])
        full_path = target / full_rel

        if is_dir:
            try:
                if full_path.exists() and not full_path.is_dir():
                    errors.append((full_rel, "exists as file (expected dir)"))
                    continue
                if not full_path.exists():
                    full_path.mkdir(parents=True, exist_ok=True)
                    created_dirs.append(full_rel + "/")
                stack.append(name)
            except Exception as e:
                errors.append((full_rel, str(e)))
                continue
        else:
            try:
                if full_path.exists() and full_path.is_dir():
                    errors.append((full_rel, "exists as dir (expected file)"))
                    continue
                if full_path.exists() and not overwrite:
                    skipped.append(full_rel)
                    continue
                full_path.parent.mkdir(parents=True, exist_ok=True)
                if not full_path.exists() or overwrite:
                    full_path.write_text(placeholder, encoding="utf-8")
                    created_files.append(full_rel)
            except Exception as e:
                errors.append((full_rel, str(e)))

    # --- Отчёт ---
    if created_dirs:
        print(f"[restore] created dirs:  {len(created_dirs)}")
        for d in created_dirs:
            print(f"    + {d}")
    if created_files:
        print(f"[restore] created files: {len(created_files)}")
        for f in created_files:
            print(f"    + {f}")
    if skipped:
        print(f"[restore] skipped:       {len(skipped)}")
        for f in skipped:
            print(f"    - {f}")
    if errors:
        print("[restore] errors:")
        for f, msg in errors:
            print(f"    ! {f}: {msg}")

    return 0 if not errors else 1


# --------------------------------------------------------------------------- #
#  Interactive
# --------------------------------------------------------------------------- #

def interactive() -> int:
    print("=== tree snapshot ===")
    print("  [1] save     (directory tree -> text snapshot)")
    print("  [2] restore  (text snapshot -> empty directories/files)")
    choice = _ask("Choose action (1/2)", "1")

    if choice == "1":
        src = _ask("Source directory", DEFAULT_SRC_DIR)
        dst = _ask("Output snapshot file", DEFAULT_DST_FILE)
        indent_n = _ask_int("Indent size (spaces)", len(DEFAULT_INDENT))
        return cmd_save(src, dst, indent=" " * indent_n)

    if choice == "2":
        snapshot_file = _ask("Snapshot file", DEFAULT_DST_FILE)
        dst = _ask("Output directory", DEFAULT_RESTORE_DIR)
        ow = _ask_bool("Overwrite existing files?", False)
        placeholder = _ask("File placeholder (empty = blank files)", "")
        indent_n = _ask_int("Indent size (spaces)", len(DEFAULT_INDENT))
        return cmd_restore(snapshot_file, dst, overwrite=ow,
                           placeholder=placeholder, indent=" " * indent_n)

    print(f"Unknown choice: {choice!r}")
    return 1


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tree_snapshot",
        description="Snapshot a directory tree (structure only, no file contents). "
                    "Run without args for interactive mode.",
    )
    sub = p.add_subparsers(dest="cmd")

    # ---- save ----
    sv = sub.add_parser("save", help="directory tree -> text snapshot")
    sv.add_argument("--src", default=DEFAULT_SRC_DIR, help="source directory")
    sv.add_argument("--dst", default=DEFAULT_DST_FILE,
                    help="output snapshot file")
    sv.add_argument("--indent", type=int, default=len(DEFAULT_INDENT),
                    help="indent size in spaces (default: 4)")
    sv.add_argument("--no-header", dest="header", action="store_false",
                    help="do not write metadata header")
    sv.set_defaults(header=True)
    sv.set_defaults(func=lambda a: cmd_save(
        a.src, a.dst, indent=" " * a.indent, header=a.header))

    # ---- restore ----
    rs = sub.add_parser("restore", help="text snapshot -> empty dirs/files")
    rs.add_argument("--src", default=DEFAULT_DST_FILE, help="snapshot file")
    rs.add_argument("--dst", default=DEFAULT_RESTORE_DIR,
                    help="output directory (default: header root or "
                         "'restored_tree')")
    rs.add_argument("--overwrite", action="store_true",
                    help="overwrite existing files")
    rs.add_argument("--placeholder", default=DEFAULT_PLACEHOLDER,
                    help="file content placeholder (default: empty)")
    rs.add_argument("--indent", type=int, default=len(DEFAULT_INDENT),
                    help="indent size in spaces (default: 4)")
    rs.set_defaults(func=lambda a: cmd_restore(
        a.src, a.dst, overwrite=a.overwrite,
        placeholder=a.placeholder, indent=" " * a.indent))

    return p


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return interactive()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())