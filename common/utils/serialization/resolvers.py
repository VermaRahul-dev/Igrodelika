"""
Resolvers for TextDicLoader.

A resolver is a callable object with .resolve(data, base_dir, visited) -> data.
It walks nested dicts/lists, finds values whose key is in `resolve_keys`,
and replaces them with fetched/parsed content.

Built-in resolvers:
    BaseResolver       — abstract base class
    FileResolver       — local files (file:// or plain relative/absolute path)
    HttpResolver       — HTTP(S) URLs (parsed as text format if suffix matches)
    EnvResolver        — ${ENV_VAR} substitution inside strings
    CompositeResolver  — runs several resolvers in sequence

Custom resolvers:
    Just subclass BaseResolver and implement .resolve().
    Or pass any object with .resolve() (duck typing works too).

Usage:
    from common.utils.serialization import TextDicLoader
    from common.utils.serialization.resolvers import FileResolver, CompositeResolver

    resolver = FileResolver(resolve_keys={"config", "data"}, loader=TextDicLoader)
    data = TextDicLoader.load("app.txt", resolver=resolver)
"""
from __future__ import annotations

import logging
import os
import re
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable, Optional, Set

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
#  Constants
# --------------------------------------------------------------------------- #

_URL_PREFIXES = ("http://", "https://", "ftp://", "data:")
_FILE_PREFIX = "file://"
_PARSEABLE_SUFFIXES = (".txt", ".ui", ".tpl", ".scr")


# --------------------------------------------------------------------------- #
#  BaseResolver (ABC)
# --------------------------------------------------------------------------- #

class BaseResolver(ABC):
    """
    Abstract base class for all resolvers.

    Subclass and implement .resolve() to create a custom resolver.

    Contract:
        resolve(data, base_dir=None, visited=None) -> data
            - data:      nested dict / list / scalar (already parsed)
            - base_dir:  directory for relative paths (optional)
            - visited:   set of already-resolved identifiers (cycle guard)
    """

    @abstractmethod
    def resolve(
        self,
        data: Any,
        base_dir: Optional[Path] = None,
        visited: Optional[Set[str]] = None,
    ) -> Any:
        ...


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _is_url(value: str) -> bool:
    return any(value.startswith(p) for p in _URL_PREFIXES)


def _walk(data: Any) -> Any:
    """
    Default recursive walker for dicts/lists (returns non-resolved leaves as-is).
    Subclasses can use this and override _resolve_value logic.
    """
    if isinstance(data, dict):
        return dict(data)
    if isinstance(data, list):
        return list(data)
    return data


# --------------------------------------------------------------------------- #
#  FileResolver
# --------------------------------------------------------------------------- #

class FileResolver(BaseResolver):
    """
    Resolves local file references.

    A value is treated as a file reference if:
        - its key is in `resolve_keys`
        - it's a string
        - it doesn't look like a URL (http://, https://, data:, ftp://)
        - `file://` prefix is stripped if present
        - the file exists (relative to base_dir, or absolute)
        - loaded successfully via the injected loader

    On missing file or load failure: value is left as-is (string).
    Set strict=True to raise instead.

    Cycle detection: absolute paths are tracked in `visited`.
    """

    def __init__(
        self,
        resolve_keys: Iterable[str],
        loader=None,                 # object with .load(path) or .txt_to_dict(text)
        encoding: str = "utf-8",
        strict: bool = False,
    ):
        self.resolve_keys: Set[str] = set(resolve_keys)
        self.loader = loader
        self.encoding = encoding
        self.strict = strict

    # ------------------------------------------------------------------ #

    def resolve(
        self,
        data: Any,
        base_dir: Optional[Path] = None,
        visited: Optional[Set[str]] = None,
    ) -> Any:
        if visited is None:
            visited = set()
        if base_dir is None:
            base_dir = Path.cwd()

        if isinstance(data, dict):
            return {
                k: self._resolve_value(k, v, base_dir, visited)
                for k, v in data.items()
            }
        if isinstance(data, list):
            return [self.resolve(item, base_dir, visited) for item in data]
        return data

    # ------------------------------------------------------------------ #

    def _resolve_value(
        self,
        key: str,
        value: Any,
        base_dir: Path,
        visited: Set[str],
    ) -> Any:
        # key not in resolve_keys -> recurse
        if key not in self.resolve_keys:
            return self.resolve(value, base_dir, visited)

        # not a string -> recurse
        if not isinstance(value, str):
            return self.resolve(value, base_dir, visited)

        # URL -> skip
        if _is_url(value):
            return value

        # strip file:// prefix
        path_str = value[len(_FILE_PREFIX):] if value.startswith(_FILE_PREFIX) else value

        # resolve path
        path = Path(path_str)
        if not path.is_absolute():
            path = base_dir / path
        path = path.resolve()

        # file doesn't exist -> leave as string (or raise)
        if not path.is_file():
            if self.strict:
                raise FileNotFoundError(f"FileResolver: file not found: {path}")
            logger.debug("FileResolver: not a file, left as string: %r", value)
            return value

        # cycle detection
        path_key = str(path)
        if path_key in visited:
            raise ValueError(f"Circular file reference: {path}")

        # loader required
        if self.loader is None:
            raise RuntimeError("FileResolver: no loader injected")

        logger.debug("FileResolver: loading %r", path)
        try:
            loaded = self.loader.load(path)
        except Exception as exc:
            if self.strict:
                raise
            logger.warning("FileResolver: failed to load %r: %s", path, exc)
            return value

        # recursively resolve inside
        new_visited = visited | {path_key}
        return self.resolve(loaded, base_dir=path.parent, visited=new_visited)


# --------------------------------------------------------------------------- #
#  HttpResolver
# --------------------------------------------------------------------------- #

class HttpResolver(BaseResolver):
    """
    Resolves HTTP(S) URL references.

    A value is treated as a URL reference if:
        - its key is in `resolve_keys`
        - it's a string starting with http:// or https://

    If the URL ends with a parseable suffix (.txt / .ui / .tpl / .scr) and
    a loader is injected, the content is parsed via loader.txt_to_dict().
    Otherwise the raw text is returned as string.

    Optional in-memory cache (cache=True by default).
    """

    def __init__(
        self,
        resolve_keys: Iterable[str],
        loader=None,
        timeout: float = 10.0,
        cache: bool = True,
        strict: bool = False,
    ):
        self.resolve_keys: Set[str] = set(resolve_keys)
        self.loader = loader
        self.timeout = timeout
        self.cache = cache
        self.strict = strict
        self._cache: dict[str, Any] = {}

    # ------------------------------------------------------------------ #

    def resolve(
        self,
        data: Any,
        base_dir: Optional[Path] = None,
        visited: Optional[Set[str]] = None,
    ) -> Any:
        if visited is None:
            visited = set()

        if isinstance(data, dict):
            return {
                k: self._resolve_value(k, v, base_dir, visited)
                for k, v in data.items()
            }
        if isinstance(data, list):
            return [self.resolve(item, base_dir, visited) for item in data]
        return data

    # ------------------------------------------------------------------ #

    def _resolve_value(
        self,
        key: str,
        value: Any,
        base_dir: Optional[Path],
        visited: Set[str],
    ) -> Any:
        if key not in self.resolve_keys or not isinstance(value, str):
            return self.resolve(value, base_dir, visited)

        if not value.startswith(("http://", "https://")):
            return self.resolve(value, base_dir, visited)

        url = value

        if url in visited:
            raise ValueError(f"Circular URL reference: {url}")

        if self.cache and url in self._cache:
            return self._cache[url]

        logger.debug("HttpResolver: fetching %r", url)
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            if self.strict:
                raise
            logger.warning("HttpResolver: failed to fetch %r: %s", url, exc)
            return url

        # parse if parseable suffix and loader is available
        parsed: Any = raw
        if self.loader is not None and url.lower().endswith(_PARSEABLE_SUFFIXES):
            try:
                parsed = self.loader.txt_to_dict(raw, file_label=url)
            except Exception as exc:
                if self.strict:
                    raise
                logger.warning("HttpResolver: failed to parse %r: %s", url, exc)

        # recursively resolve inside
        new_visited = visited | {url}
        resolved = self.resolve(parsed, base_dir, new_visited)

        if self.cache:
            self._cache[url] = resolved
        return resolved


# --------------------------------------------------------------------------- #
#  EnvResolver
# --------------------------------------------------------------------------- #

class EnvResolver(BaseResolver):
    """
    Resolves ${ENV_VAR} placeholders inside strings.

    A value is processed if:
        - its key is in `resolve_keys`
        - it's a string containing ${VAR}

    Missing env vars are left as-is (e.g. "${NOT_SET}").
    """

    _PATTERN = re.compile(r"\$\{(\w+)\}")

    def __init__(
        self,
        resolve_keys: Iterable[str],
        env: Optional[dict] = None,
    ):
        self.resolve_keys: Set[str] = set(resolve_keys)
        self.env = env if env is not None else os.environ

    # ------------------------------------------------------------------ #

    def resolve(
        self,
        data: Any,
        base_dir: Optional[Path] = None,
        visited: Optional[Set[str]] = None,
    ) -> Any:
        if isinstance(data, dict):
            return {
                k: self._resolve_value(k, v)
                for k, v in data.items()
            }
        if isinstance(data, list):
            return [self.resolve(item) for item in data]
        return data

    def _resolve_value(self, key: str, value: Any) -> Any:
        if key not in self.resolve_keys or not isinstance(value, str):
            return self.resolve(value)

        def repl(m):
            return self.env.get(m.group(1), m.group(0))

        return self._PATTERN.sub(repl, value)


# --------------------------------------------------------------------------- #
#  CompositeResolver
# --------------------------------------------------------------------------- #

class CompositeResolver(BaseResolver):
    """
    Runs several resolvers in sequence.

    Each resolver processes the output of the previous one.
    Use this when you need file + HTTP + env resolution together:

        resolver = CompositeResolver([
            FileResolver(resolve_keys={"config"}, loader=TextDicLoader),
            HttpResolver(resolve_keys={"remote"}, loader=TextDicLoader),
            EnvResolver(resolve_keys={"api_url"}),
        ])
    """

    def __init__(self, resolvers: Iterable[BaseResolver]):
        self.resolvers = list(resolvers)

    def resolve(
        self,
        data: Any,
        base_dir: Optional[Path] = None,
        visited: Optional[Set[str]] = None,
    ) -> Any:
        if visited is None:
            visited = set()
        for resolver in self.resolvers:
            data = resolver.resolve(data, base_dir, visited)
        return data