from pathlib import Path
from typing import Any, Union
from syntax.codegen.indented_serializer import IndentedSerializer  # поправьте путь импорта при необходимости


class TextDicSaver:
    """Stateless saver: writes serialized dictionary data to disk."""

    @classmethod
    def save(
        cls,
        data: dict[str, Any],
        file_path: Union[str, Path],
        indent_level: int = 0,
        indent_size: int = 4,
    ) -> None:
        """
        Generates custom text format from the dictionary data
        and directly dumps it as a physical file on the disk.

        Args:
            data: nested dict
            file_path: output file path
            indent_level: initial indentation level (number of indent_size blocks)
            indent_size: number of spaces per level (default 4)
        """
        text_content = cls.dict_to_txt(data, indent_level, indent_size)

        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text_content + "\n", encoding="utf-8")

    @staticmethod
    def dict_to_txt(
        data: dict[str, Any],
        indent_level: int = 0,
        indent_size: int = 4,
    ) -> str:
        """
        Universal recursive method. Converts any nested Python dictionary
        into a structured string.

        Args:
            data: nested dict
            indent_level: initial indentation level
            indent_size: number of spaces per level (default 4)
        """
        return IndentedSerializer.serialize(data, indent_level, indent_size)
