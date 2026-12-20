"""
gen_init.py — auto-generate `__init__.py` with public exports (CLI or interactive).

Two modes:
  1) CLI:
        python -m cli.gen_init generate --src game_core/world
        python -m cli.gen_init generate --src game_core --recursive --threshold 5
        python -m cli.gen_init preview --src game_core/world

  2) Interactive (no args):
        python -m tools.gen_init
"""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path
import sys

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #

DEFAULT_SRC_DIR = "game_core/world"
DEFAULT_STAR_THRESHOLD = 5
DEFAULT_RECURSIVE = False
DEFAULT_ADD_MODULE_ALL = True
DEFAULT_EXCLUDE = {"__init__.py", "__pycache__", ".pytest_cache"}
DEFAULT_ENCODING = "utf-8"


# --------------------------------------------------------------------------- #
#  Data Structures & AST Symbol Extraction
# --------------------------------------------------------------------------- #

@dataclass(slots=True)
class ModuleExports:
    name: str
    symbols: list[str]
    has_dunder_all: bool


def _extract_dunder_all(tree: ast.Module) -> list[str] | None:
    """Extract literal string items from top-level `__all__ = [...]` or `(...)` if present."""
    for node in tree.body:
        targets: list[ast.expr] = []
        value: ast.expr | None = None

        if isinstance(node, ast.Assign):
            targets = node.targets
            value = node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
            value = node.value

        if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
            if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
                items: list[str] = []
                for elt in value.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        items.append(elt.value)
                    else:
                        items.append("*")
                return items
    return None


def _extract_public_symbols(py_file: Path, encoding: str = DEFAULT_ENCODING) -> ModuleExports:
    """Parse `py_file` via AST and return its public symbols without executing code."""
    source = py_file.read_text(encoding=encoding)
    tree = ast.parse(source, filename=str(py_file))

    dunder_all = _extract_dunder_all(tree)
    if dunder_all is not None:
        return ModuleExports(
            name=py_file.stem,
            symbols=dunder_all,
            has_dunder_all=True,
        )

    seen: set[str] = set()
    symbols: list[str] = []

    def _add(sym: str) -> None:
        if not sym.startswith("_") and sym not in seen:
            seen.add(sym)
            symbols.append(sym)

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            _add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    _add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            _add(node.target.id)

    return ModuleExports(
        name=py_file.stem,
        symbols=symbols,
        has_dunder_all=False,
    )


def _ensure_module_dunder_all(
    py_file: Path,
    exp: ModuleExports,
    encoding: str = DEFAULT_ENCODING,
) -> ModuleExports:
    """Append `__all__ = [...]` to `py_file` if it is missing and has public symbols."""
    if exp.has_dunder_all or not exp.symbols:
        return exp

    source = py_file.read_text(encoding=encoding)
    block_lines = ["", "", "__all__ = ["]
    for sym in exp.symbols:
        block_lines.append(f'    "{sym}",')
    block_lines.append("]")
    block_lines.append("")

    updated = source.rstrip() + "\n".join(block_lines)
    py_file.write_text(updated, encoding=encoding)
    exp.has_dunder_all = True
    return exp

# --------------------------------------------------------------------------- #
#  Code Generation
# --------------------------------------------------------------------------- #

def render_init_content(
    pkg_dir: Path,
    *,
    star_threshold: int = DEFAULT_STAR_THRESHOLD,
    force_star: bool = False,
    add_module_all: bool = DEFAULT_ADD_MODULE_ALL,
    dry_run: bool = False,
    exclude: set[str] = DEFAULT_EXCLUDE,
    encoding: str = DEFAULT_ENCODING,
) -> tuple[str, list[ModuleExports]]:
    """Build `__init__.py` source text for `pkg_dir`."""
    entries: list[ModuleExports] = []

    # 1. Subpackages (directories containing __init__.py)
    for sub in sorted(pkg_dir.iterdir(), key=lambda p: p.name):
        if sub.name in exclude or sub.name.startswith((".", "_")):
            continue
        if sub.is_dir() and (sub / "__init__.py").is_file():
            sub_exp = _extract_public_symbols(sub / "__init__.py", encoding=encoding)
            sub_exp.name = sub.name
            if sub_exp.symbols:
                entries.append(sub_exp)

    # 2. Python modules (*.py)
    for py_file in sorted(pkg_dir.glob("*.py"), key=lambda p: p.name):
        if py_file.name in exclude or py_file.name.startswith("_"):
            continue
        mod_exp = _extract_public_symbols(py_file, encoding=encoding)
        if add_module_all and not dry_run and not mod_exp.has_dunder_all:
            mod_exp = _ensure_module_dunder_all(py_file, mod_exp, encoding=encoding)
        if mod_exp.symbols:
            entries.append(mod_exp)

    import_lines: list[str] = []
    all_entries: list[str] = []

    for exp in entries:
        use_star = (
            (exp.has_dunder_all or force_star)
            and (len(exp.symbols) > star_threshold or "*" in exp.symbols)
        )
        if use_star:
            alias = f"_{exp.name}"
            import_lines.append(f"from .{exp.name} import *")
            if exp.has_dunder_all:
                import_lines.append(f"from . import {exp.name} as {alias}")
                all_entries.append(f"    *{alias}.__all__,")
            else:
                for sym in exp.symbols:
                    if sym != "*":
                        all_entries.append(f'    "{sym}",')
        else:
            clean_syms = [s for s in exp.symbols if s != "*"]
            if len(clean_syms) == 1:
                (single_sym,) = clean_syms
                import_lines.append(f"from .{exp.name} import {single_sym}")
            else:
                import_lines.append(f"from .{exp.name} import (")
                for sym in clean_syms:
                    import_lines.append(f"    {sym},")
                import_lines.append(")")
            for sym in clean_syms:
                all_entries.append(f'    "{sym}",')

    out: list[str] = [
        f'"""Auto-generated package exports for `{pkg_dir.name}`."""',
        "",
    ]
    if import_lines:
        out.extend(import_lines)
        out.append("")
    out.append("__all__ = [")
    out.extend(all_entries)
    out.append("]")
    out.append("")

    return "\n".join(out), entries


# --------------------------------------------------------------------------- #
#  Helpers & Commands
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


def _collect_target_dirs(root: Path, recursive: bool, exclude: set[str]) -> list[Path]:
    if not recursive:
        return [root]
    dirs: list[Path] = []
    for sub in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if not sub.is_dir():
            continue
        if any(part in exclude or part.startswith(".") for part in sub.parts):
            continue
        if any(f.suffix == ".py" and f.name != "__init__.py" for f in sub.iterdir() if f.is_file()):
            dirs.append(sub)
    if root not in dirs:
        dirs.append(root)
    return dirs


def cmd_generate(
    src: str,
    *,
    star_threshold: int = DEFAULT_STAR_THRESHOLD,
    recursive: bool = DEFAULT_RECURSIVE,
    force_star: bool = False,
    add_module_all: bool = DEFAULT_ADD_MODULE_ALL,
    dry_run: bool = False,
    encoding: str = DEFAULT_ENCODING,
) -> int:
    root = Path(src).resolve()
    if not root.is_dir():
        print(f"[error] Directory not found: {root}")
        return 1

    targets = _collect_target_dirs(root, recursive=recursive, exclude=DEFAULT_EXCLUDE)
    mode_label = "preview" if dry_run else "generate"
    print(f"\n[{mode_label}] root={root} (threshold={star_threshold}, recursive={recursive})")

    for pkg_dir in targets:
        content, entries = render_init_content(
            pkg_dir,
            star_threshold=star_threshold,
            force_star=force_star,
            add_module_all=add_module_all,
            dry_run=dry_run,
            encoding=encoding,
        )
        init_path = pkg_dir / "__init__.py"
        total_syms = sum(len(e.symbols) for e in entries)
        print(f"  -> {init_path} (modules={len(entries)}, exports={total_syms})")

        if dry_run:
            print("-" * 50)
            print(content.rstrip())
            print("-" * 50)
        else:
            init_path.write_text(content, encoding=encoding)

    return 0


# --------------------------------------------------------------------------- #
#  Interactive & CLI Entrypoints
# --------------------------------------------------------------------------- #

def interactive() -> int:
    print("=== __init__.py generator ===")
    print("  generate  (write __init__.py files)")
    print("  preview   (print generated code without writing)")
    choice = _ask("Choose action (1/2)", "1")
    if choice not in ("1", "2"):
        print(f"Unknown choice: {choice!r}")
        return 1

    src = _ask("Target package directory", DEFAULT_SRC_DIR)
    threshold_raw = _ask("Star-export threshold (symbols per module)", str(DEFAULT_STAR_THRESHOLD))
    threshold = int(threshold_raw) if threshold_raw.isdigit() else DEFAULT_STAR_THRESHOLD
    rec = _ask_bool("Recurse into subdirectories (bottom-up)?", DEFAULT_RECURSIVE)
    add_all = _ask_bool("Auto-append missing `__all__` to .py modules?", DEFAULT_ADD_MODULE_ALL)
    force = _ask_bool("Force `from .mod import *` even if module has no `__all__`?", False)

    return cmd_generate(
        src,
        star_threshold=threshold,
        recursive=rec,
        force_star=force,
        add_module_all=add_all,
        dry_run=(choice == "2"),
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gen_init",
        description="Auto-generate `__init__.py` exports via AST. Run without args for interactive mode.",
    )
    sub = p.add_subparsers(dest="cmd")

    for cmd_name, is_dry, help_text in (
        ("generate", False, "generate and write `__init__.py`"),
        ("preview", True, "print generated `__init__.py` without writing"),
    ):
        sp = sub.add_parser(cmd_name, help=help_text)
        sp.add_argument("--src", default=DEFAULT_SRC_DIR, help="target package directory")
        sp.add_argument(
            "--threshold",
            type=int,
            default=DEFAULT_STAR_THRESHOLD,
            help="switch to `from .mod import *` when symbol count exceeds this value",
        )
        sp.add_argument(
            "--recursive",
            action="store_true",
            default=DEFAULT_RECURSIVE,
            help="generate `__init__.py` bottom-up for all subdirectories",
        )
        sp.add_argument(
            "--no-module-all",
            dest="add_module_all",
            action="store_false",
            default=DEFAULT_ADD_MODULE_ALL,
            help="do not append missing `__all__` to .py modules",
        )
        sp.add_argument(
            "--force-star",
            action="store_true",
            default=False,
            help="allow `*` re-export even when submodule lacks `__all__`",
        )
        sp.add_argument("--encoding", default=DEFAULT_ENCODING, help="file encoding")
        sp.set_defaults(
            func=lambda a, dry=is_dry: cmd_generate(
                a.src,
                star_threshold=a.threshold,
                recursive=a.recursive,
                force_star=a.force_star,
                add_module_all=a.add_module_all,
                dry_run=dry,
                encoding=a.encoding,
            )
        )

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
