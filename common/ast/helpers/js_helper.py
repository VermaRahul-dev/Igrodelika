from __future__ import annotations

from common.ast.types import *

from .base_helper import BaseHelper


class JSHelper(BaseHelper):
    """
    JavaScript ES6+ / TypeScript strategy.
    """

    def __init__(self) -> None:
        super().__init__()

        # JS does not support or/and/not as operators.
        self.disable_word_operators()
        self.supports_new_operator: bool = True
        self.type_first_params = False
        self.return_type_separators = {":"}

        self.specifiers = {
            "let", "var", "const", "public", "private", "protected",
            "readonly", "static", "async", "export", "import", "await",
        }

        self.method_keywords = {"function"}

        self.workflow = {
            "if", "else", "switch", "case", "default", "while", "do", "for",
            "return", "break", "continue", "try", "catch", "finally", "throw",
            "yield", "in", "of", "instanceof", "typeof",
        }

        self.primitive_types = {
            "number", "string", "boolean", "any", "void", "unknown",
            "never", "object", "bigint", "symbol",
        }

        self.supports_traditional_c_for = True
        self.two_char_operators.update({'++', '--', '??', '?.'})
        self.three_char_operators.update({'===', '!==', '>>>'})

        self.word_infix_operators.update({'instanceof'})
        self.precedence_table.update({'instanceof': 7})
        self.right_associative_operators.add('??')
        self.precedence_table.update({'??': 2})

    def is_mutable_keyword(self, token: str) -> bool:
        return token in ("let", "var")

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