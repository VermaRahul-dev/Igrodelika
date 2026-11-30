from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from common.ast.enums import *
from common.ast.types import *


class BaseHelper:
    """
    Generic C-like language strategy.

    Defaults model a "pseudo-C-like" language: most common C-family operators
    are enabled, and the word operators ``or`` / ``and`` / ``not`` are also
    accepted as aliases of ``||`` / ``&&`` / ``!`` (ISO C++ allows this).

    Concrete language helpers must explicitly narrow or extend this baseline:
      * ``disable_word_operators()`` — for languages where ``or``/``and``/``not``
        are not operators (Java, JS, Kotlin, Swift).
      * add language-specific operators (``to``, ``..``, ``??``, ...) — Kotlin, Swift.
    """

    def __init__(self) -> None:
        self.access_operators: Set[str] = {".", "->", "::"}
        self.supports_new_operator: bool = False   # Java/C++/JS — True
        # ------------------------------------------------------------------
        # Precedence table (generic C-like baseline, C++ operator precedence)
        # ------------------------------------------------------------------
        self.precedence_table: Dict[str, int] = {
            '=': 1, ':=': 1,
            'or': 2, '||': 2,
            'and': 3, '&&': 3,
            'xor': 4, '^': 4,
            '|': 4,
            '&': 6,
            '==': 7, '!=': 7,
            '<': 8, '<=': 8, '>': 8, '>=': 8,
            '<<': 9, '>>': 9,
            '+': 10, '-': 10,
            '*': 11, '/': 11, '%': 11,
            '**': 12,
            '!': 13, '~': 13, 'not': 13,
           '(': 14,
            '[': 14,   # subscript
            '.': 15, '->': 15, '::': 15,
            '++': 15, '--': 15,
            ',': 0, ')': 0, ']': 0, '}': 0, ':': 0,
        }

        # ------------------------------------------------------------------
        # Symbolic infix operators
        # ------------------------------------------------------------------
        self.infix_operators: Set[str] = {
            '+', '-', '*', '/', '%', '**',
            '=', ':=',
            '==', '!=', '<', '<=', '>', '>=',
            '&&', '||', '&', '|', '^', '<<', '>>',
        }

        # ------------------------------------------------------------------
        # Word operators (pseudo-C-like baseline: enabled)
        # ------------------------------------------------------------------
        self.word_infix_operators: Set[str] = {'or', 'and', 'xor'}
        self.word_prefix_operators: Set[str] = {'not'}

        # ------------------------------------------------------------------
        # Right-associative operators
        # ------------------------------------------------------------------
        self.right_associative_operators: Set[str] = {'=', ':=', '**'}

        # ------------------------------------------------------------------
        # Multi-char operator tables
        # ------------------------------------------------------------------
        self.two_char_operators: Set[str] = {
            ":=", "==", "!=", "<=", ">=", "&&", "||",
            "->", "::", "<<", ">>", "++", "--", "**",
        }
        self.three_char_operators: Set[str] = set()

        # ------------------------------------------------------------------
        # Language vocabulary
        # ------------------------------------------------------------------
        self.specifiers: Set[str] = {
            "public", "private", "protected", "static", "final",
            "inline", "virtual", "extern", "volatile", "const", "val", "var",
        }

        self.method_keywords: Set[str] = {"def", "fun", "func", "function"}
        self.class_keywords: Set[str] = {"class", "interface", "struct"}

        self.workflow: Set[str] = {
            "if", "else", "while", "do", "for", "return", "break",
            "continue", "switch", "case", "default", "try", "catch", "throw",
        }

        self.primitive_types: Set[str] = {
            "int", "float", "double", "string", "bool", "boolean",
            "void", "char", "long",
        }

        # ------------------------------------------------------------------
        # Cross-language declarative flags (replaces "self.lang == ...")
        # ------------------------------------------------------------------
        self.supports_generics: bool = True
        self.supports_traditional_c_for: bool = True
        self.supports_type_constructors: bool = True   # std::map<..>{..}, Point(..)
        self.supports_expression_body: bool = False    # Kotlin: fun f() = expr

        self.brackets_are_dicts: bool = False          # Swift: [k: v]
        self.dict_uses_pair_braces: bool = False       # C++: {{k, v}, ...}
        self.type_first_params: bool = True            # C++/Java: int speed
        self.return_type_separators: Set[str] = {"->"}
        self.foreach_collection_boundary: Optional[str] = None
        self.allows_incomplete_block: bool = False     # Swift: EOF without '}'

        self.has_indentation: bool = False
        # Инфраструктура отступов (задел на будущее; в текущем
        # _parse_indented_block не используется — оно сравнивает measure_indent).
        self._indent_stack: List[int] = [0]
        self._at_line_start: bool = True
        self._indent_unit: int = 4

        self.has_code_block_braces: bool = True
        self.requires_parenthesized_condition: bool = True

        # ------------------------------------------------------------------
        # Call factories (transformed by transform_call_node)
        # ------------------------------------------------------------------
        self.list_factories: Set[str] = set()
        self.tuple_factories: Set[str] = set()
        self.dict_factories: Set[str] = set()
        self.range_factories: Set[str] = set()

        self.condition_boundary_char: Optional[str] = None
        self.supports_python_class_body: bool = False

        self.enum_keywords: Set[str] = {"enum"}             # `enum` везде
        self.enum_case_keyword: str = None
        self.uses_implicit_self_as_first_param: bool = False
        self.implicit_self_names: Set[str] = {"self", "cls"}


    # ======================================================================
    # Whitespace / comment skipping
    # ======================================================================
    def skip_whitespaces(self, source_code: str, pos: int) -> int:
        while pos < len(source_code) and source_code[pos].isspace():
            pos += 1
        return pos

    def skip_comments_and_whitespaces(self, source_code: str, pos: int) -> int:
        while pos < len(source_code):
            start_pos = pos
            pos = self.skip_whitespaces(source_code, pos)

            token_data = self.match_token(source_code, pos, refine=False)
            if token_data:
                _, token_role, next_pos = token_data
                if token_role == "comment":
                    pos = next_pos

            if pos == start_pos:
                break
        return pos

    # ======================================================================
    # Indentation utilities (for indentation-based languages like Python)
    # ======================================================================
    def measure_indent(self, source_code: str, pos: int) -> int:
        """
        Measure leading whitespace width at line start.

        Tabs are expanded to the next multiple of 8 (standard Python rule).
        Assumes `pos` points at the beginning of a line (or somewhere on it;
        only leading ' ' and '\\t' are counted).
        """
        width = 0
        i = pos
        while i < len(source_code) and source_code[i] in ' \t':
            if source_code[i] == '\t':
                width = (width // 8 + 1) * 8
            else:
                width += 1
            i += 1
        return width

    def line_start(self, source_code: str, pos: int) -> int:
        """Return the absolute index of the start of the line containing `pos`."""
        idx = source_code.rfind("\n", 0, pos)
        return idx + 1 if idx != -1 else 0

    # ======================================================================
    # Operator queries
    # ======================================================================
    def get_operator_precedence(self, op: str) -> int:
        return self.precedence_table.get(op, 0)

    def is_infix_operator(self, op: str) -> bool:
        return op in self.infix_operators or op in self.word_infix_operators

    def is_unary_operator(self, op: str) -> bool:
        return op in ('-', '+', '!', '~') or op in self.word_prefix_operators

    def get_unary_precedence(self, op: str) -> int:
        """
        Precedence of the operand that a unary operator binds.

        ``not`` binds loosely (below comparisons) so that ``not a == b``
        parses as ``not (a == b)`` — matching Python semantics.

        Symbolic unary operators (-, +, !, ~) bind tightly — above ``*`` —
        so that ``-2 * 3`` parses as ``(-2) * 3``.
        """
        if op == 'not':
            return 3
        return 12

    def is_statement_delimiter(self, token_text: str) -> bool:
        return token_text == ";"

    def is_type_or_declaration_keyword(self, token: str) -> bool:
        return token in self.primitive_types

    def is_mutable_keyword(self, token: str) -> bool:
        return token != "val" and token != "const"

    # ======================================================================
    # Literal parsing
    # ======================================================================
    _INT_RE = re.compile(r'-?\d+')
    _FLOAT_RE = re.compile(r'-?\d+\.\d*|-?\d*\.\d+')
    _SCI_RE = re.compile(r'-?\d+(\.\d+)?[eE][+-]?\d+')

    def cast_literal_value(self, token_text: str) -> Any:
        if self._INT_RE.fullmatch(token_text):
            return int(token_text)
        if self._FLOAT_RE.fullmatch(token_text) or self._SCI_RE.fullmatch(token_text):
            return float(token_text)
        if token_text in ("True", "true"):
            return True
        if token_text in ("False", "false"):
            return False
        if token_text in ("None", "null", "nil"):
            return None
        if (token_text.startswith('"') and token_text.endswith('"')) or \
           (token_text.startswith("'") and token_text.endswith("'")):
            return token_text[1:-1]
        return token_text

    # ======================================================================
    # Method-declaration lookahead slot (C-family overrides this)
    # ======================================================================
    def is_start_method(self, source_code: str, pos: int) -> bool:
        return False

    # ======================================================================
    # Token matcher
    # ======================================================================
    def match_token(self, source_code: str, pos: int, refine: bool = True) -> Optional[Tuple[str, str, int]]:
        if pos >= len(source_code):
            return None

        # Annotations (@Name / @Name.member)
        if source_code[pos] == "@":
            curr = pos + 1
            while curr < len(source_code) and (source_code[curr].isalnum() or source_code[curr] in ('_', '.')):
                curr += 1
            return source_code[pos:curr], "annotation", curr

        # Comments
        if source_code.startswith("//", pos):
            end_idx = source_code.find("\n", pos)
            next_pos = end_idx if end_idx != -1 else len(source_code)
            return source_code[pos:next_pos], "comment", next_pos

        if source_code.startswith("/*", pos):
            end_idx = source_code.find("*/", pos)
            next_pos = end_idx + 2 if end_idx != -1 else len(source_code)
            return source_code[pos:next_pos], "comment", next_pos

        char = source_code[pos]

        # 3-char operators
        if pos + 2 < len(source_code):
            three = source_code[pos:pos + 3]
            if three in self.three_char_operators:
                role = "accessor" if three in self.access_operators else "operator"
                return three, role, pos + 3

        # 2-char operators
        if pos + 1 < len(source_code):
            two_chars = source_code[pos:pos + 2]
            if two_chars in self.two_char_operators:
                role = "accessor" if two_chars in self.access_operators else "operator"
                return two_chars, role, pos + 2

        # 1-char operators / punctuation
        if char in "+-*/%=<>!^&|~.():,;{}[]":
            role = "operator" if char in "+-*/%=<>!^&|~" else "punctuation"
            return char, role, pos + 1

        # String literals
        if char in ('"', "'"):
            end_quote = source_code.find(char, pos + 1)
            next_pos = end_quote + 1 if end_quote != -1 else len(source_code)
            return source_code[pos:next_pos], "literal", next_pos

        # Numbers (stop at ".." so range operator stays separable)
        if char.isdigit():
            curr = pos
            while curr < len(source_code):
                if source_code.startswith("..", curr):
                    break
                if source_code[curr].isdigit() or source_code[curr] == '.':
                    curr += 1
                else:
                    break
            return source_code[pos:curr], "literal", curr

        # Word tokens
        if char.isalpha() or char == '_':
            curr = pos
            while curr < len(source_code) and (source_code[curr].isalnum() or source_code[curr] == '_'):
                curr += 1
            text = source_code[pos:curr]

            if text in ("True", "False", "true", "false", "None", "null", "nil"):
                return text, "literal", curr

            if text in self.workflow:
                return text, "workflow", curr
            if text in self.method_keywords:
                return text, "method", curr
            if text in self.enum_keywords:
                return text, "enum", curr
            if text in self.class_keywords:
                return text, "class", curr
            if text in self.specifiers:
                return text, "specifier", curr
            if text in self.primitive_types:
                return text, "type", curr

            # Word operators — after vocabulary checks, before is_start_method
            if text in self.word_infix_operators or text in self.word_prefix_operators:
                return text, "operator", curr

            if refine and self.is_start_method(source_code, pos):
                return text, "method", curr

            return text, "identifier", curr

        return None

    # ======================================================================
    # Workflow mapping slot
    # ======================================================================
    def as_workflow(self, token_text: str) -> WorkflowType:
        return WorkflowType.UNKNOWN

    # ======================================================================
    # Call node transformation
    # ======================================================================
    def transform_call_node(self, call_node: Any, func_name: str) -> Any:
        if func_name in self.list_factories or any(func_name.endswith("." + f) or func_name.endswith("::" + f) for f in self.list_factories):
            return ListNode(
                elements=call_node.arguments,
                type_meta=func_name,
                pos=call_node.pos,
                pos_after=call_node.pos_after,
            )

        if func_name in self.tuple_factories or any(func_name.endswith("." + f) or func_name.endswith("::" + f) for f in self.tuple_factories):
            return TupleNode(
                elements=call_node.arguments.elements if (hasattr(call_node.arguments, 'elements') and isinstance(call_node.arguments, ListNode)) else call_node.arguments,
                type_meta=func_name,
                pos=call_node.pos,
                pos_after=call_node.pos_after,
            )

        if func_name in self.dict_factories or any(func_name.endswith("." + f) or func_name.endswith("::" + f) for f in self.dict_factories):
            keys, values = [], []
            for i in range(0, len(call_node.arguments) - 1, 2):
                keys.append(call_node.arguments[i])
                values.append(call_node.arguments[i + 1])
            return DictNode(keys=keys, values=values, type_meta=func_name, pos=call_node.pos, pos_after=call_node.pos_after)

        if hasattr(self, 'range_factories') and (func_name in self.range_factories or any(func_name.endswith("." + f) for f in self.range_factories)):
            if len(call_node.arguments) == 2:
                return RangeNode(left=call_node.arguments[0], right=call_node.arguments[1], operator="..", pos=call_node.pos, pos_after=call_node.pos_after)

        return call_node

    # ======================================================================
    # Condition boundary slot
    # ======================================================================
    def extract_condition_boundary(self, source_code: str, pos: int) -> Optional[int]:
        return None

    # ======================================================================
    # Word-operator disabling (for languages without or/and/not)
    # ======================================================================
    def disable_word_operators(self) -> None:
        """
        Removes pseudo-C-like word operators from this language.
        Call this from helpers for languages where ``or`` / ``and`` / ``not``
        are not operators (Java, JS, Kotlin, Swift).
        """
        self.word_infix_operators -= {'or', 'and', 'xor'}
        self.word_prefix_operators -= {'not'}
        for op in ('or', 'and', 'xor', 'not'):
            self.precedence_table.pop(op, None)



    def transform_method_node(self, method: Any) -> Any:
        return method

    def transform_class_node(self, cls: Any) -> Any:
        return cls

    def transform_property_node(self, prop: Any) -> Any:
        return prop

    def postprocess_class_body(self, body: List[Any]) -> List[Any]:
        result = []
        for item in body:
            if isinstance(item, MethodNode):
                result.append(self.transform_method_node(item))
            elif isinstance(item, PropertyNode):
                result.append(self.transform_property_node(item))
            elif isinstance(item, ClassNode):
                result.append(self.transform_class_node(item))
            else:
                result.append(item)
        return result