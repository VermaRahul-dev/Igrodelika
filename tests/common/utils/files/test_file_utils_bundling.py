"""Tests for FileUtils.bundle / FileUtils.unbundle."""
from pathlib import Path


from common.utils.files.file_utils import FileUtils

# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _make_tree(root: Path) -> None:
    _write(root / "a.py", "print('a')\n")
    _write(root / "b.kv", "<BoxLayout>:\n    Label:\n        text: 'hi'\n")
    _write(root / "sub" / "c.py", "x = 1\n")
    _write(root / "sub" / "deep" / "d.txt", "hello\n")
    _write(root / "readme.md", "# readme\n")


# --------------------------------------------------------------------------- #
#  bundle: happy path
# --------------------------------------------------------------------------- #

def test_bundle_creates_file_and_returns_paths(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"

    res = FileUtils.bundle(src, out)

    assert out.is_file()
    assert set(res["files"]) == {
        src / "a.py", src / "b.kv", src / "sub" / "c.py",
        src / "sub" / "deep" / "d.txt", src / "readme.md",
    }
    assert res["errors"] == []
    assert res["skipped"] == []


def test_bundle_format_headers_and_contents(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"

    FileUtils.bundle(src, out)
    text = out.read_text(encoding="utf-8")

    # headers use relative posix paths
    assert "<<<FILE: a.py>>>" in text
    assert "<<<FILE: sub/c.py>>>" in text
    assert "<<<FILE: sub/deep/d.txt>>>" in text

    # contents present
    assert "print('a')" in text
    assert "x = 1" in text
    assert "hello" in text


def test_bundle_extensions_filter(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"

    res = FileUtils.bundle(src, out, extensions={".py"})

    names = sorted(p.name for p in res["files"])
    assert names == ["a.py", "c.py"]
    text = out.read_text(encoding="utf-8")
    assert "<<<FILE: a.py>>>" in text
    assert "b.kv" not in text
    assert "readme.md" not in text


def test_bundle_empty_extensions_means_all(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"

    res = FileUtils.bundle(src, out, extensions=set())
    assert len(res["files"]) == 5


def test_bundle_custom_separator(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"

    FileUtils.bundle(src, out, separator="\n---\n")
    text = out.read_text(encoding="utf-8")
    assert "\n---\n" in text


def test_bundle_non_directory_returns_error(tmp_path):
    missing = tmp_path / "nope"
    out = tmp_path / "out.bundle"

    res = FileUtils.bundle(missing, out)
    assert res["errors"]
    assert not out.exists()


# --------------------------------------------------------------------------- #
#  round-trip
# --------------------------------------------------------------------------- #

def test_roundtrip_restores_all_files(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    res = FileUtils.unbundle(out, dst)

    assert res["errors"] == []
    for original in [
        src / "a.py", src / "b.kv", src / "sub" / "c.py",
        src / "sub" / "deep" / "d.txt", src / "readme.md",
    ]:
        rel = original.relative_to(src)
        restored = dst / rel
        assert restored.is_file(), f"missing {restored}"
        assert restored.read_text(encoding="utf-8") == original.read_text(encoding="utf-8")


def test_roundtrip_preserves_trailing_newline(tmp_path):
    src = tmp_path / "src"
    _write(src / "with_newline.txt", "line\n")
    _write(src / "without_newline.txt", "line")
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    FileUtils.unbundle(out, dst)

    assert (dst / "with_newline.txt").read_text(encoding="utf-8") == "line\n"
    assert (dst / "without_newline.txt").read_text(encoding="utf-8") == "line"


def test_roundtrip_empty_file(tmp_path):
    src = tmp_path / "src"
    _write(src / "empty.txt", "")
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    FileUtils.unbundle(out, dst)

    assert (dst / "empty.txt").read_text(encoding="utf-8") == ""


def test_roundtrip_custom_separator(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out, separator="\n===\n")
    FileUtils.unbundle(out, dst, separator="\n===\n")

    assert (dst / "a.py").read_text(encoding="utf-8") == "print('a')\n"
    assert (dst / "sub" / "c.py").read_text(encoding="utf-8") == "x = 1\n"


def test_roundtrip_multiline_content_with_blank_lines(tmp_path):
    src = tmp_path / "src"
    content = "line1\n\nline3\n\n\nline6\n"
    _write(src / "multi.txt", content)
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    FileUtils.unbundle(out, dst)

    assert (dst / "multi.txt").read_text(encoding="utf-8") == content


def test_roundtrip_content_ends_with_separator(tmp_path):
    src = tmp_path / "src"
    # content itself ends with "\n\n" (same as default separator)
    _write(src / "tricky.txt", "data\n\n")
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    FileUtils.unbundle(out, dst)

    # one separator is stripped (the bundle one), the original "\n\n" stays
    assert (dst / "tricky.txt").read_text(encoding="utf-8") == "data\n\n"


# --------------------------------------------------------------------------- #
#  unbundle: overwrite / skip
# --------------------------------------------------------------------------- #

def test_unbundle_skips_existing_without_overwrite(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    # pre-existing file in dst with different content
    _write(dst / "a.py", "OLD")

    res = FileUtils.unbundle(out, dst, overwrite=False)
    assert dst / "a.py"
    assert (dst / "a.py").read_text(encoding="utf-8") == "OLD"
    assert any(p.name == "a.py" for p in res["skipped"])


def test_unbundle_overwrite_true(tmp_path):
    src = tmp_path / "src"
    _write(src / "a.py", "NEW\n")
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    _write(dst / "a.py", "OLD")

    FileUtils.unbundle(out, dst, overwrite=True)
    assert (dst / "a.py").read_text(encoding="utf-8") == "NEW\n"


# --------------------------------------------------------------------------- #
#  unbundle: errors / safety
# --------------------------------------------------------------------------- #

def test_unbundle_missing_bundle(tmp_path):
    res = FileUtils.unbundle(tmp_path / "nope.bundle", tmp_path / "dst")
    assert res["errors"]
    assert not (tmp_path / "dst").exists()


def test_unbundle_bad_format(tmp_path):
    bad = _write(tmp_path / "bad.bundle", "no headers here\n")
    res = FileUtils.unbundle(bad, tmp_path / "dst")
    assert res["errors"]


def test_unbundle_rejects_path_traversal(tmp_path):
    # craft a bundle that tries to escape dst_dir
    bundle = tmp_path / "evil.bundle"
    bundle.write_text(
        "<<<FILE: ../evil.txt>>>\n"
        "pwned\n"
        "\n\n",
        encoding="utf-8",
    )
    dst = tmp_path / "dst"
    res = FileUtils.unbundle(bundle, dst)

    assert res["errors"]
    assert not (tmp_path / "evil.txt").exists()


def test_unbundle_rejects_absolute_path(tmp_path):
    bundle = tmp_path / "evil.bundle"
    abs_target = tmp_path / "abs.txt"
    bundle.write_text(
        f"<<<FILE: {abs_target.as_posix()}>>>\n"
        "pwned\n"
        "\n\n",
        encoding="utf-8",
    )
    res = FileUtils.unbundle(bundle, tmp_path / "dst")
    assert res["errors"]
    assert not abs_target.exists()


# --------------------------------------------------------------------------- #
#  edge: unicode / spaces in names
# --------------------------------------------------------------------------- #

def test_bundle_unicode_and_spaces(tmp_path):
    src = tmp_path / "src"
    _write(src / "привет мир.txt", "данные\n")
    _write(src / "sub dir" / "файл.py", "x = 1\n")
    out = tmp_path / "out.bundle"
    dst = tmp_path / "dst"

    FileUtils.bundle(src, out)
    FileUtils.unbundle(out, dst)

    assert (dst / "привет мир.txt").read_text(encoding="utf-8") == "данные\n"
    assert (dst / "sub dir" / "файл.py").read_text(encoding="utf-8") == "x = 1\n"