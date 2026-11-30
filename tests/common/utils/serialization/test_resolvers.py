"""
Tests for common/utils/serialization/resolvers.py.

Covers:
    - BaseResolver (ABC contract)
    - FileResolver (file://, relative, absolute, cycles, strict, missing)
    - HttpResolver (fetch, cache, parseable suffix, strict)
    - EnvResolver (${VAR} substitution)
    - CompositeResolver (chain)
    - Integration with TextDicLoader.load(resolver=...)
"""
import textwrap
from pathlib import Path

import pytest

from common.utils.serialization import TextDicLoader
from common.utils.serialization.resolvers import (
    BaseResolver,
    CompositeResolver,
    EnvResolver,
    FileResolver,
    HttpResolver,
)

# =========================================================================== #
#  Helpers
# =========================================================================== #

def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
    return path


class _DummyLoader:
    """Minimal loader with .load(path) and .txt_to_dict(text)."""
    calls: list = []

    @classmethod
    def load(cls, path):
        cls.calls.append(("load", str(path)))
        return TextDicLoader.load(path)

    @classmethod
    def txt_to_dict(cls, text, **kwargs):
        cls.calls.append(("txt_to_dict", text[:20]))
        return TextDicLoader.txt_to_dict(text)


# =========================================================================== #
#  BaseResolver
# =========================================================================== #

def test_base_resolver_is_abstract():
    with pytest.raises(TypeError):
        BaseResolver()


def test_custom_resolver_subclass():
    class UpperResolver(BaseResolver):
        def resolve(self, data, base_dir=None, visited=None):
            if isinstance(data, dict):
                return {k: (v.upper() if isinstance(v, str) else v)
                        for k, v in data.items()}
            return data

    r = UpperResolver()
    out = r.resolve({"a": "hello", "b": 5})
    assert out == {"a": "HELLO", "b": 5}


def test_duck_typed_resolver():
    """Any object with .resolve() works (no inheritance needed)."""
    class Duck:
        def resolve(self, data, base_dir=None, visited=None):
            return {"resolved": True}

    data = {"a": 1}
    out = Duck().resolve(data)
    assert out == {"resolved": True}


# =========================================================================== #
#  FileResolver — basic
# =========================================================================== #

def test_file_resolver_relative(tmp_path):
    _write(tmp_path / "data" / "settings.txt", """
    width: 800
    height: 600
    """)
    data = {"config": {"data": "data/settings.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    assert out["config"]["data"] == {"width": 800, "height": 600}


def test_file_resolver_file_prefix(tmp_path):
    _write(tmp_path / "settings.txt", "x: 1\n")
    data = {"config": {"data": "file://settings.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    assert out["config"]["data"] == {"x": 1}


def test_file_resolver_absolute(tmp_path):
    f = _write(tmp_path / "abs.txt", "y: 2\n")
    data = {"config": {"data": str(f)}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=Path("/nonexistent"))
    assert out["config"]["data"] == {"y": 2}


def test_file_resolver_any_level(tmp_path):
    _write(tmp_path / "a.txt", "v: 1\n")
    _write(tmp_path / "b.txt", "v: 2\n")
    data = {
        "level1": {
            "level2": {
                "data": "a.txt",
                "nested": {
                    "data": "b.txt",
                },
            }
        }
    }
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    assert out["level1"]["level2"]["data"] == {"v": 1}
    assert out["level1"]["level2"]["nested"]["data"] == {"v": 2}


def test_file_resolver_key_not_in_resolve_keys(tmp_path):
    _write(tmp_path / "x.txt", "v: 1\n")
    data = {"icon": {"source": "x.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    assert out["icon"]["source"] == "x.txt"  # untouched


def test_file_resolver_url_skipped(tmp_path):
    data = {"icon": {"source": "http://example.com/x.png"}}
    r = FileResolver(resolve_keys={"source"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    assert out["icon"]["source"] == "http://example.com/x.png"


def test_file_resolver_missing_file_left_as_string(tmp_path):
    data = {"config": {"data": "missing.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    assert out["config"]["data"] == "missing.txt"


def test_file_resolver_missing_file_strict_raises(tmp_path):
    data = {"config": {"data": "missing.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader, strict=True)
    with pytest.raises(FileNotFoundError):
        r.resolve(data, base_dir=tmp_path)


def test_file_resolver_no_loader_raises(tmp_path):
    _write(tmp_path / "x.txt", "v: 1\n")
    data = {"config": {"data": "x.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=None)
    with pytest.raises(RuntimeError):
        r.resolve(data, base_dir=tmp_path)


# =========================================================================== #
#  FileResolver — cycles
# =========================================================================== #

def test_file_resolver_cycle_detected(tmp_path):
    _write(tmp_path / "a.txt", """
    config:
        data: "b.txt"
    """)
    _write(tmp_path / "b.txt", """
    config:
        data: "a.txt"
    """)
    data = {"config": {"data": "a.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    with pytest.raises(ValueError, match="Circular file reference"):
        r.resolve(data, base_dir=tmp_path)


# =========================================================================== #
#  FileResolver — recursion inside loaded file
# =========================================================================== #

def test_file_resolver_nested(tmp_path):
    _write(tmp_path / "outer.txt", """
    config:
        data: "inner.txt"
    """)
    _write(tmp_path / "inner.txt", """
    x: 1
    y: 2
    """)
    data = {"config": {"data": "outer.txt"}}
    r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve(data, base_dir=tmp_path)
    # outer.txt loaded -> its 'config.data' resolved -> inner.txt loaded
    assert out["config"]["data"] == {"config": {"data": {"x": 1, "y": 2}}}


# =========================================================================== #
#  HttpResolver
# =========================================================================== #

def test_http_resolver_key_not_in_resolve_keys():
    data = {"remote": "https://example.com/x"}
    r = HttpResolver(resolve_keys={"data"}, loader=None)
    out = r.resolve(data)
    assert out["remote"] == "https://example.com/x"


def test_http_resolver_non_url_left_as_is():
    data = {"data": "not a url"}
    r = HttpResolver(resolve_keys={"data"}, loader=None)
    out = r.resolve(data)
    assert out["data"] == "not a url"


def test_http_resolver_uses_cache(monkeypatch):
    calls = {"count": 0}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b"x: 1\n"

    def fake_urlopen(url, timeout=None):
        calls["count"] += 1
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    r = HttpResolver(resolve_keys={"data"}, loader=TextDicLoader, cache=True)
    data1 = {"data": "https://example.com/a.txt"}
    data2 = {"data": "https://example.com/a.txt"}
    r.resolve(data1)
    r.resolve(data2)
    assert calls["count"] == 1   # cached


def test_http_resolver_no_cache(monkeypatch):
    calls = {"count": 0}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b"x: 1\n"

    def fake_urlopen(url, timeout=None):
        calls["count"] += 1
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    r = HttpResolver(resolve_keys={"data"}, loader=TextDicLoader, cache=False)
    r.resolve({"data": "https://example.com/a.txt"})
    r.resolve({"data": "https://example.com/a.txt"})
    assert calls["count"] == 2


def test_http_resolver_failure_leaves_string(monkeypatch):
    def fake_urlopen(url, timeout=None):
        raise IOError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    r = HttpResolver(resolve_keys={"data"}, loader=TextDicLoader)
    out = r.resolve({"data": "https://example.com/x.txt"})
    assert out["data"] == "https://example.com/x.txt"


def test_http_resolver_strict_raises(monkeypatch):
    def fake_urlopen(url, timeout=None):
        raise IOError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    r = HttpResolver(resolve_keys={"data"}, loader=TextDicLoader, strict=True)
    with pytest.raises(IOError):
        r.resolve({"data": "https://example.com/x.txt"})


# =========================================================================== #
#  EnvResolver
# =========================================================================== #

def test_env_resolver_substitutes():
    data = {"config": {"api_url": "${API_URL}"}}
    r = EnvResolver(resolve_keys={"api_url"}, env={"API_URL": "https://x.com"})
    out = r.resolve(data)
    assert out["config"]["api_url"] == "https://x.com"


def test_env_resolver_missing_left_as_is():
    data = {"config": {"api_url": "${MISSING}"}}
    r = EnvResolver(resolve_keys={"api_url"}, env={})
    out = r.resolve(data)
    assert out["config"]["api_url"] == "${MISSING}"


def test_env_resolver_key_not_in_resolve_keys():
    data = {"config": {"other": "${API_URL}"}}
    r = EnvResolver(resolve_keys={"api_url"}, env={"API_URL": "https://x.com"})
    out = r.resolve(data)
    assert out["config"]["other"] == "${API_URL}"


def test_env_resolver_multiple_vars():
    data = {"s": "${A}-${B}"}
    r = EnvResolver(resolve_keys={"s"}, env={"A": "1", "B": "2"})
    out = r.resolve(data)
    assert out["s"] == "1-2"


# =========================================================================== #
#  CompositeResolver
# =========================================================================== #

def test_composite_runs_in_order(tmp_path):
    _write(tmp_path / "settings.txt", "x: 1\n")

    file_r = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    env_r = EnvResolver(resolve_keys={"api_url"}, env={"API_URL": "https://x"})

    data = {
        "config": {"data": "settings.txt"},
        "api_url": "${API_URL}",
    }
    composite = CompositeResolver([file_r, env_r])
    out = composite.resolve(data, base_dir=tmp_path)
    assert out["config"]["data"] == {"x": 1}
    assert out["api_url"] == "https://x"


def test_composite_empty():
    r = CompositeResolver([])
    data = {"a": 1}
    assert r.resolve(data) == {"a": 1}


# =========================================================================== #
#  Integration with TextDicLoader.load(resolver=...)
# =========================================================================== #

def test_textdiloader_load_with_resolver(tmp_path):
    _write(tmp_path / "data" / "settings.txt", """
    width: 800
    height: 600
    """)
    _write(tmp_path / "app.txt", """
    config:
        data: "data/settings.txt"
        name: "Main"
    """)

    resolver = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    data = TextDicLoader.load(tmp_path / "app.txt", resolver=resolver)

    assert data["config"]["data"] == {"width": 800, "height": 600}
    assert data["config"]["name"] == "Main"


def test_textdiloader_txt_to_dict_with_resolver(tmp_path):
    _write(tmp_path / "x.txt", "v: 1\n")
    resolver = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)

    text = 'config:\n    data: "x.txt"\n'
    data = TextDicLoader.txt_to_dict(text, resolver=resolver, base_dir=tmp_path)
    assert data["config"]["data"] == {"v": 1}


def test_textdiloader_load_url_untouched(tmp_path):
    _write(tmp_path / "app.txt", """
    icon:
        source: "file://icons/star.png"
        url: "http://example.com/x.png"
    """)
    resolver = FileResolver(resolve_keys={"data"}, loader=TextDicLoader)
    data = TextDicLoader.load(tmp_path / "app.txt", resolver=resolver)
    assert data["icon"]["source"] == "file://icons/star.png"
    assert data["icon"]["url"] == "http://example.com/x.png"


def test_textdiloader_no_resolver(tmp_path):
    _write(tmp_path / "app.txt", 'config:\n    data: "x.txt"\n')
    data = TextDicLoader.load(tmp_path / "app.txt")  # no resolver
    assert data["config"]["data"] == "x.txt"


def test_composite_with_textdiloader_load(tmp_path):
    _write(tmp_path / "settings.txt", "x: 1\n")
    _write(tmp_path / "app.txt", """
    config:
        data: "settings.txt"
    api_url: "${API_URL}"
    """)

    composite = CompositeResolver([
        FileResolver(resolve_keys={"data"}, loader=TextDicLoader),
        EnvResolver(resolve_keys={"api_url"}, env={"API_URL": "https://y"}),
    ])
    data = TextDicLoader.load(tmp_path / "app.txt", resolver=composite)
    assert data["config"]["data"] == {"x": 1}
    assert data["api_url"] == "https://y"