from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .text_dic_loader import TextDicLoader
from .text_dic_saver import TextDicSaver


class TextAssetIO:
    """Низкоуровневое чтение и запись файлов ассетов (.json и отступной формат)."""

    @staticmethod
    def load(path: str | Path) -> dict[str, Any]:
        """Читает файл ассета (.json или TextDic) и возвращает словарь."""
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"Asset file not found: {path}")

        if path.suffix.lower() == '.json':
            data = json.loads(path.read_text(encoding='utf-8'))
        else:
            data = TextDicLoader.load(path)

        if not isinstance(data, dict):
            raise ValueError(
                f"Asset file {path} must parse to a dict, got {type(data).__name__}"
            )
        return data

    @staticmethod
    def save(data: dict[str, Any], path: str | Path) -> Path:
        """Сохраняет словарь ассета на диск (создаёт родительские папки при необходимости)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.suffix.lower() == '.json':
            path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding='utf-8',
            )
        else:
            TextDicSaver.save(data, path)

        return path

__all__ = [
    "TextAssetIO",
]
