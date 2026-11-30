from __future__ import annotations

from typing import Any, Optional, Tuple

from common.ast.types import *

from .base_helper import BaseHelper


class KTHelper(BaseHelper):
    """
    Kotlin language strategy.
    """

    def __init__(self) -> None:
        super().__init__()

        # Kotlin does not support or/and/not as operators.
        self.disable_word_operators()
        self.supports_traditional_c_for = False
        self.type_first_params = False
        self.return_type_separators = {":"}
        self.supports_expression_body = True

        # Kotlin-specific infix operators
        self.precedence_table.update({'to': 2, 'in': 2, '!in': 2, '..': 6})
        self.infix_operators.update({'to', 'in', '!in', '..'})
        self.word_infix_operators.update({'to', 'in', '!in'})

        self.two_char_operators.update({'..', '++', '--'})

        self.precedence_table.update({'::': 10})
        self.access_operators.update({"::"})

        self.specifiers = {
            "val", "var", "const", "public", "private", "protected", "internal",
            "open", "abstract", "override", "inline", "suspend", "tailrec",
            "inner", "sealed", "data", "lateinit", "vararg",
        }

        self.method_keywords = {"fun"}

        self.workflow = {
            "if", "else", "while", "do", "for", "return", "break",
            "continue", "when", "try", "catch", "finally", "throw",
            "as", "is", "in",
        }

        self.primitive_types = {
            "int", "float", "double", "boolean", "char", "long", "short", "byte",
            "string", "any", "unit", "nothing",
        }

        self.list_factories = {"arrayOf", "listOf", "mutableListOf", "arrayListOf"}
        self.dict_factories = {"mapOf", "mutableMapOf", "hashMapOf"}
        self.range_factories.add("IntRange")

    def is_mutable_keyword(self, token: str) -> bool:
        return token == "var"

    def match_token(self, source_code: str, pos: int, refine: bool = True) -> Optional[Tuple[str, str, int]]:
        # Annotations: @Name / @Name.member (@JvmStatic, @com.example.A)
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

    def transform_call_node(self, call_node: Any, func_name: str) -> Any:
        if func_name in self.dict_factories or any(func_name.endswith("." + f) for f in self.dict_factories):
            keys, values = [], []
            for arg in call_node.arguments:
                if isinstance(arg, BinaryOpNode) and arg.op == "to":
                    keys.append(arg.left)
                    values.append(arg.right)
            return DictNode(keys=keys, values=values, type_meta=func_name, pos=call_node.pos, pos_after=call_node.pos_after)
        return super().transform_call_node(call_node, func_name)


    def transform_class_node(self, cls):
        """
        Kotlin-specific class post-processing:
          data class Foo -> is_value_type=True
        """
        if "data" in cls.specifiers:
            cls.is_value_type = True
        return cls