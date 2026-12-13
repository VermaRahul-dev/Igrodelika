"""
Isolated integration test using `tmp_path` to reproduce the exact resource layout:
- `resources/animations/duck_sheet.anim`
- `resources/animations/duck.anim`
- `resources/images/duck_sheet.png`, `duck1.png`, `duck2.png`
"""
from __future__ import annotations

from pathlib import Path
import struct
import zlib
import pytest

from asset_kit.manager.asset_manager import AssetManager
from asset_kit.io.asset_io import AssetIO
from asset_kit.io.backends import TextureBackend
from asset_kit.localization import LocalizationStore
from asset_kit.screen_metrics import ScreenMetrics
from asset_kit.path_resolver import AssetPathResolver
from graphic_kit.textures.texture import Texture


class DummyTextureBackend(TextureBackend):
    """Headless texture backend for testing without Kivy/OpenGL window context."""

    def load(self, path: Path, name: str | None = None) -> Texture:
        data = path.read_bytes()
        # Parse real width/height from PNG IHDR chunk if valid PNG
        w, h = 106, 43
        if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
            w, h = struct.unpack(">II", data[16:24])

        return Texture(
            name=name or path.stem,
            width=w,
            height=h,
            source=str(path),
            native={'mock_file': path.name},
        )

    def save(self, texture: Texture, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"PNG_MOCK")
        return path

    def get_sub_region(
        self,
        texture: Texture,
        x: int,
        y: int,
        w: int,
        h: int,
        origin: str = 'top_left',
        name: str | None = None,
    ) -> Texture | None:
        return texture.clone(
            name=name or f"{texture.name}:{x},{y},{w},{h}",
            x=x,
            y=y,
            width=w,
            height=h,
            native={'region_of': texture.name, 'rect': (x, y, w, h), 'origin': origin},
        )


def _write_solid_png(path: Path, width: int, height: int, rgba: tuple[int, int, int, int]) -> None:
    """Write a valid uncompressed-filter RGBA PNG file using only stdlib (`zlib` + `struct`)."""
    r, g, b, a = rgba
    raw_row = b"\x00" + bytes([r, g, b, a]) * width
    raw_data = raw_row * height

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_data))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png_bytes)


@pytest.fixture(autouse=True)
def reset_singletons():
    """Ensure clean global state before and after each test."""
    AssetManager.shared = None
    AssetPathResolver.shared = None
    AssetIO.shared = None
    LocalizationStore.shared = None
    ScreenMetrics.shared = None
    yield
    AssetManager.shared = None
    AssetPathResolver.shared = None
    AssetIO.shared = None
    LocalizationStore.shared = None
    ScreenMetrics.shared = None


@pytest.fixture
def isolated_asset_mgr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AssetManager:
    monkeypatch.chdir(tmp_path)

    res_dir = tmp_path / "resources"
    anim_dir = res_dir / "animations"
    img_dir = res_dir / "images"
    anim_dir.mkdir(parents=True)
    img_dir.mkdir(parents=True)

    # 1. Generate valid PNGs in resources/images
    _write_solid_png(img_dir / "duck_sheet.png", 106, 43, (255, 200, 0, 255))
    _write_solid_png(img_dir / "duck1.png", 53, 43, (255, 180, 0, 255))
    _write_solid_png(img_dir / "duck2.png", 53, 43, (255, 220, 0, 255))

    # 2. Write both .anim manifests into resources/animations
    (anim_dir / "duck_sheet.anim").write_text(
        """
atlas:
    name: duck_sheet
    texture: duck_sheet.png
    origin: top_left
    frame_size: 53, 43
    regions:
        duck1:
            x: 0
            y: 0
        duck2:
            x: 53
            y: 0

animations:
    duck:
        frames: duck1, duck2
        fps: 8
        loop: True
""".strip(),
        encoding="utf-8",
    )

    (anim_dir / "duck.anim").write_text(
        """
animations:
    fly_slow:
        frames: duck1, duck2
        fps: 3
        loop: True

    fly_fast:
        frames: duck1, duck2
        fps: 10
        loop: True

    flap_once:
        frames: duck1, duck2, duck1
        default_duration: 0.12
        loop: False
""".strip(),
        encoding="utf-8",
    )

    resolver = AssetPathResolver(project_root=tmp_path)
    resolver.prepend_paths(tmp_path)

    return AssetManager(
        resolver=resolver,
        texture_backend=DummyTextureBackend(),
        auto_detect_lang=False,
    )


def test_load_both_duck_manifests_and_resolve_clips(isolated_asset_mgr: AssetManager) -> None:
    # 1. Load duck_sheet.anim (slices regions & compiles 'duck' clip)
    isolated_asset_mgr.load_bundle("duck_sheet.anim")
    r1 = isolated_asset_mgr.get_region("duck1")
    r2 = isolated_asset_mgr.get_region("duck2")
    assert r1 is not None and (r1.x, r1.y, r1.width, r1.height) == (0, 0, 53, 43)
    assert r2 is not None and (r2.x, r2.y, r2.width, r2.height) == (53, 0, 53, 43)
    assert isolated_asset_mgr.get_animation("duck") is not None

    # 2. Load duck.anim (references regions loaded from duck_sheet.anim)
    isolated_asset_mgr.load_bundle("duck.anim")
    for clip_name in ("fly_slow", "fly_fast", "flap_once"):
        clip = isolated_asset_mgr.get_animation(clip_name)
        assert clip is not None, f"Clip {clip_name!r} was not registered from duck.anim"
        frames = clip.get("frames") if isinstance(clip, dict) else clip
        assert frames and len(frames) >= 2, f"Clip {clip_name!r} compiled with empty frames: {clip}"
