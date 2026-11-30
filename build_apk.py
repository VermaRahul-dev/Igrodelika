from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parent
GAMES_DIR = ROOT_DIR / "app_games"
GLOBAL_ASSETS = ROOT_DIR / "assets"

ENGINE_PACKAGES = ("asset_kit", "backend")

INCLUDE_EXTS = (
    "py,png,jpg,jpeg,webp,atlas,svg,ttf,otf,"
    "wav,ogg,mp3,flac,json,txt,kv,"
    "theme,style,menu,anim,lvl,map,lang,tmap,tset"
)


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


def prepare_staging_dir(game_name: str, game_dir: Path, entry_script: Path) -> Path:
    """Assemble a clean self-contained project folder for Buildozer."""
    staging_dir = ROOT_DIR / "build" / f"android_{game_name}"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True)

    for pkg in ENGINE_PACKAGES:
        src_pkg = ROOT_DIR / pkg
        if src_pkg.is_dir():
            shutil.copytree(
                src_pkg,
                staging_dir / pkg,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

    for item in game_dir.iterdir():
        if item.name in ("assets", "__pycache__"):
            continue
        dest = staging_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(item, dest)

    if entry_script.name != "main.py":
        shutil.copy2(entry_script, staging_dir / "main.py")

    merged_assets = staging_dir / "assets"
    if GLOBAL_ASSETS.is_dir():
        shutil.copytree(GLOBAL_ASSETS, merged_assets, dirs_exist_ok=True)
    game_assets = game_dir / "assets"
    if game_assets.is_dir():
        shutil.copytree(game_assets, merged_assets, dirs_exist_ok=True)

    return staging_dir


def write_buildozer_spec(
    staging_dir: Path,
    game_name: str,
    orientation: str,
    aab: bool = False,
) -> None:
    """Generate a ready-to-use buildozer.spec tailored for Kivy + custom manifests."""
    title = game_name.replace("_", " ").title()
    package_name = "".join(c for c in game_name.lower() if c.isalnum())
    artifact_line = "android.release_artifact = aab\n" if aab else ""
    spec_content = f"""[app]
title = {title}
package.name = {package_name}
package.domain = org.igrodelika
source.dir = .
source.include_exts = {INCLUDE_EXTS}
version = 0.1.0
requirements = python3,kivy
orientation = {orientation}
fullscreen = 0
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True
{artifact_line}
[buildozer]
log_level = 2
warn_on_root = 0
"""
    (staging_dir / "buildozer.spec").write_text(spec_content, encoding="utf-8")


def build(
    game_name: str,
    release: bool = False,
    aab: bool = False,
    orientation: str = "portrait",
) -> None:
    if sys.platform == "win32":
        print("Error: Buildozer requires Linux or WSL2 (Ubuntu on Windows).", flush=True)
        print("Open WSL terminal in this folder and run: python3 build_apk.py", flush=True)
        sys.exit(1)

    if shutil.which("buildozer") is None:
        print("Buildozer is not installed. Run: pip install buildozer cython", flush=True)
        sys.exit(1)

    if aab:
        release = True

    game_dir = GAMES_DIR / game_name
    entry_script = find_entry_script(game_dir)
    if entry_script is None:
        available = ", ".join(list_games()) or "none found in app_games/"
        print(f"Error: Game '{game_name}' not found. Available: {available}", flush=True)
        sys.exit(1)

    print(f"Preparing Android staging directory for '{game_name}'...", flush=True)
    staging_dir = prepare_staging_dir(game_name, game_dir, entry_script)
    write_buildozer_spec(staging_dir, game_name, orientation=orientation, aab=aab)

    mode = "release" if release else "debug"
    ext = "aab" if aab else "apk"
    print(f"Running Buildozer ({mode}, {ext.upper()})...", flush=True)
    result = subprocess.run(["buildozer", "android", mode], cwd=staging_dir)

    if result.returncode != 0:
        print("\nBuildozer failed. Check the logs above.", flush=True)
        sys.exit(result.returncode)

    bin_dir = staging_dir / "bin"
    artifacts = sorted(bin_dir.glob(f"*.{ext}"))
    if artifacts:
        dist_dir = ROOT_DIR / "dist"
        dist_dir.mkdir(exist_ok=True)
        suffix = f"{mode}_unsigned" if release else mode
        target_file = dist_dir / f"{game_name}_{suffix}.{ext}"
        shutil.copy2(artifacts[-1], target_file)
        print(f"\nDone! Package copied to: {target_file}", flush=True)


def run_interactive(games: list[str]) -> None:
    """Interactive prompt when script is invoked without CLI arguments."""
    if not games:
        print(f"No games found in {GAMES_DIR}", flush=True)
        sys.exit(1)

    print("Available games to build (Android):")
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

    print("Screen orientation [1: portrait, 2: landscape, 3: all] (default 1): ", end="", flush=True)
    ori_choice = input().strip()
    orientation = {"2": "landscape", "3": "all"}.get(ori_choice, "portrait")

    print("Build type [1: debug APK (default), 2: release APK (unsigned), 3: release AAB (Google Play)]: ", end="", flush=True)
    type_choice = input().strip()
    release = type_choice in ("2", "3")
    aab = type_choice == "3"

    build(selected_game, release=release, aab=aab, orientation=orientation)


if __name__ == "__main__":
    available_games = list_games()
    if len(sys.argv) >= 2:
        orientation = "landscape" if "--landscape" in sys.argv else "portrait"
        build(
            sys.argv[1],
            release="--release" in sys.argv,
            aab="--aab" in sys.argv,
            orientation=orientation,
        )
    else:
        run_interactive(available_games)
