import argparse
from pathlib import Path
from PIL import Image


def is_color_match(c1: tuple[int, int, int], c2: tuple[int, int, int], tolerance: int) -> bool:
    """Check whether two RGB colors match within the given tolerance."""
    if tolerance == 0:
        return c1 == c2
    return (
        abs(c1[0] - c2[0]) <= tolerance
        and abs(c1[1] - c2[1]) <= tolerance
        and abs(c1[2] - c2[2]) <= tolerance
    )


def process_png(file_path: Path, tolerance: int = 0) -> bool:
    """
    Inspect the top-left pixel of a PNG image. If it is opaque, replace all pixels
    matching its RGB color with transparency and overwrite the file.

    Returns True if the file was modified, False otherwise.
    """
    with Image.open(file_path) as img:
        rgba = img.convert("RGBA")
        pixels = list(rgba.getdata())

        if not pixels:
            return False

        top_left = pixels[0]
        # Skip the image if the top-left pixel is already transparent
        if top_left[3] == 0:
            return False

        bg_rgb = top_left[:3]
        new_pixels = [
            (r, g, b, 0) if is_color_match((r, g, b), bg_rgb, tolerance) else (r, g, b, a)
            for (r, g, b, a) in pixels
        ]

        rgba.putdata(new_pixels)
        rgba.save(file_path, format="PNG")
        return True


def main() -> None:
    """Entry point for CLI and interactive execution."""
    parser = argparse.ArgumentParser(
        description="Remove solid background color (sampled from the top-left pixel) in PNG files."
    )
    parser.add_argument(
        "directory",
        nargs="?",
        help="Path to the directory containing PNG files (runs in interactive mode if omitted)",
    )
    parser.add_argument(
        "-t",
        "--tolerance",
        type=int,
        default=0,
        help="Color matching tolerance from 0 to 255 (default: 0 for exact match)",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Do not scan subdirectories",
    )

    args = parser.parse_args()

    # Fallback to interactive prompt if no directory argument was provided
    raw_dir = args.directory
    if not raw_dir:
        raw_dir = input("Enter path to directory with PNG files: ").strip().strip('"').strip("'")

    target_dir = Path(raw_dir).expanduser().resolve()

    if not target_dir.exists() or not target_dir.is_dir():
        print(f"[Error] Directory not found: {target_dir}")
        return

    # Collect all .png files case-insensitively
    png_files = (
        [p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() == ".png"]
        if args.no_recursive
        else [p for p in target_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".png"]
    )

    if not png_files:
        print(f"No PNG files found in {target_dir}.")
        return

    processed_count = 0
    skipped_count = 0

    for file_path in png_files:
        try:
            changed = process_png(file_path, tolerance=args.tolerance)
            if changed:
                processed_count += 1
                print(f"[OK] Background removed: {file_path.relative_to(target_dir)}")
            else:
                skipped_count += 1
        except Exception as e:
            print(f"[Error] Failed to process {file_path.name}: {e}")

    print(
        f"\nDone! Processed: {processed_count}, skipped (already transparent): {skipped_count}."
    )


if __name__ == "__main__":
    main()
