"""
clean_icons.py — convert PNG icons to "black lines on transparent" format.

Scans a directory (recursively) for PNG files, loads each, and:
    - keeps opaque pixels that are "dark enough" (default: RGB < 80)
    - makes everything else fully transparent (alpha = 0)

Behavior:
    - In-place (no --dst): OVERWRITES all matching files silently.
      Use --backup to keep .bak copies of originals.
    - --dst <dir>: writes cleaned files to <dir>, originals untouched.
    - --dry-run: reports only, does not write.

Usage:
    # In-place, silent overwrite (DEFAULT):
    python -m cli.clean_icons clean --src resources/icons/day

    # In-place with .bak backups:
    python -m cli.clean_icons clean --src resources/icons/day --backup

    # Safe: output to a new dir, originals intact:
    python -m cli.clean_icons clean --src resources/icons/day --dst resources/icons/day_clean

    # Dry run:
    python -m cli.clean_icons clean --src resources/icons/day --dry-run

    # Custom threshold (0-255, default 80):
    python -m cli.clean_icons clean --src resources/icons --threshold 120

    # Interactive:
    python -m cli.clean_icons

Threshold:
    - 40  -> keep only near-black
    - 80  -> keep dark grey + black (default)
    - 120 -> keep mid-grey + black
    - 200 -> keep almost everything (not useful for icons)
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

try:
    from PIL import Image as PILImage
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False


DEFAULT_THRESHOLD = 80
DEFAULT_BACKUP_SUFFIX = ".bak"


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


def _iter_pngs(root: Path):
    for p in sorted(root.rglob("*.png")):
        if p.is_file():
            yield p


def _luminance(r: int, g: int, b: int) -> float:
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _clean_image(src: Path, dst: Path, threshold: int) -> tuple[int, int]:
    pil = PILImage.open(src).convert("RGBA")
    pixels = list(pil.getdata())
    total = len(pixels)

    new_pixels = []
    kept = 0
    for r, g, b, a in pixels:
        if a == 0:
            new_pixels.append((0, 0, 0, 0))
            continue
        if _luminance(r, g, b) <= threshold:
            new_pixels.append((r, g, b, a))
            kept += 1
        else:
            new_pixels.append((0, 0, 0, 0))

    pil.putdata(new_pixels)
    dst.parent.mkdir(parents=True, exist_ok=True)
    pil.save(dst, "PNG")
    return kept, total


# --------------------------------------------------------------------------- #
#  Command
# --------------------------------------------------------------------------- #

def cmd_clean(src_dir: str, dst_dir: str | None, threshold: int,
              overwrite: bool = True, backup: bool = False,
              dry_run: bool = False) -> int:
    """
    Clean PNGs. Overwrite by default (both in-place and --dst).
    Use --no-overwrite to skip existing output files.
    """
    src_root = Path(src_dir)
    if not src_root.is_dir():
        print(f"[clean] not a directory: {src_root}", file=sys.stderr)
        return 1

    if not _HAS_PIL:
        print("[clean] Pillow is required (pip install Pillow)", file=sys.stderr)
        return 1

    in_place = dst_dir is None or Path(dst_dir).resolve() == src_root.resolve()
    dst_root = src_root if in_place else Path(dst_dir)

    pngs = list(_iter_pngs(src_root))
    if not pngs:
        print(f"[clean] no PNG files found in {src_root}", file=sys.stderr)
        return 1

    if dry_run:
        print(f"[clean] DRY RUN — would process {len(pngs)} file(s)")
        print(f"[clean] mode: {'IN-PLACE (overwrite)' if in_place else 'TO NEW DIR'}")
        if backup and in_place:
            print(f"[clean] backups: .bak next to originals")
        for p in pngs:
            rel = p.relative_to(src_root)
            out = dst_root / rel
            print(f"  {rel}  ->  {out}")
        return 0

    processed = 0
    skipped = 0
    total_kept = 0
    total_pixels = 0
    errors = []

    for p in pngs:
        rel = p.relative_to(src_root)
        out = dst_root / rel

        # Если не in-place и файл уже существует, и не overwrite — скип
        if not in_place and out.exists() and not overwrite:
            skipped += 1
            continue

        # In-place с бэкапом — создаём .bak один раз
        if in_place and backup:
            bak = p.with_suffix(p.suffix + DEFAULT_BACKUP_SUFFIX)
            if not bak.exists():
                try:
                    shutil.copy2(p, bak)
                except Exception as e:
                    errors.append((rel, f"backup failed: {e}"))
                    continue

        try:
            kept, total = _clean_image(p, out, threshold)
            processed += 1
            total_kept += kept
            total_pixels += total
        except Exception as e:
            errors.append((rel, str(e)))

    print(f"\n[clean] processed: {processed}/{len(pngs)}"
          + (f"  (skipped: {skipped})" if skipped else ""))
    if total_pixels:
        print(f"[clean] kept {total_kept}/{total_pixels} pixels "
              f"({100.0 * total_kept / total_pixels:.1f}% dark lines)")
    if errors:
        print(f"[clean] errors: {len(errors)}")
        for rel, msg in errors:
            print(f"  ! {rel}: {msg}")
    return 0 if not errors else 1


# --------------------------------------------------------------------------- #
#  Interactive
# --------------------------------------------------------------------------- #

def interactive() -> int:
    print("=== clean icons ===")
    src = _ask("Source directory", "resources/icons/day")
    in_place = _ask_bool(
        "In-place (overwrite originals)? No = output to a new dir", True)
    if in_place:
        dst = None
        backup = _ask_bool("Create .bak backups before overwriting?", False)
    else:
        dst = _ask("Output directory", "resources/icons/day_clean")
        backup = False
    threshold = _ask_int("Threshold (0-255, lower = keep only darker)",
                         DEFAULT_THRESHOLD)
    dry = _ask_bool("Dry run (report only)?", False)
    return cmd_clean(src, dst, threshold,
                     overwrite=True, backup=backup, dry_run=dry)


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="clean_icons",
        description="Make PNG icons black-lines-on-transparent. "
                    "Run without args for interactive mode. "
                    "Overwrites by default.",
    )
    sub = p.add_subparsers(dest="cmd")

    c = sub.add_parser("clean", help="clean PNG icons in a directory")
    c.add_argument("--src", required=True, help="source directory (recursive)")
    c.add_argument("--dst", default=None,
                   help="output directory (default: in-place, overwrites)")
    c.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                   help=f"luminance threshold 0-255 "
                        f"(default: {DEFAULT_THRESHOLD})")
    c.add_argument("--backup", action="store_true",
                   help="create .bak files next to originals (in-place only)")
    c.add_argument("--no-overwrite", dest="overwrite", action="store_false",
                   help="skip existing output files (only for --dst)")
    c.add_argument("--dry-run", action="store_true",
                   help="report only, do not write files")
    c.set_defaults(overwrite=True)
    c.set_defaults(func=lambda a: cmd_clean(
        a.src, a.dst, a.threshold,
        overwrite=a.overwrite, backup=a.backup, dry_run=a.dry_run))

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