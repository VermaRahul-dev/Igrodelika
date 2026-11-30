#!/usr/bin/env python3
"""
pack_sheet.py — pack directory images into a row-per-prefix spritesheet
and generate a matching `.anim` descriptor for UIAssetManager (CLI or interactive).

Two modes:
  1) CLI:
        python -m cli.pack_sheet --src resources/images/units --name units_atlas.png --padding 2 --fps 10
        python cli/pack_sheet.py --src resources/images/ducks

  2) Interactive (no args):
        python -m cli.pack_sheet
        python cli/pack_sheet.py

Naming & Layout Rules:
  - Images are grouped by filename prefix (e.g., `duck1.png`, `duck_2.png` -> `duck`).
  - Each prefix group is placed on its own horizontal row.
  - Frames inside each row are sorted numerically by trailing digits (`1, 2, 10`).
  - Default sheet name: `<prefix>_sheet.png` (if single prefix) or `<dir_name>_sheet.png`.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import re
import sys

try:
    from PIL import Image
except ImportError:
    print("Error: Pillow is required. Install it via: pip install pillow", file=sys.stderr)
    sys.exit(1)

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #

DEFAULT_SRC_DIR = "resources/images"
DEFAULT_SHEET_NAME = None        # None -> <prefix>_sheet.png or <dir>_sheet.png
DEFAULT_OUT_DIR = None           # None -> same as src_dir
DEFAULT_PADDING = 0
DEFAULT_FPS = 8
DEFAULT_WRITE_ANIM = True

SUPPORTED_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
STEM_RE = re.compile(r"^(.*?)[_-]?(\d+)$")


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


def _ask_int(prompt: str, default: int) -> int:
    raw = _ask(prompt, str(default))
    try:
        return int(raw)
    except ValueError:
        print(f"  Invalid integer {raw!r}, using default {default}.")
        return default


def _ask_bool(prompt: str, default: bool = True) -> bool:
    d = "Y/n" if default else "y/N"
    raw = _ask(f"{prompt} ({d})", "").lower()
    if not raw:
        return default
    return raw in ("y", "yes", "д", "да", "true", "1")


def _parse_stem(stem: str) -> tuple[str, int, bool]:
    """Return (prefix, frame_number, has_number)."""
    m = STEM_RE.match(stem)
    if m and m.group(1):
        return m.group(1), int(m.group(2)), True
    return stem, 0, False


def _collect_groups(
    input_dir: Path,
    ignore_names: set[str],
) -> dict[str, list[tuple[int, Path]]]:
    groups: dict[str, list[tuple[int, Path]]] = defaultdict(list)

    for path in sorted(input_dir.iterdir()):
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_EXTS:
            continue
        if path.name in ignore_names or path.stem.endswith("_sheet"):
            continue

        prefix, num, _ = _parse_stem(path.stem)
        groups[prefix].append((num, path))

    for prefix in groups:
        groups[prefix].sort(key=lambda item: (item[0], item[1].name))

    return dict(sorted(groups.items()))

# --------------------------------------------------------------------------- #
#  Core Command
# --------------------------------------------------------------------------- #

def cmd_pack(
    src_dir: str | Path,
    sheet_name: str | None = DEFAULT_SHEET_NAME,
    out_dir: str | Path | None = DEFAULT_OUT_DIR,
    padding: int = DEFAULT_PADDING,
    fps: int = DEFAULT_FPS,
    write_anim: bool = DEFAULT_WRITE_ANIM,
) -> int:
    input_dir = Path(src_dir)
    if not input_dir.is_dir():
        print(f"[error] Directory not found: {input_dir}", file=sys.stderr)
        return 1

    ignore = {Path(sheet_name).name} if sheet_name else set()
    groups = _collect_groups(input_dir, ignore)

    if not groups:
        print(f"[error] No supported images found in {input_dir}", file=sys.stderr)
        return 1

    if sheet_name:
        base_stem = Path(sheet_name).stem
        tex_filename = Path(sheet_name).name if Path(sheet_name).suffix else f"{base_stem}.png"
    else:
        if len(groups) == 1:
            only_prefix = next(iter(groups.keys()))
            base_stem = f"{only_prefix}_sheet"
        else:
            base_stem = f"{input_dir.name}_sheet"
        tex_filename = f"{base_stem}.png"

    target_dir = Path(out_dir) if out_dir else input_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    out_png = target_dir / tex_filename

    print(f"\npacking {input_dir} -> {out_png} "
          f"(groups={len(groups)}, padding={padding}px, fps={fps}, anim={write_anim})")

    loaded_rows: list[tuple[str, list[tuple[str, Image.Image]]]] = []
    size_counts: dict[tuple[int, int], int] = defaultdict(int)
    max_row_w = 0
    total_h = 0

    for row_idx, (prefix, items) in enumerate(groups.items()):
        row_imgs: list[tuple[str, Image.Image]] = []
        row_w = 0
        row_h = 0

        for idx, (_, img_path) in enumerate(items):
            try:
                im = Image.open(img_path).convert("RGBA")
            except Exception as exc:
                print(f"[error] Failed to open {img_path}: {exc}", file=sys.stderr)
                return 1
            row_imgs.append((img_path.stem, im))
            size_counts[(im.width, im.height)] += 1
            row_w += im.width + (padding if idx > 0 else 0)
            row_h = max(row_h, im.height)

        max_row_w = max(max_row_w, row_w)
        total_h += row_h + (padding if row_idx > 0 else 0)
        loaded_rows.append((prefix, row_imgs))

    # Находим базовый размер кадра (самый частый среди всех картинок)
    (def_w, def_h), _ = max(size_counts.items(), key=lambda kv: kv[1])

    sheet = Image.new("RGBA", (max_row_w, total_h), (0, 0, 0, 0))
    regions_meta: list[tuple[str, int, int, int, int]] = []
    animations_meta: dict[str, list[str]] = {}

    cur_y = 0
    for prefix, row_imgs in loaded_rows:
        cur_x = 0
        row_h = 0
        clip_frames: list[str] = []

        for frame_stem, im in row_imgs:
            sheet.paste(im, (cur_x, cur_y))
            regions_meta.append((frame_stem, cur_x, cur_y, im.width, im.height))
            clip_frames.append(frame_stem)
            cur_x += im.width + padding
            row_h = max(row_h, im.height)
            im.close()

        if len(clip_frames) > 1:
            animations_meta[prefix] = clip_frames

        cur_y += row_h + padding

    sheet.save(out_png, "PNG")
    print("[pack]")
    print(f"  spritesheet: {out_png} ({max_row_w}x{total_h} px)")
    print(f"  frame_size:  {def_w}x{def_h} px")
    print(f"  rows:        {len(loaded_rows)} ({', '.join(groups.keys())})")
    print(f"  frames:      {len(regions_meta)}")

    if write_anim:
        out_anim = target_dir / f"{base_stem}.anim"
        fsize_str = str(def_w) if def_w == def_h else f"{def_w}, {def_h}"
        lines = [
            "atlas:",
            f"    name: {base_stem}",
            f"    texture: {tex_filename}",
            "    origin: top_left",
            f"    frame_size: {fsize_str}",
            "    regions:",
        ]
        for rname, rx, ry, rw, rh in regions_meta:
            lines.extend([
                f"        {rname}:",
                f"            x: {rx}",
                f"            y: {ry}",
            ])
            if (rw, rh) != (def_w, def_h):
                lines.extend([
                    f"            w: {rw}",
                    f"            h: {rh}",
                ])

        if animations_meta:
            lines.append("")
            lines.append("animations:")
            for clip_name, frames_list in animations_meta.items():
                joined = ", ".join(frames_list)
                lines.extend([
                    f"    {clip_name}:",
                    f"        frames: {joined}",
                    f"        fps: {fps}",
                    "        loop: True",
                ])

        out_anim.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"  descriptor:  {out_anim}")

    return 0


# --------------------------------------------------------------------------- #
#  Interactive
# --------------------------------------------------------------------------- #

def interactive() -> int:
    print("=== pack_sheet (spritesheet & .anim builder) ===")
    src = _ask("Source directory with images", DEFAULT_SRC_DIR)
    name = _ask("Output spritesheet filename (Enter = auto)", "")
    name = name or None
    out_dir = _ask("Output directory (Enter = same as source)", "")
    out_dir = out_dir or None
    padding = _ask_int("Padding between frames (px)", DEFAULT_PADDING)
    fps = _ask_int("Default animation FPS", DEFAULT_FPS)
    write_anim = _ask_bool("Generate .anim descriptor file?", DEFAULT_WRITE_ANIM)

    return cmd_pack(
        src_dir=src,
        sheet_name=name,
        out_dir=out_dir,
        padding=padding,
        fps=fps,
        write_anim=write_anim,
    )


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pack_sheet",
        description="Pack directory images into a spritesheet and .anim file. Run without args for interactive mode.",
    )
    p.add_argument(
        "--src",
        default=DEFAULT_SRC_DIR,
        help=f"source directory with images (default: {DEFAULT_SRC_DIR})",
    )
    p.add_argument(
        "--name", "-o",
        default=DEFAULT_SHEET_NAME,
        help="output spritesheet filename (default: <prefix>_sheet.png or <dir>_sheet.png)",
    )
    p.add_argument(
        "--out-dir",
        default=DEFAULT_OUT_DIR,
        help="output directory (default: same as --src)",
    )
    p.add_argument(
        "--padding",
        type=int,
        default=DEFAULT_PADDING,
        help=f"pixel spacing between frames (default: {DEFAULT_PADDING})",
    )
    p.add_argument(
        "--fps",
        type=int,
        default=DEFAULT_FPS,
        help=f"default FPS for generated animations (default: {DEFAULT_FPS})",
    )
    p.add_argument(
        "--no-anim",
        dest="write_anim",
        action="store_false",
        help="do not generate .anim descriptor file",
    )
    p.set_defaults(write_anim=DEFAULT_WRITE_ANIM)
    p.set_defaults(func=lambda a: cmd_pack(
        src_dir=a.src,
        sheet_name=a.name,
        out_dir=a.out_dir,
        padding=a.padding,
        fps=a.fps,
        write_anim=a.write_anim,
    ))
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
