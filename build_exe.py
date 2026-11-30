from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

ROOT_DIR = Path(__file__).resolve().parent
GAMES_DIR = ROOT_DIR / "app_games"
GLOBAL_ASSETS = ROOT_DIR / "assets"


def find_entry_script(game_dir: Path) -> Path | None:
    """Locate the main entry-point .py file inside the game directory."""
    if not game_dir.is_dir():
        return None

    preferred_names = (
        "main.py",
        f"{game_dir.name}_app.py",
        f"{game_dir.name}.py",
    )
    for name in preferred_names:
        candidate = game_dir / name
        if candidate.is_file():
            return candidate

    py_files = sorted(
        f for f in game_dir.glob("*.py")
        if f.name != "__init__.py"
    )
    return py_files[0] if py_files else None


def list_games() -> list[str]:
    """Return sorted names of all buildable games inside app_games/."""
    if not GAMES_DIR.is_dir():
        return []
    return sorted(
        d.name for d in GAMES_DIR.iterdir()
        if d.is_dir() and find_entry_script(d) is not None
    )


def create_release_zip(game_name: str, dist_dir: Path, onefile: bool) -> Path:
    """Package the built application into a .zip archive ready for itch.io."""
    archive_base = dist_dir / f"{game_name}_{sys.platform}"
    if onefile:
        exe_name = f"{game_name}.exe" if sys.platform == "win32" else game_name
        staging_dir = dist_dir / f"_zip_staging_{game_name}"
        staging_dir.mkdir(exist_ok=True)
        shutil.copy2(dist_dir / exe_name, staging_dir / exe_name)
        zip_path = shutil.make_archive(str(archive_base), "zip", root_dir=staging_dir)
        shutil.rmtree(staging_dir, ignore_errors=True)
    else:
        target_dir = dist_dir / game_name
        zip_path = shutil.make_archive(str(archive_base), "zip", root_dir=target_dir)
    return Path(zip_path)


def build(game_name: str, onefile: bool = False, make_zip: bool = False) -> None:
    try:
        import PyInstaller.__main__
    except ImportError:
        print("PyInstaller is not installed. Run: pip install pyinstaller")
        sys.exit(1)

    game_dir = GAMES_DIR / game_name
    entry_script = find_entry_script(game_dir)

    if entry_script is None:
        available = ", ".join(list_games()) or "none found in app_games/"
        print(f"Error: Game '{game_name}' or its entry script not found.")
        print(f"Available games: {available}")
        sys.exit(1)

    sep = os.pathsep
    dist_dir = ROOT_DIR / "dist"
    args = [
        str(entry_script),
        "--name", game_name,
        "--windowed",
        "--noconfirm",
        "--clean",
        "--paths", str(ROOT_DIR),
        "--specpath", str(ROOT_DIR / "build"),
        "--onefile" if onefile else "--onedir",
    ]

    if GLOBAL_ASSETS.is_dir():
        args.extend(["--add-data", f"{GLOBAL_ASSETS}{sep}assets"])

    game_assets = game_dir / "assets"
    if game_assets.is_dir():
        args.extend(["--add-data", f"{game_assets}{sep}assets"])

    for doc_name in ("CREDITS", "CREDITS.md", "CREDITS.txt", "LICENSE"):
        doc_path = ROOT_DIR / doc_name
        if doc_path.is_file():
            args.extend(["--add-data", f"{doc_path}{sep}."])

    icon_path = game_dir / "icon.ico"
    if icon_path.is_file():
        args.extend(["--icon", str(icon_path)])

    if sys.platform == "win32":
        try:
            from kivy_deps import sdl2, glew
            for dep_path in (*sdl2.dep_bins, *glew.dep_bins):
                args.extend(["--add-binary", f"{dep_path}{sep}."])
        except ImportError:
            pass

    print(f"Building '{game_name}' from {entry_script.name}...")
    PyInstaller.__main__.run(args)
    print(f"\nDone! Output directory: {dist_dir / game_name}")

    if make_zip:
        zip_file = create_release_zip(game_name, dist_dir, onefile=onefile)
        print(f"Archive created: {zip_file}")


def run_interactive(games: list[str]) -> None:
    """Interactive prompt when script is invoked without CLI arguments."""
    if not games:
        print(f"No games found in {GAMES_DIR}", flush=True)
        sys.exit(1)

    print("Available games to build:")
    for idx, name in enumerate(games, start=1):
        print(f"  {idx}. {name}")
    print("\nSelect game number or name (q to quit): ", end="", flush=True)

    choice = input().strip()
    if not choice or choice.lower() == "q":
        sys.exit(0)

    if choice.isdigit() and 1 <= int(choice) <= len(games):
        selected_game = games[int(choice) - 1]
    elif choice in games:
        selected_game = choice
    else:
        print(f"Invalid selection: '{choice}'", flush=True)
        sys.exit(1)

    print("Build as single file (--onefile)? [y/N]: ", end="", flush=True)
    onefile = input().strip().lower() in ("y", "yes", "д", "да")

    print("Create .zip archive for itch.io? [y/N]: ", end="", flush=True)
    make_zip = input().strip().lower() in ("y", "yes", "д", "да")

    build(selected_game, onefile=onefile, make_zip=make_zip)


if __name__ == "__main__":
    available_games = list_games()
    if len(sys.argv) >= 2:
        build(
            sys.argv[1],
            onefile="--onefile" in sys.argv,
            make_zip="--zip" in sys.argv,
        )
    else:
        run_interactive(available_games)
