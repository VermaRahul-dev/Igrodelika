from __future__ import annotations

from getpass import getpass
from pathlib import Path
import shutil
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parent
DIST_DIR = ROOT_DIR / "dist"
KEYSTORE_DIR = ROOT_DIR / "_keystore"


def find_sdk_tool(tool_name: str) -> str | None:
    """Find zipalign or apksigner in PATH, ~/.buildozer, or ANDROID_HOME."""
    found = shutil.which(tool_name)
    if found:
        return found

    search_roots = [
        Path.home() / ".buildozer" / "android" / "platform" / "android-sdk" / "build-tools",
        Path.home() / "AppData" / "Local" / "Android" / "Sdk" / "build-tools",
    ]
    for root in search_roots:
        if root.is_dir():
            matches = sorted(root.rglob(f"{tool_name}*"))
            for m in matches:
                if m.is_file() and m.stem == tool_name:
                    return str(m)
    return None


def generate_keystore(keystore_path: Path, alias: str) -> None:
    """Create a new self-signed release keystore using keytool."""
    if shutil.which("keytool") is None:
        print("Error: 'keytool' not found. Install JDK (openjdk-17-jdk).", flush=True)
        sys.exit(1)

    keystore_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"\nGenerating new keystore at: {keystore_path}", flush=True)
    cmd = [
        "keytool", "-genkeypair", "-v",
        "-keystore", str(keystore_path),
        "-keyalg", "RSA",
        "-keysize", "2048",
        "-validity", "10000",
        "-alias", alias,
    ]
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("Keystore generation failed.", flush=True)
        sys.exit(result.returncode)


def sign_apk(apk_path: Path, keystore_path: Path, alias: str) -> Path:
    """Run zipalign and apksigner on an unsigned release APK."""
    zipalign = find_sdk_tool("zipalign")
    apksigner = find_sdk_tool("apksigner")
    if not zipalign or not apksigner:
        print("Error: 'zipalign' or 'apksigner' not found in PATH or Android SDK.", flush=True)
        sys.exit(1)

    aligned_path = apk_path.with_name(f"{apk_path.stem}_aligned.apk")
    signed_name = apk_path.stem.replace("_unsigned", "") + "_signed.apk"
    signed_path = apk_path.with_name(signed_name)

    if aligned_path.exists():
        aligned_path.unlink()

    print("Running zipalign...", flush=True)
    res_align = subprocess.run([zipalign, "-v", "-p", "4", str(apk_path), str(aligned_path)])
    if res_align.returncode != 0:
        sys.exit(res_align.returncode)

    print("Running apksigner...", flush=True)
    res_sign = subprocess.run([
        apksigner, "sign",
        "--ks", str(keystore_path),
        "--ks-key-alias", alias,
        "--out", str(signed_path),
        str(aligned_path),
    ])
    aligned_path.unlink(missing_ok=True)

    if res_sign.returncode != 0:
        sys.exit(res_sign.returncode)
    return signed_path


def sign_aab(aab_path: Path, keystore_path: Path, alias: str) -> Path:
    """Sign an Android App Bundle (.aab) using jarsigner."""
    jarsigner = shutil.which("jarsigner")
    if not jarsigner:
        print("Error: 'jarsigner' not found. Install JDK.", flush=True)
        sys.exit(1)

    signed_name = aab_path.stem.replace("_unsigned", "") + "_signed.aab"
    signed_path = aab_path.with_name(signed_name)
    shutil.copy2(aab_path, signed_path)

    print("Running jarsigner on AAB...", flush=True)
    res = subprocess.run([
        jarsigner, "-verbose",
        "-sigalg", "SHA256withRSA",
        "-digestalg", "SHA-256",
        "-keystore", str(keystore_path),
        str(signed_path),
        alias,
    ])
    if res.returncode != 0:
        signed_path.unlink(missing_ok=True)
        sys.exit(res.returncode)
    return signed_path


def sign_artifact(artifact_path: Path, keystore_path: Path, alias: str) -> None:
    if not artifact_path.is_file():
        print(f"Error: File not found: {artifact_path}", flush=True)
        sys.exit(1)

    if not keystore_path.is_file():
        print(f"Keystore not found at {keystore_path}.", flush=True)
        print("Generate a new keystore now? [Y/n]: ", end="", flush=True)
        if input().strip().lower() in ("", "y", "yes", "д", "да"):
            generate_keystore(keystore_path, alias)
        else:
            sys.exit(1)

    ext = artifact_path.suffix.lower()
    if ext == ".apk":
        out = sign_apk(artifact_path, keystore_path, alias)
    elif ext == ".aab":
        out = sign_aab(artifact_path, keystore_path, alias)
    else:
        print(f"Unsupported file format: {ext} (expected .apk or .aab)", flush=True)
        sys.exit(1)

    print(f"\nSuccessfully signed: {out}", flush=True)


def run_interactive() -> None:
    artifacts = sorted(
        list(DIST_DIR.glob("*.apk")) + list(DIST_DIR.glob("*.aab"))
    ) if DIST_DIR.is_dir() else []

    if not artifacts:
        print(f"No .apk or .aab files found in {DIST_DIR}", flush=True)
        sys.exit(1)

    print("Available packages in dist/:")
    for idx, f in enumerate(artifacts, start=1):
        print(f"  {idx}. {f.name}")
    print("\nSelect package number (q to quit): ", end="", flush=True)

    choice = input().strip()
    if not choice or choice.lower() == "q":
        sys.exit(0)

    if choice.isdigit() and 1 <= int(choice) <= len(artifacts):
        target = artifacts[int(choice) - 1]
    else:
        print("Invalid selection.", flush=True)
        sys.exit(1)

    default_ks = KEYSTORE_DIR / "release.jks"
    print(f"Keystore path (default: {default_ks}): ", end="", flush=True)
    ks_input = input().strip()
    keystore_path = Path(ks_input) if ks_input else default_ks

    print("Key alias (default: release_key): ", end="", flush=True)
    alias = input().strip() or "release_key"

    sign_artifact(target, keystore_path, alias)


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        target_file = Path(sys.argv[1])
        ks_file = Path(sys.argv[2]) if len(sys.argv) >= 3 else (KEYSTORE_DIR / "release.jks")
        key_alias = sys.argv[3] if len(sys.argv) >= 4 else "release_key"
        sign_artifact(target_file, ks_file, key_alias)
    else:
        run_interactive()
