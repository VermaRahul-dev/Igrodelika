from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

IGNORED_NAMES: frozenset[str] = frozenset({
    '__pycache__',
    '.git',
    '.idea',
    '.vscode',
    '.pytest_cache',
    '.venv',
    'venv',
    'node_modules',
})

@dataclass(slots=True)
class ProjectNode:
    """Represents a file or directory entry inside the studio project tree."""

    path: Path
    name: str
    is_dir: bool
    depth: int = 0
    expanded: bool = False
    children: list[ProjectNode] = field(default_factory=list)

    @property
    def extension(self) -> str:
        """Return lowercase file suffix including dot (or empty string for dirs)."""
        return '' if self.is_dir else self.path.suffix.lower()

    @classmethod
    def from_directory(
        cls,
        root_dir: Path,
        *,
        expanded_paths: set[Path] | None = None,
        max_depth: int = 8,
    ) -> list[ProjectNode]:
        """Build a hierarchical tree of ``ProjectNode`` entries from ``root_dir``."""
        if not root_dir.exists() or not root_dir.is_dir():
            return []
        expanded = expanded_paths or set()
        return cls._scan_level(root_dir, depth=0, expanded_paths=expanded, max_depth=max_depth)

    @classmethod
    def _scan_level(
        cls,
        directory: Path,
        *,
        depth: int,
        expanded_paths: set[Path],
        max_depth: int,
    ) -> list[ProjectNode]:
        if depth > max_depth:
            return []

        try:
            entries = sorted(
                directory.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return []

        result: list[ProjectNode] = []
        for entry in entries:
            if entry.name.startswith('.') or entry.name in IGNORED_NAMES:
                continue

            is_dir = entry.is_dir()
            is_expanded = is_dir and (entry in expanded_paths)
            children: list[ProjectNode] = []
            if is_dir:
                # Сканируем вложенные элементы заранее, чтобы показывать иконку раскрытия
                children = cls._scan_level(
                    entry,
                    depth=depth + 1,
                    expanded_paths=expanded_paths,
                    max_depth=max_depth,
                )

            result.append(
                cls(
                    path=entry,
                    name=entry.name,
                    is_dir=is_dir,
                    depth=depth,
                    expanded=is_expanded,
                    children=children,
                )
            )
        return result

def flatten_visible_nodes(
    nodes: list[ProjectNode],
    *,
    query: str = '',
) -> list[ProjectNode]:
    """Flatten tree nodes into a visible linear list, filtering by ``query`` if set."""
    needle = query.strip().lower()
    if not needle:
        out: list[ProjectNode] = []
        _collect_expanded(nodes, out)
        return out

    # При поиске показываем все совпавшие файлы плоским списком без учёта свёрнутых папок
    matches: list[ProjectNode] = []
    _collect_matching(nodes, needle, matches)
    return matches

def _collect_expanded(nodes: list[ProjectNode], out: list[ProjectNode]) -> None:
    for node in nodes:
        out.append(node)
        if node.is_dir and node.expanded and node.children:
            _collect_expanded(node.children, out)

def _collect_matching(nodes: list[ProjectNode], needle: str, out: list[ProjectNode]) -> None:
    for node in nodes:
        if needle in node.name.lower():
            out.append(node)
        if node.is_dir and node.children:
            _collect_matching(node.children, needle, out)
