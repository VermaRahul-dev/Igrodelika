from __future__ import annotations

from typing import Optional, Tuple

from common.ast.types import *

from .base_helper import BaseHelper


class JAVAHelper(BaseHelper):
    """
    Java language strategy.
    """

    def __init__(self) -> None:
        super().__init__()

        # Java does not support or/and/not as operators.
        self.disable_word_operators()
        self.supports_new_operator: bool = True
        self.type_first_params = True
        self.return_type_separators = set()   # Java returns type BEFORE the name
        self.supports_traditional_c_for = True

        self.specifiers = {
            "public", "private", "protected", "static", "final",
            "abstract", "synchronized", "native", "strictfp",
            "transient", "volatile", "var",
        }

        self.method_keywords = set()

        self.workflow = {
            "if", "else", "switch", "case", "default", "while", "do", "for",
            "return", "break", "continue", "try", "catch", "finally", "throw",
            "assert", "instanceof",
        }

        self.primitive_types = {
            "int", "float", "double", "boolean", "char", "long", "short", "byte",
            "void", "String", "Object",
        }

        self.two_char_operators.update({"++", "--"})
        self.three_char_operators.add(">>>")

        self.word_infix_operators.add("instanceof")
        self.precedence_table.update({"instanceof": 7})

        self.list_factories = {"List.of", "asList"}
        self.dict_factories = {"Map.of"}
        self.range_factories.update({"IntStream.range", "IntStream.rangeClosed", "LongStream.range"})

    def is_mutable_keyword(self, token: str) -> bool:
        return token != "final"

    def is_start_method(self, source_code: str, pos: int) -> bool:
        token_data = self.match_token(source_code, pos, refine=False)
        if not token_data:
            return False

        token_text, token_role, next_pos = token_data

        if token_role != "type" and token_text not in self.specifiers:
            return False

        current_pos = self.skip_comments_and_whitespaces(source_code, next_pos)

        next_tok_data = self.match_token(source_code, current_pos, refine=False)
        if next_tok_data:
            n_text, n_role, n_next = next_tok_data
            if n_role == "type" or n_text in self.specifiers:
                current_pos = self.skip_comments_and_whitespaces(source_code, n_next)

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

    def match_token(self, source_code: str, pos: int, refine: bool = True) -> Optional[Tuple[str, str, int]]:
        # Annotations: @Name / @Name.member (@Override, @com.example.A)
        if pos < len(source_code) and source_code[pos] == '@':
            curr = pos + 1
            while curr < len(source_code) and (source_code[curr].isalnum() or source_code[curr] in ('_', '.')):
                curr += 1
            return source_code[pos:curr], "annotation", curr

        return super().match_token(source_code, pos, refine)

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