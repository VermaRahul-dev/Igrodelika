from __future__ import annotations

from pathlib import Path
from font_kit.font_backend import FontBackend
from kivy.core.text import LabelBase

class KivyFontBackend(FontBackend):
    """Kivy implementation of FontBackend using LabelBase."""

    def register(
        self,
        font_name: str,
        path: Path,
        *,
        bold: Path | None = None,
        italic: Path | None = None,
        bold_italic: Path | None = None,
    ) -> None:
        if not path.is_file():
            raise FileNotFoundError(f'Font file not found: {path}')

        kw: dict[str, str] = {'fn_regular': str(path)}
        if bold is not None and bold.is_file():
            kw['fn_bold'] = str(bold)
        if italic is not None and italic.is_file():
            kw['fn_italic'] = str(italic)
        if bold_italic is not None and bold_italic.is_file():
            kw['fn_bolditalic'] = str(bold_italic)

        LabelBase.register(name=font_name, **kw)