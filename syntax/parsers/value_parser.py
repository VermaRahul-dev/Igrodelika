import ast
import re
from typing import Any
from ..ast.value_section_nodes import ValueDict


class ValueParser:
    """Parser for scalar and composite values (colors, units, code slots, literals)."""

    UNITS = frozenset({
        'dp', 'px', 'pt', 'em', 'rem', '%', 'vh', 'vw', 'sp', 'in', 'cm', 'mm',
    })

    _UNIT_RE = re.compile(r'^(-?\d+(?:\.\d+)?)\s*([a-z%]+)$')
    _HEX_COLOR_RE = re.compile(
        r'^#([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$'
    )

    @classmethod
    def parse(cls, val_str: str, strip_quotes: bool = True) -> Any:
        if not val_str:
            return ""
        s = val_str.strip()
        if not s:
            return ""

        # 1. QUOTED CODE: '{{ ... }}' / "{{ ... }}"
        if (s.startswith("'{{") and s.endswith("}}'")) or \
           (s.startswith('"{{') and s.endswith('}}"')):
            return s

        # 2. CODE SLOT: {{ ... }}
        if s.startswith("{{"):
            return cls._extract_block(s, open_tok="{{", close_tok="}}", wrap_markers=True)

        # 3. MULTILINE TEXT: ''' ... ''' / """ ... """
        if s.startswith("'''") or s.startswith('"""'):
            marker = s[:3]
            inner = cls._extract_block(s, open_tok=marker, close_tok=marker, wrap_markers=False)
            return inner if strip_quotes else s

        # 4. INLINE COMMENTS
        s = cls._strip_inline_comment(s)
        if not s:
            return ""

        # 5. HEX COLOR
        color_candidate = s[1:-1] if cls._is_single_quoted(s) else s
        if color_candidate.startswith('#'):
            parsed_color = cls._parse_hex_color(color_candidate)
            if parsed_color is not None:
                return parsed_color

        # 6. DIMENSION: 100dp / 50%
        m = cls._UNIT_RE.match(s)
        if m and m.group(2) in cls.UNITS:
            num_str, unit = m.group(1), m.group(2)
            num = float(num_str) if ('.' in num_str or 'e' in num_str.lower()) else int(num_str)
            return (num, unit)

        # 7. EMPTY MAPPING: {}
        if s == "{}":
            return ValueDict()

        # 7. INLINE MAPPING: { color: [0.68, 0.74, 0.80, 1.0], tint: #FF0000 }
        if cls._is_single_wrapped_mapping(s):
            inner = s[1:-1].strip()
            if not inner:
                return ValueDict()

            res = ValueDict()
            for pair in cls._split_top_level(inner, ','):
                pair = pair.strip()
                if not pair:
                    continue
                colon_parts = cls._split_top_level(pair, ':')
                if len(colon_parts) < 2:
                    raise SyntaxError(f"Invalid mapping entry inside {{...}}: {pair!r}")
                raw_k = colon_parts[0].strip()
                raw_v = ":".join(colon_parts[1:]).strip()
                k = cls.parse(raw_k, strip_quotes=True)
                v = cls.parse(raw_v, strip_quotes=strip_quotes)
                res[k] = v
            return res

        # 8. LIST / TUPLE: [my1.png, my2.png, 100dp] or (100dp, 0)
        if cls._is_single_wrapped_seq(s):
            is_tuple = s.startswith('(')
            inner = s[1:-1].strip()
            if not inner:
                return () if is_tuple else []

            parts = [p.strip() for p in cls._split_top_level(inner, ',') if p.strip()]
            parsed = [cls.parse(p, strip_quotes=strip_quotes) for p in parts]
            return tuple(parsed) if is_tuple else parsed

        # 9. STANDARD LITERALS & COMMA-SEPARATED LISTS
        return cls._parse_literal(s, strip_quotes)

    @staticmethod
    def _is_single_wrapped_seq(s: str) -> bool:
        """Checks that s is a single [...] or (...) block and not '[1, 2], [3, 4]'."""
        if not ((s.startswith('[') and s.endswith(']')) or (s.startswith('(') and s.endswith(')'))):
            return False
        open_ch, close_ch = s[0], s[-1]
        depth = 0
        in_s = in_d = False
        for i, ch in enumerate(s):
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif not in_s and not in_d:
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
                    if depth == 0 and i < len(s) - 1:
                        return False
        return depth == 0

    @staticmethod
    def _is_single_quoted(s: str) -> bool:
        """Checks that s is a single quoted string and not '"a", "b"'."""
        if len(s) < 2 or s[0] != s[-1] or s[0] not in '"\'':
            return False
        quote = s[0]
        for i in range(1, len(s) - 1):
            if s[i] == quote:
                return False
        return True

    @staticmethod
    def _extract_block(s: str, open_tok: str, close_tok: str, wrap_markers: bool) -> str:
        end_idx = s.rfind(close_tok)
        if end_idx < len(open_tok):
            raise SyntaxError(f"Unclosed {open_tok} block: {s[:40]!r}")
        inner = s[len(open_tok):end_idx]
        tail = s[end_idx + len(close_tok):].strip()
        if tail and not tail.startswith('#'):
            raise SyntaxError(f"Unexpected data or malformed comment after closing token: '{tail}'")
        return f"{open_tok}{inner}{close_tok}" if wrap_markers else inner

    @staticmethod
    def _strip_inline_comment(s: str) -> str:
        if '#' not in s:
            return s
        lines_out: list[str] = []
        for line in s.splitlines():
            in_s = in_d = False
            cut = len(line)
            for i, ch in enumerate(line):
                if ch == "'" and not in_d:
                    in_s = not in_s
                elif ch == '"' and not in_s:
                    in_d = not in_d
                elif ch == '#' and not in_s and not in_d:
                    cut = i
                    break
            cleaned = line[:cut].rstrip()
            if cleaned:
                lines_out.append(cleaned)
        return "\n".join(lines_out).strip()

    @classmethod
    def _parse_hex_color(cls, s: str):
        m = cls._HEX_COLOR_RE.match(s)
        if not m:
            return None
        h = m.group(1)
        if len(h) in (3, 4):
            vals = [int(c * 2, 16) / 255 for c in h]
        else:
            vals = [int(h[i:i+2], 16) / 255 for i in range(0, len(h), 2)]
        if len(vals) == 3:
            vals.append(1.0)
        return tuple(vals)

    @classmethod
    def _parse_literal(cls, s: str, strip_quotes: bool) -> Any:
        if cls._is_single_quoted(s):
            return s[1:-1] if strip_quotes else s

        if ',' in s:
            try:
                return ast.literal_eval(f"[{s}]")
            except (ValueError, SyntaxError):
                parts = [p.strip() for p in cls._split_top_level(s, ',') if p.strip()]
                if len(parts) > 1 or (len(parts) == 1 and s.rstrip().endswith(',')):
                    return [cls.parse(p, strip_quotes=strip_quotes) for p in parts]

        low = s.lower()
        if low == 'true':
            return True
        if low == 'false':
            return False
        if low in ('none', 'null'):
            return None

        try:
            return float(s) if ('.' in s or 'e' in s.lower()) else int(s)
        except ValueError:
            return s

    @staticmethod
    def _split_top_level(s: str, sep: str = ",") -> list[str]:
        parts, buf = [], []
        depth = 0
        in_s = in_d = False
        for ch in s:
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif not in_s and not in_d:
                if ch in "([{":
                    depth += 1
                elif ch in ")]}":
                    depth -= 1
                elif ch == sep and depth == 0:
                    parts.append("".join(buf))
                    buf = []
                    continue
            buf.append(ch)
        parts.append("".join(buf))
        return parts


    @staticmethod
    def _is_single_wrapped_mapping(s: str) -> bool:
        """Checks that s is a single {...} block and not '{a: 1}, {b: 2}'."""
        if not (s.startswith('{') and s.endswith('}')):
            return False
        depth = 0
        in_s = in_d = False
        for i, ch in enumerate(s):
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif not in_s and not in_d:
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0 and i < len(s) - 1:
                        return False
        return depth == 0