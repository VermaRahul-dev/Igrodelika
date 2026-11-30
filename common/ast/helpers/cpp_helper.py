from __future__ import annotations

from common.ast.types import *

from .base_helper import BaseHelper


class CPPHelper(BaseHelper):
    """
    C++ language strategy.

    ISO C++ allows ``and`` / ``or`` / ``not`` / ``xor`` as alternative tokens for
    ``&&`` / ``||`` / ``!`` / ``^``, so the pseudo-C-like word operators are kept.
    """

    def __init__(self) -> None:
        super().__init__()
        self.supports_new_operator: bool = True
        self.precedence_table.update({'->': 15, '::': 15, '.': 15})
        self.infix_operators.update({'->', '::', '.'})
        self.access_operators.update({".", "::", "->"})

        self.dict_uses_pair_braces = True
        self.type_first_params = True
        self.supports_traditional_c_for = True
        self.return_type_separators = {"->"}

        self.specifiers = {
            "public", "private", "protected", "static", "inline",
            "virtual", "explicit", "friend", "constexpr", "extern", "const",
            "typename", "template", "mutable", "volatile",
        }

        self.method_keywords = set()

        self.workflow = {
            "if", "else", "switch", "case", "default", "while", "do", "for",
            "return", "break", "continue", "try", "catch", "throw", "goto",
            "co_return", "co_yield", "co_await",
        }

        self.primitive_types = {
            "auto", "int", "float", "double", "char", "bool", "void",
            "long", "short", "unsigned", "signed", "wchar_t", "char16_t", "char32_t",
            "size_t", "int8_t", "int16_t", "int32_t", "int64_t",
            "uint8_t", "uint16_t", "uint32_t", "uint64_t", "string",
        }

        self.tuple_factories = {"make_tuple", "tie", "forward_as_tuple"}
        self.list_factories = {"make_array", "vector_of"}

        self.two_char_operators.update({"++", "--"})

    def is_start_method(self, source_code: str, pos: int) -> bool:
        token_data = self.match_token(source_code, pos, refine=False)
        if not token_data:
            return False

        token_text, token_role, next_pos = token_data
        if token_role != "type" and token_text not in self.specifiers:
            return False

        current_pos = self.skip_comments_and_whitespaces(source_code, next_pos)

        ident_data = self.match_token(source_code, current_pos, refine=False)
        if not ident_data:
            return False

        ident_text, ident_role, ident_next = ident_data
        if ident_role != "identifier" or ident_text in self.workflow:
            return False

        after_ident_pos = self.skip_comments_and_whitespaces(source_code, ident_next)
        bracket_data = self.match_token(source_code, after_ident_pos, refine=False)
        if bracket_data:
            bracket_text, _, _ = bracket_data
            if bracket_text in ('(', '<'):
                return True

        return False

    def as_workflow(self, token_text: str) -> WorkflowType:
        mapping = {
            "if": WorkflowType.IF,
            "while": WorkflowType.WHILE,
            "for": WorkflowType.FOR,
            "break": WorkflowType.BREAK,
            "continue": WorkflowType.CONTINUE,
            "return": WorkflowType.RETURN,
            "try": WorkflowType.TRY,
            "catch": WorkflowType.CATCH,
            "finally": WorkflowType.FINALLY,
            "throw": WorkflowType.RAISE,
            "switch": WorkflowType.SWITCH,
            "case": WorkflowType.CASE,
            "do": WorkflowType.DO,
        }
        return mapping.get(token_text, WorkflowType.UNKNOWN)