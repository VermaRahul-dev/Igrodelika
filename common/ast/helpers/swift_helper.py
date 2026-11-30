from __future__ import annotations

from typing import Optional

from common.ast.types import *

from .base_helper import BaseHelper


class SwiftHelper(BaseHelper):
    """
    Swift language strategy.
    """

    def __init__(self) -> None:
        super().__init__()

        # Swift does not support or/and/not as operators.
        self.disable_word_operators()
        self.supports_traditional_c_for = False
        self.requires_parenthesized_condition = False
        self.type_first_params = False
        self.return_type_separators = {"->"}

        self.brackets_are_dicts = True
        self.foreach_collection_boundary = "{"
        self.allows_incomplete_block = True

        self.access_operators.update({"::"})
        self.precedence_table.update({"::": 10})
        self.condition_boundary_char = "{"

        # Swift ranges / optionals
        self.two_char_operators.update({"..<", "??", "?."})
        self.three_char_operators.add("...")
        self.infix_operators.update({"..<", "..."})
        self.precedence_table.update({"..<": 6, "...": 6, "??": 2})
        self.right_associative_operators.add("??")

        # Swift word operators
        self.word_infix_operators.update({"is", "as"})
        self.precedence_table.update({"is": 7, "as": 7})

        self.specifiers = {
            "let", "var", "public", "private", "fileprivate", "internal", "open",
            "override", "static", "class", "mutating", "nonmutating", "weak", "unowned",
        }

        self.method_keywords = {"func"}

        self.workflow = {
            "if", "else", "guard", "switch", "case", "default", "while",
            "repeat", "for", "in", "return", "break", "continue", "throw", "defer",
            "try", "catch", "do", "as", "is","extension"
        }

        self.primitive_types = {
            "int", "float", "double", "boolean", "bool", "char", "long",
            "string", "void", "any",
        }
        self.enum_case_keyword = "case"

 

    def is_mutable_keyword(self, token: str) -> bool:
        return token == "var"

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
            "repeat": WorkflowType.DO,    
            "extension": WorkflowType.EXTENSION
        }
        return mapping.get(token_text, WorkflowType.UNKNOWN)

    def extract_condition_boundary(self, source_code: str, pos: int) -> Optional[int]:
        brace_idx = source_code.find("{", pos)
        return brace_idx if brace_idx != -1 else None