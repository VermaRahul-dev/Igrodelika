from __future__ import annotations

from collections.abc import Iterable
import os
from pathlib import Path
import sys


class AssetPathResolver:
    """
    Resolves asset names/paths across search directories, extensions, locales,
    and screen/density qualifiers with PyInstaller support and directory indexing.
    """

    DEFAULT_ROOTS: tuple[str, ...] = ('assets', 'resources')

    EXTS_BY_KIND: dict[str, tuple[str, ...]] = {
        # Game & media
        'music':      ('.ogg', '.mp3', '.flac', '.wav'),
        'sfx':        ('.wav', '.ogg', '.mp3'),
        'textures':   ('.atlas', '.png', '.jpg', '.jpeg', '.webp', '.9.png'),
        'animations': ('.anim', '.json', '.txt'),
        'levels':     ('.json', '.lvl', '.map', '.txt'),
        'lang':       ('.json', '.lang', '.txt'),
        'tilesets':    ('.tileset', '.json', '.txt'),
        'tilemaps':    ('.tilemap','.json', '.txt'),
        'worlds': ('.world', '.json', '.txt'),
        'object_types': ('.object', '.prefab', '.json', '.txt'),
        # 3d
        'models': ('.obj', '.glb'),
        'animations3d': ('.glb',),
        'shaders': ('.shader', '.vert', '.frag', '.glsl'),
        # UI & theming
        'themes':     ('.theme', '.json', '.txt'),
        'styles':     ('.style', '.json', '.txt'),
        'menus':      ('.menu', '.json', '.txt'),
        'fonts':      ('.ttf', '.otf'),
        'icons':      ('.png', '.svg', '.jpg', '.jpeg', '.webp'),
        'images':     ('.png', '.jpg', '.jpeg', '.webp', '.9.png'),
    }

    SCREEN_QUALIFIED_KINDS: frozenset[str] = frozenset({'textures', 'images', 'icons'})

    shared: 'AssetPathResolver | None' = None

    def __init__(
        self,
        roots: Iterable[str | Path] | None = None,
        extra_paths: dict[str, Iterable[str | Path]] | None = None,
        project_root: str | Path | None = None,
        lang: str | None = None,
        screen: str | None = None,
        density: str | None = None,
    ):
        self._roots: list[Path] = [
            Path(r) for r in (roots if roots is not None else self.DEFAULT_ROOTS)
        ]
        self._project_root: Path = (
            Path(project_root).resolve()
            if project_root is not None
            else Path(__file__).resolve().parents[2]
        )

        self.lang: str | None = lang
        self.screen: str | None = screen
        self.density: str | None = density

        self._search_paths: dict[str, list[Path]] = {
            kind: [root / kind for root in self._roots]
            for kind in self.EXTS_BY_KIND
        }

        # Индекс файлов по директориям: { Path('/.../assets/sfx/ru'): {'voice.wav': Path(...)} }
        # None означает, что директория проверена и на диске её не существует
        self._dir_index: dict[Path, dict[str, Path] | None] = {}

        if extra_paths:
            for kind, paths in extra_paths.items():
                self._search_paths.setdefault(kind, [])[:0] = [Path(p) for p in paths]

    @classmethod
    def default(cls) -> 'AssetPathResolver':
        """Return the shared resolver instance, creating a default one lazily."""
        if cls.shared is None:
            cls.shared = cls()
        return cls.shared

    def invalidate_cache(self) -> None:
        """Clear indexed directory contents (call after user adds new tutorials/mods at runtime)."""
        self._dir_index.clear()

    @staticmethod
    def _get_frozen_anchors() -> list[Path]:
        """Return PyInstaller anchors: external .exe dir first (user data), then internal _MEIPASS."""
        if not getattr(sys, 'frozen', False):
            return []
        anchors: list[Path] = []
        # 1. Папка рядом с .exe (пользовательские туториалы, моды, оверрайды)
        if sys.executable:
            try:
                anchors.append(Path(sys.executable).resolve().parent)
            except OSError:
                pass
        # 2. Вшитые ресурсы внутри сборки PyInstaller
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            try:
                anchors.append(Path(meipass).resolve())
            except OSError:
                pass
        return anchors

    @staticmethod
    def _get_entry_dir() -> Path | None:
        """Return the directory of the main entry-point script, if running a .py file."""
        if getattr(sys, 'frozen', False):
            return None
        main_mod = sys.modules.get('__main__')
        main_file = getattr(main_mod, '__file__', None)
        if main_file:
            try:
                p = Path(main_file).resolve()
                if p.suffix == '.py':
                    return p.parent
            except OSError:
                pass
        if sys.argv and sys.argv[0]:
            try:
                p = Path(sys.argv[0]).resolve()
                if p.suffix == '.py' and p.is_file():
                    return p.parent
            except OSError:
                pass
        return None

    def _get_base_anchors(self) -> list[Path]:
        """Return ordered unique base anchors for resolving relative search paths."""
        raw_candidates: list[Path | None] = [
            *self._get_frozen_anchors(),
            self._get_entry_dir(),
            Path.cwd().resolve(),
            # В frozen-сборке _project_root указывает внутрь _MEIPASS, поэтому не добавляем его в конец
            None if getattr(sys, 'frozen', False) else self._project_root,
        ]
        anchors: list[Path] = []
        for candidate in raw_candidates:
            if candidate is not None and candidate not in anchors:
                anchors.append(candidate)
        return anchors

    def _scan_dir(self, folder: Path) -> dict[str, Path] | None:
        """Index files inside `folder` once using os.scandir and cache the result."""
        if folder in self._dir_index:
            return self._dir_index[folder]

        if not folder.is_dir():
            self._dir_index[folder] = None
            return None

        entries: dict[str, Path] = {}
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    if entry.is_file():
                        # Ключ в нижнем регистре защищает от проблем с регистром на Linux/Android
                        entries[entry.name.lower()] = Path(entry.path)
        except OSError:
            self._dir_index[folder] = None
            return None

        self._dir_index[folder] = entries
        return entries

    def set_paths(self, kind: str, paths: Iterable[str | Path]) -> None:
        """Replace search directories for a specific asset kind."""
        self._search_paths[kind] = [Path(p) for p in paths]

    def prepend_paths(
        self,
        base_dir: str | Path,
        kinds: Iterable[str] | None = None,
    ) -> None:
        """Prepend app/demo-local asset directories so they take priority over global ones."""
        base_dir = Path(base_dir).resolve()
        target_kinds = tuple(kinds) if kinds is not None else tuple(self.EXTS_BY_KIND.keys())
        for kind in target_kinds:
            local_dirs = [base_dir / root / kind for root in self._roots]
            self._search_paths.setdefault(kind, [])[:0] = local_dirs

    def get_paths(self, kind: str) -> list[Path]:
        """Return configured search directories for `kind`."""
        return list(self._search_paths.get(kind, []))

    def _expand_qualifiers(self, base_dir: Path, kind: str) -> list[Path]:
        """Build ordered candidate subdirectories inside `base_dir` based on screen, density, and lang."""
        variants: list[Path] = []

        if kind in self.SCREEN_QUALIFIED_KINDS:
            if self.screen and self.density:
                variants.append(base_dir / f"{self.screen}-{self.density}")
            if self.screen:
                variants.append(base_dir / self.screen)
            if self.density:
                variants.append(base_dir / self.density)

        if self.lang:
            variants.append(base_dir / self.lang)
            if '_' in self.lang or '-' in self.lang:
                short_lang = self.lang.replace('-', '_').split('_')[0]
                if short_lang and short_lang != self.lang:
                    variants.append(base_dir / short_lang)

        variants.append(base_dir)
        return variants

    def _iter_candidate_dirs(self, kind: str) -> list[Path]:
        """Expand all configured search paths with anchors and qualifiers."""
        base_anchors = self._get_base_anchors()
        result: list[Path] = []

        for search_dir in self._search_paths.get(kind, []):
            anchored_dirs = (
                [search_dir]
                if search_dir.is_absolute()
                else [anchor / search_dir for anchor in base_anchors]
            )
            for d in anchored_dirs:
                result.extend(self._expand_qualifiers(d, kind))
        return result

    def resolve(self, kind: str, path_or_name: str | Path) -> Path:
        """Resolve an existing asset path by explicit path or stem name."""
        p = Path(path_or_name)
        if p.is_file():
            return p

        exts = self.EXTS_BY_KIND.get(kind, ())
        # Учитываем составные расширения вроде '.9.png'
        lower_name = p.name.lower()
        has_valid_ext = any(lower_name.endswith(ext) for ext in exts)

        if has_valid_ext:
            candidate_names = [lower_name]
        else:
            stem = str(path_or_name).lower()
            candidate_names = [f'{stem}{ext}' for ext in exts] + [lower_name]

        # Поддержка вложенных относительных путей вроде resolve('textures', 'ui/button')
        parent_rel = p.parent if p.parent != Path('.') else None

        for d in self._iter_candidate_dirs(kind):
            target_dir = d / parent_rel if parent_rel else d
            indexed_files = self._scan_dir(target_dir)
            if not indexed_files:
                continue
            for fname in candidate_names:
                found = indexed_files.get(fname)
                if found is not None:
                    return found

        raise FileNotFoundError(
            f"Asset {path_or_name!r} of kind {kind!r} not found "
            f"(lang={self.lang!r}, screen={self.screen!r}, density={self.density!r}). "
            f"Searched: {[str(d) for d in self._search_paths.get(kind, [])]}"
        )

    def find(self, kind: str, path_or_name: str | Path) -> Path | None:
        """Same as resolve(), but returns None instead of raising FileNotFoundError."""
        try:
            return self.resolve(kind, path_or_name)
        except FileNotFoundError:
            return None

    def list_assets(self, kind: str) -> list[str]:
        """Return sorted unique file stems available on disk for `kind`."""
        exts = self.EXTS_BY_KIND.get(kind, ())
        found: set[str] = set()

        for folder in self._iter_candidate_dirs(kind):
            indexed_files = self._scan_dir(folder)
            if not indexed_files:
                continue
            for fname_lower, real_path in indexed_files.items():
                if not exts or any(fname_lower.endswith(ext) for ext in exts):
                    # Корректно отрезаем даже составное расширение '.9.png'
                    stem = real_path.name
                    for ext in exts:
                        if fname_lower.endswith(ext):
                            stem = stem[:-len(ext)]
                            break
                    found.add(stem)
        return sorted(found)

    def resolve_save_path(self, kind: str, path_or_name: str | Path, fmt: str) -> Path:
        """Build a target file path for saving an asset (defaults to external exe/project dir)."""
        p = Path(path_or_name)
        if p.suffix and (p.is_absolute() or p.parent != Path('.')):
            return p
        exts = self.EXTS_BY_KIND.get(kind, ())
        if p.suffix.lower() in exts:
            return p
        search_dirs = self._search_paths.get(kind, [])
        if not search_dirs:
            raise ValueError(f"No search paths configured for {kind!r}; pass an explicit path.")
        base_dir = search_dirs[0]
        if not base_dir.is_absolute():
            # При сохранении в frozen-сборке пишем рядом с .exe, а не во временную папку
            anchors = self._get_base_anchors()
            if anchors:
                base_dir = anchors[0] / base_dir
        return base_dir / f'{path_or_name}.{fmt}'


__all__ = [
    "AssetPathResolver",
]
