"""
bundle_by_subdir.py — bundle files per first-level subdirectory.

Modes:
  1) CLI:
        python -m cli.bundle.bundle_by_subdir bundle --src tools/ui_editor
        python -m cli.bundle.bundle_by_subdir bundle --src tools/ui_editor --dst-dir bundles --naming index

  2) Interactive (no args):
        python -m tools.bundle.bundle_by_subdir

For each first-level subdirectory of `src` it creates a separate bundle
file (bundle01.txt, bundle02.txt, ... or bundle_<name>.txt).
Files that are directly under `src` (not in a subdir) go to bundle00.txt
(or bundle_root.txt).

Defaults:
    src_dir    = tools/ui_editor
    dst_dir    = bundles
    extensions = {".py", ".kv"}
    recursive  = True
    naming     = index   (bundle01.txt, bundle02.txt, ...)
    separator  = "\\n\\n"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.utils.files.file_utils import FileUtils

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #

DEFAULT_SRC_DIR = "tools/ui_editor"
DEFAULT_DST_DIR = "bundles"
DEFAULT_EXTENSIONS = {".py", ".kv"}
DEFAULT_SEPARATOR = "\n\n"
DEFAULT_ENCODING = "utf-8"
DEFAULT_HEADER = True
DEFAULT_RECURSIVE = True
DEFAULT_NAMING = "index"        # "index" -> bundle01.txt; "name" -> bundle_<name>.txt


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _parse_exts(values) -> set[str]:
    out = set()
    for v in values or ():
        v = v.strip()
        if not v:
            continue
        out.add(v if v.startswith(".") else f".{v}")
    return out


def _decode_sep(sep: str) -> str:
    if "\\" in sep:
        return sep.encode("utf-8").decode("unicode_escape")
    return sep


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return val or default


def _ask_exts(default: set[str]) -> set[str]:
    default_str = " ".join(sorted(default))
    raw = _ask("Extensions (space-separated, e.g. .py .kv)", default_str)
    return _parse_exts(raw.split())


def _ask_bool(prompt: str, default: bool = True) -> bool:
    d = "Y/n" if default else "y/N"
    raw = _ask(f"{prompt} ({d})", "").lower()
    if not raw:
        return default
    return raw in ("y", "yes", "д", "да", "true", "1")


def _bundle_filename(subdir_name: str | None, index: int, naming: str) -> str:
    if naming == "name":
        if subdir_name is None:
            return "bundle_root.txt"
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in subdir_name)
        return f"bundle_{safe}.txt"
    # naming == "index"
    if subdir_name is None:
        return "bundle00.txt"
    return f"bundle{index:02d}.txt"


def _print_result(kind: str, res: dict) -> None:
    print(f"[{kind}]")
    any_items = False
    for key in ("files", "created", "skipped", "errors"):
        items = res.get(key) or []
        if not items:
            continue
        any_items = True
        print(f"  {key}: {len(items)}")
        for item in items:
            if isinstance(item, tuple):
                path, msg = item
                print(f"    - {path}: {msg}")
            else:
                print(f"    - {item}")
    if not any_items:
        print("  (nothing)")


# --------------------------------------------------------------------------- #
#  Commands
# --------------------------------------------------------------------------- #

def cmd_bundle(src, dst_dir, exts, separator, encoding,
               header=True, recursive=True, naming="index") -> int:
    src_path = Path(src).resolve()
    if not src_path.is_dir():
        print(f"error: source directory not found: {src_path}")
        return 1

    dst_path = Path(dst_dir).resolve()
    dst_path.mkdir(parents=True, exist_ok=True)

    # Group files by first-level subdirectory.
    # key None -> files directly under src
    groups: dict[str | None, list[Path]] = {}

    for entry in sorted(src_path.iterdir()):
        if entry.is_file():
            if entry.suffix.lower() in exts:
                groups.setdefault(None, []).append(entry)
        elif entry.is_dir():
            groups.setdefault(entry.name, [])

    if not groups:
        print(f"no matching files in {src_path} (extensions={sorted(exts)})")
        return 1

    print(f"\nbundling {src_path} -> {dst_path} "
          f"(extensions={sorted(exts)}, recursive={recursive}, "
          f"naming={naming})")

    index = 0
    total_errors = 0
    for subdir_name in sorted(groups.keys(), key=lambda x: (x is not None, x or "")):
        # files directly under src (None) get index 0
        if subdir_name is not None:
            index += 1
        bundle_file = dst_path / _bundle_filename(subdir_name, index, naming)

        if subdir_name is None:
            # bundle files directly under src
            files = groups[None]
            if not files:
                continue
            # FileUtils.bundle works with a directory; for flat list we
            # use a temporary approach: bundle each file individually via
            # a small manual concat (or use bundle on src with recursive=False
            # and filter). Simpler: manual concat.
            print(f"\n  -> {bundle_file.name} (root files)")
            try:
                with bundle_file.open("w", encoding=encoding) as f:
                    if header:
                        f.write(
                            "# === BUNDLE METADATA ===\n"
                            f"# src:        {src_path}\n"
                            f"# scope:      root (no subdir)\n"
                            f"# extensions: {' '.join(sorted(exts))}\n"
                            f"# recursive:  {recursive}\n"
                            f"# separator:  {separator!r}\n"
                            f"# encoding:   {encoding}\n"
                            f"# files:      {len(files)}\n"
                            "# =======================\n\n"
                        )
                    for i, file_path in enumerate(files):
                        if i > 0:
                            f.write(separator)
                        rel = file_path.relative_to(src_path)
                        f.write(f"<<<FILE: {rel.as_posix()}>>>\n")
                        f.write(file_path.read_text(encoding=encoding))
                print(f"    files: {len(files)}")
            except Exception as e:
                print(f"    errors: {e}")
                total_errors += 1
        else:
            subdir_path = src_path / subdir_name
            res = FileUtils.bundle(
                subdir_path, bundle_file,
                extensions=exts,
                separator=separator,
                encoding=encoding,
                header=header,
                recursive=recursive,
            )
            print(f"\n  -> {bundle_file.name} ({subdir_name}/)")
            _print_result("bundle", res)
            if res.get("errors"):
                total_errors += len(res["errors"])

    return 0 if total_errors == 0 else 1


def interactive() -> int:
    print("=== bundle by first-level subdir ===")
    src = _ask("Source directory", DEFAULT_SRC_DIR)
    dst = _ask("Output directory", DEFAULT_DST_DIR)
    exts = _ask_exts(DEFAULT_EXTENSIONS)
    rec = _ask_bool("Recurse into subdirectories?", DEFAULT_RECURSIVE)
    naming = _ask("Naming (index | name)", DEFAULT_NAMING)
    if naming not in ("index", "name"):
        print(f"  warning: unknown naming {naming!r}, using 'index'")
        naming = "index"
    sep = _decode_sep(_ask("Separator (use \\n for newline)", "\\n\\n"))
    hdr = _ask_bool("Write metadata header?", DEFAULT_HEADER)
    return cmd_bundle(src, dst, exts, sep, DEFAULT_ENCODING,
                      header=hdr, recursive=rec, naming=naming)


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bundle_by_subdir",
        description="Bundle files per first-level subdirectory. "
                    "Run without args for interactive mode.",
    )
    sub = p.add_subparsers(dest="cmd")

    b = sub.add_parser("bundle", help="bundle files per first-level subdir")
    b.add_argument("--src", default=DEFAULT_SRC_DIR, help="source directory")
    b.add_argument("--dst-dir", default=DEFAULT_DST_DIR, help="output directory")
    b.add_argument("--ext", nargs="*", default=sorted(DEFAULT_EXTENSIONS),
                   help="file extensions, e.g. .py .kv")
    b.add_argument("--separator", default=DEFAULT_SEPARATOR, help="block separator")
    b.add_argument("--encoding", default=DEFAULT_ENCODING, help="file encoding")
    b.add_argument("--naming", choices=("index", "name"), default=DEFAULT_NAMING,
                   help="bundle file naming: index (bundle01.txt) or name (bundle_<name>.txt)")
    b.add_argument("--no-header", dest="header", action="store_false",
                   help="do not write metadata header")
    b.add_argument("--no-recursive", dest="recursive", action="store_false",
                   help="do not descend into subdirectories")
    b.set_defaults(header=DEFAULT_HEADER, recursive=DEFAULT_RECURSIVE)
    b.set_defaults(func=lambda a: cmd_bundle(
        a.src, a.dst_dir, _parse_exts(a.ext), a.separator, a.encoding,
        header=a.header, recursive=a.recursive, naming=a.naming))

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