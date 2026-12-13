from __future__ import annotations

from abc import ABC
from pathlib import Path

class FontBackend(ABC):
    """Abstract font registration backend."""

    def register(
        self,
        font_name: str,
        path: Path,
        *,
        bold: Path | None = None,
        italic: Path | None = None,
        bold_italic: Path | None = None,
    ) -> None:
        raise NotImplementedError
