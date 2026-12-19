from __future__ import annotations

import importlib.metadata
import importlib.util
import json
from pathlib import Path
from typing import Any, Callable

from .api import STUDIO_API_VERSION, PluginManifest, StudioContext

class PluginManager:
    """Discovers, validates, and loads built-in and third-party studio plugins."""

    def __init__(self, ctx: StudioContext, *, log_fn: Callable[[str, str], None] | None = None) -> None:
        self._ctx = ctx
        self._log = log_fn or (lambda _msg, _lvl='info': None)
        self._manifests: dict[str, PluginManifest] = {}
        self._disabled_ids: set[str] = set()

    @property
    def manifests(self) -> list[PluginManifest]:
        return list(self._manifests.values())

    def set_disabled_plugins(self, disabled_ids: set[str]) -> None:
        self._disabled_ids = set(disabled_ids)

    def register_builtin(
        self,
        plugin_id: str,
        name: str,
        register_fn: Callable[[StudioContext], None],
        *,
        version: str = '1.0.0',
        description: str = '',
    ) -> bool:
        manifest = PluginManifest(
            plugin_id=plugin_id,
            name=name,
            version=version,
            api_version=STUDIO_API_VERSION,
            author='Igrodelika',
            description=description,
            builtin=True,
        )
        self._manifests[plugin_id] = manifest
        try:
            register_fn(self._ctx)
            return True
        except Exception as exc:
            self._log(f'Ошибка инициализации встроенного плагина {name!r}: {exc}', 'error')
            return False

    def load_directory(self, plugins_dir: Path) -> int:
        """Scan `plugins_dir/*/plugin.json` and load enabled third-party plugins."""
        if not plugins_dir.exists() or not plugins_dir.is_dir():
            return 0

        loaded = 0
        for child in sorted(plugins_dir.iterdir()):
            if not child.is_dir():
                continue
            manifest_path = child / 'plugin.json'
            if not manifest_path.is_file():
                continue

            manifest = self._parse_manifest(manifest_path, child)
            if manifest is None:
                continue

            self._manifests[manifest.plugin_id] = manifest
            if manifest.plugin_id in self._disabled_ids:
                self._log(f'Плагин {manifest.name!r} отключён в настройках.', 'info')
                continue

            if not self._is_api_compatible(manifest.api_version):
                self._log(
                    f'Плагин {manifest.name!r} требует API {manifest.api_version} (текущий {STUDIO_API_VERSION}).',
                    'warning',
                )
                continue

            if self._load_plugin_module(manifest):
                loaded += 1

        return loaded

    def load_entry_points(self, group: str = 'igrodelika.studio_plugins') -> int:
        """Discover plugins installed via Python package entry_points."""
        loaded = 0
        try:
            eps = importlib.metadata.entry_points(group=group)
        except Exception:
            return 0

        for ep in eps:
            pid = f'ep.{ep.name}'
            manifest = PluginManifest(
                plugin_id=pid,
                name=ep.name,
                api_version=STUDIO_API_VERSION,
                builtin=False,
            )
            self._manifests[pid] = manifest
            if pid in self._disabled_ids:
                continue
            try:
                register_fn = ep.load()
                if callable(register_fn):
                    register_fn(self._ctx)
                    loaded += 1
                    self._log(f'Подключён пакетный плагин: {ep.name}', 'info')
            except Exception as exc:
                self._log(f'Ошибка загрузки entry_point {ep.name!r}: {exc}', 'error')
        return loaded

    def _parse_manifest(self, manifest_path: Path, root_dir: Path) -> PluginManifest | None:
        try:
            raw: dict[str, Any] = json.loads(manifest_path.read_text(encoding='utf-8'))
            pid = str(raw.get('id') or root_dir.name).strip()
            return PluginManifest(
                plugin_id=pid,
                name=str(raw.get('name') or pid),
                version=str(raw.get('version') or '0.1.0'),
                api_version=str(raw.get('api_version') or STUDIO_API_VERSION),
                author=str(raw.get('author') or ''),
                description=str(raw.get('description') or ''),
                entry=str(raw.get('entry') or 'plugin.py'),
                root_dir=root_dir,
                builtin=False,
            )
        except Exception as exc:
            self._log(f'Некорректный манифест {manifest_path}: {exc}', 'error')
            return None

    def _load_plugin_module(self, manifest: PluginManifest) -> bool:
        if manifest.root_dir is None:
            return False
        entry_path = manifest.root_dir / manifest.entry
        if not entry_path.is_file():
            self._log(f'Не найден файл входа {entry_path} для плагина {manifest.name!r}.', 'error')
            return False

        mod_name = f'_igrodelika_plugin_{manifest.plugin_id.replace(".", "_")}'
        try:
            spec = importlib.util.spec_from_file_location(mod_name, str(entry_path))
            if spec is None or spec.loader is None:
                return False
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            register_fn = getattr(module, 'register', None)
            if not callable(register_fn):
                self._log(f'В {entry_path.name} отсутствует функция register(ctx).', 'error')
                return False
            register_fn(self._ctx)
            self._log(f'Загружен плагин: {manifest.name} v{manifest.version}', 'info')
            return True
        except Exception as exc:
            self._log(f'Ошибка выполнения плагина {manifest.name!r}: {exc}', 'error')
            return False

    @staticmethod
    def _is_api_compatible(plugin_api: str) -> bool:
        try:
            p_major = int(str(plugin_api).split('.')[0])
            s_major = int(STUDIO_API_VERSION.split('.')[0])
            return p_major == s_major
        except Exception:
            return False

