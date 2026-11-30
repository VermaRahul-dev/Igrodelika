from typing import Any
from ..ast.value_section_nodes import SectionDict, ValueDict  
from ..parsers.value_parser import ValueParser


class IndentedSerializer:
    """Stateless serializer converting nested dicts into indentation-based text."""

    @classmethod
    def serialize(cls, data: dict[str, Any], indent_level: int = 0, indent_size: int = 4) -> str:
        lines: list[str] = []
        indent = " " * (indent_size * indent_level)

        for key, value in data.items():
            # 1. Explicit empty value dict: meta: {}
            if isinstance(value, ValueDict) and not value:
                lines.append(f"{indent}{key}: {{}}")

            # 2. Repeated sections (list of dicts or SectionDicts)
            elif isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
                for section in value:
                    lines.append(f"{indent}{key}:")
                    if section:
                        lines.append(cls.serialize(section, indent_level + 1, indent_size))

            # 3. Standard section / nested dict (including empty SectionDict or plain dict)
            elif isinstance(value, dict):
                lines.append(f"{indent}{key}:")
                if value:
                    lines.append(cls.serialize(value, indent_level + 1, indent_size))

            # 4. Scalar or sequence value
            else:
                formatted = cls._format_value(value, indent, indent_size)
                lines.append(f"{indent}{key}: {formatted.lstrip()}")

        return "\n".join(lines)

    @classmethod
    def _format_value(cls, value: Any, indent: str, indent_size: int = 4) -> str:
        # --- list ---
        if isinstance(value, list):
            if value and isinstance(value[0], (list, tuple)):
                inner_indent = indent + (" " * indent_size)
                rows = [f"{inner_indent}{cls._format_inline_seq(row)}," for row in value]
                return "\n".join([f"{indent}[", *rows, f"{indent}]"])
            return f"{indent}{cls._format_inline_seq(value)}"

        # --- tuple ---
        if isinstance(value, tuple):
            if cls._is_color_tuple(value):
                return f"{indent}{cls._format_color(value)}"
            if cls._is_dimension_tuple(value):
                num, unit = value
                return f"{indent}{num}{unit}"
            return f"{indent}{cls._format_inline_seq(value)}"

        # --- str ---
        if isinstance(value, str):
            # code slot: {{ ... }} or quoted '{{ ... }}' / "{{ ... }}"
            if (value.startswith("{{") and value.endswith("}}")) or \
               (value.startswith("'{{") and value.endswith("}}'")) or \
               (value.startswith('"{{') and value.endswith('}}"')):
                return f"{indent}{value}"

            # starts with '#', multiline, or long text
            if value.startswith("#") or "\n" in value or len(value) > 40:
                marker = '"""' if "'''" in value else "'''"
                return f"{indent}{marker}{value}{marker}"

            if value.strip() == "":
                return f'{indent}""'

            if '"' not in value:
                return f'{indent}"{value}"'
            if "'" not in value:
                return f"{indent}'{value}'"

            marker = '"""' if "'''" in value else "'''"
            return f"{indent}{marker}{value}{marker}"

        # --- primitives: int, float, bool, None ---
        return f"{indent}{value}"

    @classmethod
    def _format_inline_seq(cls, seq: list | tuple) -> str:
        """Formats lists/tuples preserving dimensions and colors inside them."""
        items = [cls._format_value(item, "", 0) for item in seq]
        joined = ", ".join(items)
        if isinstance(seq, tuple):
            return f"({joined},)" if len(items) == 1 else f"({joined})"
        return f"[{joined}]"

    @staticmethod
    def _format_color(value: tuple) -> str:
        r, g, b, a = (max(0, min(255, round(c * 255))) for c in value)
        return f'"#{r:02x}{g:02x}{b:02x}{a:02x}"'

    @staticmethod
    def _is_color_tuple(value: tuple) -> bool:
        return (
            isinstance(value, tuple)
            and len(value) == 4
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0.0 <= x <= 1.0 for x in value)
        )

    @staticmethod
    def _is_dimension_tuple(value: tuple) -> bool:
        return (
            isinstance(value, tuple)
            and len(value) == 2
            and isinstance(value[0], (int, float))
            and not isinstance(value[0], bool)
            and isinstance(value[1], str)
            and value[1] in ValueParser.UNITS
        )
