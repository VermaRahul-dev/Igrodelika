"""
dump_api.py — extract class/function signatures, Kivy properties, and docstrings
from a directory or file into a compact API summary (CLI or interactive).

Usage:
  1) Interactive (no args):
        python -m cli.dump_api

  2) CLI:
        python -m cli.dump_api --src ui/widgets/recycle --out recycle_api.txt
        python -m cli.dump_api --src ui/widgets --recursive --private
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import sys

DEFAULT_SRC_DIR = "ui/widgets/recycle"
DEFAULT_OUT_FILE = "api_summary.txt"
DEFAULT_EXCLUDE = {"__init__.py", "__pycache__", ".pytest_cache"}


def _unparse(node: ast.AST | None) -> str:
    return ast.unparse(node) if node is not None else ""


def _format_args(args: ast.arguments) -> str:
    parts: list[str] = []

    all_pos = list(args.posonlyargs) + list(args.args)
    defaults_offset = len(all_pos) - len(args.defaults)

    for idx, arg in enumerate(all_pos):
        s = arg.arg
        if arg.annotation:
            s += f": {_unparse(arg.annotation)}"
        if idx >= defaults_offset:
            default_node = args.defaults[idx - defaults_offset]
            s += f" = {_unparse(default_node)}"
        parts.append(s)
        if idx == len(args.posonlyargs) - 1 and args.posonlyargs:
            parts.append("/")

    if args.vararg:
        s = f"*{args.vararg.arg}"
        if args.vararg.annotation:
            s += f": {_unparse(args.vararg.annotation)}"
        parts.append(s)
    elif args.kwonlyargs:
        parts.append("*")

    for kwarg, default_node in zip(args.kwonlyargs, args.kw_defaults):
        s = kwarg.arg
        if kwarg.annotation:
            s += f": {_unparse(kwarg.annotation)}"
        if default_node is not None:
            s += f" = {_unparse(default_node)}"
        parts.append(s)

    if args.kwarg:
        s = f"**{args.kwarg.arg}"
        if args.kwarg.annotation:
            s += f": {_unparse(args.kwarg.annotation)}"
        parts.append(s)

    return ", ".join(parts)


def _format_func(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    indent: str = "",
    include_doc: bool = True,
) -> list[str]:
    lines: list[str] = []
    for dec in node.decorator_list:
        lines.append(f"{indent}@{_unparse(dec)}")

    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    ret = f" -> {_unparse(node.returns)}" if node.returns else ""
    lines.append(f"{indent}{prefix} {node.name}({_format_args(node.args)}){ret}:")

    doc = ast.get_docstring(node, clean=True) if include_doc else None
    if doc:
        first_line = doc.splitlines()[0].strip()
        lines.append(f'{indent}    """{first_line}"""')
    return lines


def _format_class(
    node: ast.ClassDef,
    include_private: bool = False,
    include_doc: bool = True,
) -> list[str]:
    bases = ", ".join(_unparse(b) for b in node.bases)
    header = f"class {node.name}({bases}):" if bases else f"class {node.name}:"
    lines = [header]

    doc = ast.get_docstring(node, clean=True) if include_doc else None
    if doc:
        first_line = doc.splitlines()[0].strip()
        lines.append(f'    """{first_line}"""')

    attrs: list[str] = []
    for item in node.body:
        if isinstance(item, ast.Assign):
            for t in item.targets:
                if isinstance(t, ast.Name):
                    if include_private or not t.id.startswith("_"):
                        attrs.append(f"    {t.id} = {_unparse(item.value)}")
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            name = item.target.id
            if include_private or not name.startswith("_"):
                val = f" = {_unparse(item.value)}" if item.value else ""
                attrs.append(f"    {name}: {_unparse(item.annotation)}{val}")

    if attrs:
        lines.extend(attrs)

    methods: list[str] = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            is_dunder = item.name.startswith("__") and item.name.endswith("__")
            if include_private or is_dunder or not item.name.startswith("_"):
                methods.append("")
                methods.extend(_format_func(item, indent="    ", include_doc=include_doc))

    if methods:
        lines.extend(methods)
    elif not attrs and not doc:
        lines.append("    pass")

    return lines


def dump_file(
    py_file: Path,
    root: Path,
    include_private: bool = False,
    include_doc: bool = True,
) -> str:
    source = py_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_file))
    rel = py_file.relative_to(root) if py_file != root else Path(py_file.name)

    blocks: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            if include_private or not node.name.startswith("_"):
                blocks.append("\n".join(_format_class(node, include_private, include_doc)))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if include_private or not node.name.startswith("_"):
                blocks.append("\n".join(_format_func(node, indent="", include_doc=include_doc)))

    if not blocks:
        return ""

    sep = "=" * 72
    return f"{sep}\n# FILE: {rel.as_posix()}\n{sep}\n\n" + "\n\n".join(blocks) + "\n"


def dump_directory(
    src: Path,
    *,
    recursive: bool = False,
    include_private: bool = False,
    include_doc: bool = True,
) -> str:
    if src.is_file():
        return dump_file(src, src.parent, include_private, include_doc)

    pattern = "**/*.py" if recursive else "*.py"
    chunks: list[str] = []

    for py_file in sorted(src.glob(pattern), key=lambda p: p.as_posix()):
        if any(part in DEFAULT_EXCLUDE or part.startswith(".") for part in py_file.relative_to(src).parts):
            continue
        if py_file.name in DEFAULT_EXCLUDE:
            continue
        dumped = dump_file(py_file, src, include_private, include_doc)
        if dumped:
            chunks.append(dumped)

    return "\n".join(chunks)


def _ask_bool(prompt: str, default: bool) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = input(f"{prompt} [{hint}]: ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes", "1", "true")


def _run_interactive() -> tuple[Path, Path, bool, bool, bool]:
    print("=== API Signature Dumper (AST) ===")
    src_str = input(f"1. Source directory or file [{DEFAULT_SRC_DIR}]: ").strip() or DEFAULT_SRC_DIR
    out_str = input(f"2. Output file path [{DEFAULT_OUT_FILE}]: ").strip() or DEFAULT_OUT_FILE
    recursive = _ask_bool("3. Scan subdirectories recursively?", default=False)
    include_private = _ask_bool("4. Include _private methods and attributes?", default=False)
    include_doc = _ask_bool("5. Include first line of docstrings?", default=True)
    return Path(src_str), Path(out_str), recursive, include_private, include_doc


def main(argv: list[str] | None = None) -> None:
    raw_argv = sys.argv[1:] if argv is None else argv

    if not raw_argv:
        src, out_path, recursive, include_private, include_doc = _run_interactive()
    else:
        parser = argparse.ArgumentParser(description="Extract Python class/method signatures via AST.")
        parser.add_argument("--src", default=DEFAULT_SRC_DIR, help="Source directory or .py file")
        parser.add_argument("--out", default=DEFAULT_OUT_FILE, help="Output text file path")
        parser.add_argument("-r", "--recursive", action="store_true", help="Scan subdirectories recursively")
        parser.add_argument("-p", "--private", action="store_true", help="Include _private methods and attributes")
        parser.add_argument("--no-doc", action="store_true", help="Omit docstrings")
        args = parser.parse_args(raw_argv)

        src = Path(args.src)
        out_path = Path(args.out)
        recursive = args.recursive
        include_private = args.private
        include_doc = not args.no_doc

    if not src.exists():
        raise SystemExit(f"Path not found: {src}")

    result = dump_directory(
        src,
        recursive=recursive,
        include_private=include_private,
        include_doc=include_doc,
    )

    out_path.write_text(result, encoding="utf-8")
    print(f"\nDone: {out_path.resolve()} ({len(result.splitlines())} lines)")


if __name__ == "__main__":
    main()
