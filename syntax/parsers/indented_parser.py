from typing import Any, Protocol
from ..ast.value_section_nodes import SectionDict
from .value_parser import ValueParser


class ValueParserProtocol(Protocol):
    @classmethod
    def parse(cls, val_str: str, strip_quotes: bool = True) -> Any: ...


class IndentedParser:
    """Stateless parser for indentation-based text structures."""


    @classmethod
    def parse(
        cls,
        text_content: str,
        strip_quotes: bool = True,
        file_label: str = "String Stream",
        value_parser: ValueParserProtocol = ValueParser,
    ) -> dict[str, Any]:
        root: dict[str, Any] = {}
        if not text_content or not text_content.strip():
            return root

        stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
        lines_list = text_content.splitlines()
        current_idx = 0

        while current_idx < len(lines_list):
            line_num = current_idx + 1
            line = lines_list[current_idx].expandtabs(4)
            stripped_line = line.strip()

            if not stripped_line or stripped_line.startswith('#'):
                current_idx += 1
                continue

            indent = len(line) - len(line.lstrip(' '))

            if ':' not in stripped_line:
                raise SyntaxError(f"Missing ':' separator on line {line_num} in {file_label}")

            key, raw_val = [x.strip() for x in stripped_line.split(':', 1)]
            is_section = (not raw_val) or raw_val.startswith('#')

            val = None
            if not is_section:
                raw_multiline, current_idx = cls._collect_multiline(
                    raw_val, lines_list, current_idx, file_label, line_num
                )
                val = value_parser.parse(raw_multiline, strip_quotes=strip_quotes)

            while stack and stack[-1][0] >= indent:
                stack.pop()

            if not stack:
                raise SyntaxError(f"Indentation error on line {line_num} in {file_label}")

            parent_dict = stack[-1][1]

            if is_section:
                new_node = SectionDict()
                if key in parent_dict:
                    if not isinstance(parent_dict[key], list):
                        parent_dict[key] = [parent_dict[key]]
                    parent_dict[key].append(new_node)
                else:
                    parent_dict[key] = new_node
                stack.append((indent, new_node))
            else:
                parent_dict[key] = val

            current_idx += 1

        return root

    @classmethod
    def _collect_multiline(
        cls, first_line_val: str, lines_list: list[str], current_idx: int,
        file_label: str, start_line_num: int
    ) -> tuple[str, int]:
        s = first_line_val

        # 1. '{{ ... }}' / "{{ ... }}"
        if s.startswith("'{{") or s.startswith('"{{'):
            open_tok = s[:3]
            close_tok = "}}'" if s.startswith("'") else '}}"'
            if close_tok in s[len(open_tok):]:
                return s, current_idx
            return cls._read_until_token(s, close_tok, open_tok, lines_list, current_idx, file_label, start_line_num)

        # 2. {{ ... }}
        if s.startswith("{{"):
            return cls._read_balanced(s, '{', '}', "{{", lines_list, current_idx, file_label, start_line_num)

        # 3. ''' ... ''' / """ ... """
        if s.startswith("'''") or s.startswith('"""'):
            marker = s[:3]
            if s.count(marker) >= 2:
                return s, current_idx
            return cls._read_until_token(s, marker, marker, lines_list, current_idx, file_label, start_line_num)

        # 4. [ ... ]
        if s.startswith("["):
            return cls._read_balanced(s, '[', ']', "[", lines_list, current_idx, file_label, start_line_num)

        return s, current_idx

    @staticmethod
    def _read_until_token(first_val: str, close_tok: str, label_tok: str,
                          lines_list: list[str], current_idx: int,
                          file_label: str, start_line_num: int) -> tuple[str, int]:
        buf = [first_val]
        idx = current_idx
        while idx + 1 < len(lines_list):
            idx += 1
            line = lines_list[idx].rstrip('\n')
            buf.append(line)
            if close_tok in line:
                return "\n".join(buf), idx
        raise SyntaxError(f"Unclosed {label_tok} block starting line {start_line_num} in {file_label}")

    @classmethod
    def _read_balanced(cls, first_val: str, open_ch: str, close_ch: str, label_tok: str,
                       lines_list: list[str], current_idx: int,
                       file_label: str, start_line_num: int) -> tuple[str, int]:
        buf = first_val
        depth = cls._count_delim_depth(buf, open_ch, close_ch)
        idx = current_idx
        while depth > 0:
            if idx + 1 >= len(lines_list):
                raise SyntaxError(f"Unclosed {label_tok} block starting line {start_line_num} in {file_label}")
            idx += 1
            line = lines_list[idx].rstrip('\n')
            buf += "\n" + line
            depth += cls._count_delim_depth(line, open_ch, close_ch)
        if depth != 0:
            raise SyntaxError(f"Unbalanced brackets in {label_tok} block starting line {start_line_num} in {file_label}")
        return buf, idx

    @staticmethod
    def _count_delim_depth(text: str, open_ch: str, close_ch: str) -> int:
        depth = 0
        in_s = in_d = False
        for ch in text:
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif not in_s and not in_d:
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
        return depth
