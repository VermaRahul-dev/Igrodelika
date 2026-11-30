from pathlib import Path
from typing import Any, Protocol
from syntax.parsers.indented_parser import IndentedParser

class Resolver(Protocol):
    def resolve(self, data: Any, base_dir=None, visited=None) -> Any: ...


class TextDicLoader:
    """Stateless-загрузчик: чтение с диска + вызов парсера и резолвера."""

    @classmethod
    def load(
        cls,
        file_path: str | Path,
        strip_quotes: bool = True,
        resolver: Resolver | None = None,
    ) -> dict[str, Any]:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Serialization target asset not found: {file_path}")

        content = path.read_text(encoding="utf-8")
        return cls.txt_to_dict(
            content,
            strip_quotes=strip_quotes,
            file_label=str(path),
            resolver=resolver,
            base_dir=path.parent,
        )

    @staticmethod
    def txt_to_dict(
        text_content: str,
        strip_quotes: bool = True,
        file_label: str = "String Stream",
        resolver: Resolver | None = None,
        base_dir: Path | None = None,
    ) -> dict[str, Any]:
        root = IndentedParser.parse(
            text_content,
            strip_quotes=strip_quotes,
            file_label=file_label,
        )

        if resolver is not None:
            root = resolver.resolve(root, base_dir=base_dir or Path.cwd())

        return root
