from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_TARGET_DIR = ROOT_DIR / "app_mini_demo"

# Мини-обертка: запускает демку и закрывает окно Kivy через 1.5 сек после старта
RUNNER_BOOTSTRAP = """
import runpy, sys
from kivy.clock import Clock
from kivy.app import App

def _auto_stop(dt):
    app = App.get_running_app()
    if app is not None:
        app.stop()
    else:
        sys.exit(0)

Clock.schedule_once(_auto_stop, 1.5)
target = sys.argv[1]
sys.argv = [target]
runpy.run_path(target, run_name="__main__")
"""


def is_runnable_demo(py_file: Path) -> bool:
    """Check if a .py file is a standalone runnable demo (not a helper module)."""
    if py_file.name.startswith("_") or py_file.name.startswith("test_"):
        return False
    try:
        text = py_file.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return "__main__" in text and ".run(" in text


def find_demos(target_dir: Path) -> list[Path]:
    """Recursively find all runnable demo scripts inside target_dir."""
    if not target_dir.is_dir():
        return []
    return sorted(
        f for f in target_dir.rglob("*.py")
        if is_runnable_demo(f)
    )


def run_smoke_test(target_dir: Path, timeout_sec: int = 15) -> None:
    demos = find_demos(target_dir)
    if not demos:
        print(f"No runnable Kivy demos found in: {target_dir}", flush=True)
        sys.exit(1)

    print(f"Found {len(demos)} demo(s) in '{target_dir.relative_to(ROOT_DIR) if target_dir.is_relative_to(ROOT_DIR) else target_dir}':\n", flush=True)

    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{ROOT_DIR}{os.pathsep}{existing_pp}" if existing_pp else str(ROOT_DIR)
    env["KIVY_NO_ARGS"] = "1"

    passed: list[Path] = []
    failed: list[tuple[Path, str]] = []

    for idx, demo_path in enumerate(demos, start=1):
        rel_path = demo_path.relative_to(ROOT_DIR) if demo_path.is_relative_to(ROOT_DIR) else demo_path
        print(f"[{idx}/{len(demos)}] Testing {rel_path} ... ", end="", flush=True)

        start_time = time.perf_counter()
        try:
            proc = subprocess.run(
                [sys.executable, "-c", RUNNER_BOOTSTRAP, str(demo_path)],
                cwd=str(ROOT_DIR),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            elapsed = time.perf_counter() - start_time

            if proc.returncode == 0:
                print(f"PASS ({elapsed:.1f}s)", flush=True)
                passed.append(demo_path)
            else:
                print(f"FAIL (code {proc.returncode})", flush=True)
                err_output = (proc.stderr or proc.stdout or "").strip()
                failed.append((demo_path, err_output))

        except subprocess.TimeoutExpired:
            print(f"TIMEOUT (>{timeout_sec}s)", flush=True)
            failed.append((demo_path, f"Process hung for more than {timeout_sec} seconds."))

    print("\n" + "=" * 60, flush=True)
    print(f"SUMMARY: {len(passed)} passed, {len(failed)} failed (total {len(demos)})", flush=True)
    print("=" * 60, flush=True)

    print("\n" + "=" * 60, flush=True)
    print(f"SUMMARY: {len(passed)} passed, {len(failed)} failed (total {len(demos)})", flush=True)
    print("=" * 60, flush=True)

    if failed:
        print("\nFAILED DEMOS:", flush=True)
        for demo_path, _ in failed:
            clean_path = demo_path.resolve()
            rel_path = clean_path.relative_to(ROOT_DIR) if clean_path.is_relative_to(ROOT_DIR) else clean_path
            print(rel_path.as_posix(), flush=True)
        sys.exit(1)


def run_interactive() -> None:
    """Interactive mode when invoked without CLI arguments."""
    candidates = [
        d for d in (ROOT_DIR / "app_mini_demo", ROOT_DIR / "app_games", ROOT_DIR / "app_tools")
        if d.is_dir()
    ]

    print("Select directory to check Kivy demos:", flush=True)
    for idx, d in enumerate(candidates, start=1):
        print(f"  {idx}. {d.name}/")
    print("Or enter a custom relative/absolute path (default: 1): ", end="", flush=True)

    choice = input().strip()
    if not choice:
        target = candidates[0] if candidates else DEFAULT_TARGET_DIR
    elif choice.isdigit() and 1 <= int(choice) <= len(candidates):
        target = candidates[int(choice) - 1]
    else:
        p = Path(choice)
        target = p if p.is_absolute() else (ROOT_DIR / p)

    run_smoke_test(target)


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        arg_path = Path(sys.argv[1])
        target_dir = arg_path if arg_path.is_absolute() else (ROOT_DIR / arg_path)
        run_smoke_test(target_dir)
    else:
        run_interactive()
