"""
bundle.py — bundle/unbundle source files (CLI or interactive).

Two modes:
  1) CLI:
        python -m cli.bundle.bundle bundle --src tools/ui_editor --dst bundle.txt --ext .py .kv
        python -m cli.bundle.bundle unbundle --src bundle.txt [--dst restored] --overwrite

  2) Interactive (no args):
        python -m cli.bundle.bundle

Bundle output includes a metadata header:

    # === BUNDLE METADATA ===
    # src:        tools/ui_editor
    # extensions: .kv .py
    # recursive:  True
    # separator:  '\\n\\n'
    # encoding:   utf-8
    # files:      5
    # =======================

    <<<FILE: a.py>>>
    ...

Defaults:
    src_dir    = tools/ui_editor
    dst_file   = bundle.txt
    extensions = {".py", ".kv"}
    recursive  = True
    unbundle dst_dir = None (from header `src`, else "restored")
    separator  = "\\n\\n"
"""
from __future__ import annotations

import argparse
import sys

from common.utils.files.file_utils import FileUtils

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #

DEFAULT_SRC_DIR = "tools/ui_editor"
DEFAULT_DST_FILE = "bundle.txt"
DEFAULT_EXTENSIONS = {".py", ".kv"}
DEFAULT_SEPARATOR = "\n\n"
DEFAULT_ENCODING = "utf-8"
DEFAULT_RESTORE_DIR = None          # None -> header src / "restored"
DEFAULT_HEADER = True
DEFAULT_RECURSIVE = True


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


def _decode_sep(sep: str) -> str:
    if "\\" in sep:
        return sep.encode("utf-8").decode("unicode_escape")
    return sep


# --------------------------------------------------------------------------- #
#  Commands
# --------------------------------------------------------------------------- #

def cmd_bundle(src, dst, exts, separator, encoding,
               header=True, recursive=True) -> int:
    print(f"\nbundling {src} -> {dst} "
          f"(extensions={sorted(exts)}, recursive={recursive}, header={header})")
    res = FileUtils.bundle(
        src, dst,
        extensions=exts,
        separator=separator,
        encoding=encoding,
        header=header,
        recursive=recursive,
    )
    _print_result("bundle", res)
    return 0 if not res.get("errors") else 1


def cmd_unbundle(bundle_file, dst_dir, overwrite, separator, encoding) -> int:
    dst_label = dst_dir if dst_dir else "(from header)"
    print(f"\nunbundling {bundle_file} -> {dst_label} (overwrite={overwrite})")
    res = FileUtils.unbundle(
        bundle_file, dst_dir,
        overwrite=overwrite,
        separator=separator,
        encoding=encoding,
    )
    _print_result("unbundle", res)
    return 0 if not res.get("errors") else 1


# --------------------------------------------------------------------------- #
#  Interactive
# --------------------------------------------------------------------------- #

def interactive() -> int:
    print("=== bundle / unbundle ===")
    print("  [1] bundle    (concatenate files -> single file)")
    print("  [2] unbundle  (split file -> separate files)")
    choice = _ask("Choose action (1/2)", "1")

    if choice == "1":
        src = _ask("Source directory", DEFAULT_SRC_DIR)
        dst = _ask("Output bundle file", DEFAULT_DST_FILE)
        exts = _ask_exts(DEFAULT_EXTENSIONS)
        rec = _ask_bool("Recurse into subdirectories?", DEFAULT_RECURSIVE)
        sep = _decode_sep(_ask("Separator (use \\n for newline)", "\\n\\n"))
        hdr = _ask_bool("Write metadata header?", DEFAULT_HEADER)
        return cmd_bundle(src, dst, exts, sep, DEFAULT_ENCODING,
                          header=hdr, recursive=rec)

    if choice == "2":
        bundle_file = _ask("Bundle file", DEFAULT_DST_FILE)
        dst = _ask("Output directory (Enter = from header)", "")
        dst = dst or None
        ow = _ask_bool("Overwrite existing files?", False)
        sep = _decode_sep(_ask("Separator (use \\n for newline)", "\\n\\n"))
        return cmd_unbundle(bundle_file, dst, ow, sep, DEFAULT_ENCODING)

    print(f"Unknown choice: {choice!r}")
    return 1


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bundle",
        description="Bundle/unbundle source files. Run without args for interactive mode.",
    )
    sub = p.add_subparsers(dest="cmd")

    # ---- bundle ----
    b = sub.add_parser("bundle", help="concatenate files into a single bundle")
    b.add_argument("--src", default=DEFAULT_SRC_DIR, help="source directory")
    b.add_argument("--dst", default=DEFAULT_DST_FILE, help="output bundle file")
    b.add_argument("--ext", nargs="*", default=sorted(DEFAULT_EXTENSIONS),
                   help="file extensions, e.g. .py .kv")
    b.add_argument("--separator", default=DEFAULT_SEPARATOR, help="block separator")
    b.add_argument("--encoding", default=DEFAULT_ENCODING, help="file encoding")
    b.add_argument("--no-header", dest="header", action="store_false",
                   help="do not write metadata header")
    b.add_argument("--no-recursive", dest="recursive", action="store_false",
                   help="do not descend into subdirectories")
    b.set_defaults(header=DEFAULT_HEADER, recursive=DEFAULT_RECURSIVE)
    b.set_defaults(func=lambda a: cmd_bundle(
        a.src, a.dst, _parse_exts(a.ext), a.separator, a.encoding,
        header=a.header, recursive=a.recursive))

    # ---- unbundle ----
    u = sub.add_parser("unbundle", help="split a bundle into separate files")
    u.add_argument("--src", default=DEFAULT_DST_FILE, help="bundle file")
    u.add_argument("--dst", default=DEFAULT_RESTORE_DIR,
                   help="output directory (default: header 'src' or 'restored')")
    u.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    u.add_argument("--separator", default=DEFAULT_SEPARATOR, help="block separator")
    u.add_argument("--encoding", default=DEFAULT_ENCODING, help="file encoding")
    u.set_defaults(func=lambda a: cmd_unbundle(
        a.src, a.dst, a.overwrite, a.separator, a.encoding))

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