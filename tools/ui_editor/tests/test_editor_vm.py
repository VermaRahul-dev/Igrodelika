
"""Tests for EditorVM (state only — no Kivy UI needed)."""
import textwrap
from pathlib import Path

import pytest

# Kivy import may fail if no display — tests can skip if needed
try:
    from tools.ui_editor.vm.editor_vm import EditorVM
    KIVY_AVAILABLE = True
except ImportError:
    KIVY_AVAILABLE = False

pytestmark = pytest.mark.skipif(not KIVY_AVAILABLE, reason="Kivy not installed")


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
    return path


def test_new_clears_state():
    vm = EditorVM()
    vm.new()
    assert vm.loaded_ui is None
    assert vm.file_path == ""
    assert vm.dirty is False


def test_open_simple(tmp_path):
    f = _write(tmp_path / "m.scr", """
    main:
        type: "screen"
        title: "Main"
    """)
    vm = EditorVM()
    vm.open(str(f))
    assert vm.loaded_ui is not None
    assert vm.file_path == str(f)
    assert vm.dirty is False


def test_save_roundtrip(tmp_path):
    f = _write(tmp_path / "m.scr", """
    main:
        type: "screen"
        title: "Main"
    """)
    vm = EditorVM()
    vm.open(str(f))
    vm.save()
    assert vm.dirty is False


def test_sync_to_text(tmp_path):
    f = _write(tmp_path / "m.scr", """
    main:
        type: "screen"
        title: "Main"
    """)
    vm = EditorVM()
    vm.open(str(f))
    text = vm.sync_to_text()
    assert "main:" in text
    assert "screen" in text


def test_sync_from_text(tmp_path):
    text = textwrap.dedent("""
    main:
        type: "screen"
        title: "Main"
    """).lstrip()

    vm = EditorVM()
    vm.file_path = str(tmp_path / "app.txt")
    vm.sync_from_text(text)
    assert vm.loaded_ui is not None
    assert vm.dirty is True


def test_sync_from_text_invalid():
    vm = EditorVM()
    with pytest.raises(Exception):
        vm.sync_from_text("invalid garbage without colon")
    assert vm.error
