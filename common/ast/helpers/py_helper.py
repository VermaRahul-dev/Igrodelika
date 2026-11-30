from __future__ import annotations

from typing import Optional, Tuple

from common.ast.types import *

from .base_helper import BaseHelper


class PYHelper(BaseHelper):
    """
    Python language strategy.

    This helper only refines Python-specific details:
      * indentation-based blocks (no braces);
      * ** and // operators;
      * no parenthesised conditions;
      * unary '-' binds below '**' (so -2 ** 2 == -4);
      * '#' comments and ''' / \"\"\" docstrings.
    """

    def __init__(self) -> None:
        super().__init__()
        self.uses_implicit_self_as_first_param: bool = True
        self.has_indentation = True
        self.has_code_block_braces = False
        self.requires_parenthesized_condition = False
        self.supports_type_constructors = False
        self.type_first_params = False
        self.return_type_separators = {"->"}

        # Python-specific operators
        self.precedence_table.update({'**': 12, '//': 11})
        self.infix_operators.update({'**', '//'})
        self.two_char_operators.update({'**', '//'})
        self.condition_boundary_char = ":"

        # No C-style specifiers in Python
        self.specifiers = set()

        self.method_keywords = {"def"}

        self.workflow = {
            "if", "else", "elif", "while", "for", "return", "break",
            "continue", "try", "except", "finally", "raise", "pass", "with",
            "import", "from", "as", "in", "is", "lambda", "global", "nonlocal",
        }

        self.primitive_types = {
            "int", "float", "str", "bool", "list", "dict", "set", "tuple", "any", "none",
        }

        self.supports_generics = False
        self.supports_traditional_c_for = False

        self.tuple_factories = {"tuple"}
        self.list_factories = {"list"}
        self.range_factories = {"range"}
        self.supports_python_class_body = True # временно

    def is_unary_operator(self, op: str) -> bool:
        # '!' is not an operator in Python; 'not' comes from word_prefix_operators.
        return op in ('-', '+', '~') or op in self.word_prefix_operators

    def get_unary_precedence(self, op: str) -> int:
        # In Python '-2 ** 2' == -(2 ** 2) == -4: unary minus binds below '**'.
        if op == '-':
            return 11
        return super().get_unary_precedence(op)

    def is_statement_delimiter(self, token_text: str) -> bool:
        return token_text in (";", "\n")

    def match_token(self, source_code: str, pos: int, refine: bool = True) -> Optional[Tuple[str, str, int]]:
        if pos >= len(source_code):
            return None

        # '#' single-line comments
        if source_code.startswith("#", pos):
            end_idx = source_code.find("\n", pos)
            next_pos = end_idx if end_idx != -1 else len(source_code)
            return source_code[pos:next_pos], "comment", next_pos

        # ''' / \"\"\" docstrings treated as comments
        for prefix in ('"""', "'''"):
            if source_code.startswith(prefix, pos):
                end_idx = source_code.find(prefix, pos + 3)
                next_pos = end_idx + 3 if end_idx != -1 else len(source_code)
                return source_code[pos:next_pos], "comment", next_pos

        # ** and // operators (fast path before generic 2-char table)
        if pos + 1 < len(source_code):
            two_chars = source_code[pos:pos + 2]
            if two_chars in ("**", "//"):
                return two_chars, "operator", pos + 2

        return super().match_token(source_code, pos, refine)

    def as_workflow(self, token_text: str) -> WorkflowType:
        mapping = {
            "if": WorkflowType.IF,
            "elif": WorkflowType.UNKNOWN,
            "else": WorkflowType.UNKNOWN,
            "while": WorkflowType.WHILE,
            "for": WorkflowType.FOR,
            "break": WorkflowType.BREAK,
            "continue": WorkflowType.CONTINUE,
            "pass": WorkflowType.PASS,
            "return": WorkflowType.RETURN,
            "try": WorkflowType.TRY,
            "except": WorkflowType.CATCH,
            "finally": WorkflowType.FINALLY,
            "raise": WorkflowType.RAISE,
            "match": WorkflowType.SWITCH,
            "case": WorkflowType.CASE,
        }
        return mapping.get(token_text, WorkflowType.UNKNOWN)

    def extract_condition_boundary(self, source_code: str, pos: int) -> Optional[int]:
        colon_idx = source_code.find(":", pos)
        return colon_idx if colon_idx != -1 else None


    def transform_method_node(self, method):
        ann_names = {a.name for a in method.annotations}
        if "classmethod" in ann_names:
            method.is_class_level = True
            method.is_instance_level = False
        if "staticmethod" in ann_names:
            method.is_static = True
            method.is_instance_level = False
        return method

    def transform_class_node(self, cls):
        """
        Python-specific class post-processing:
          @dataclass              -> is_value_type=True
          @dataclass(frozen=True) -> is_value_type=True, is_frozen=True
        """
        if not cls.annotations:
            return cls

        ann_names = {a.name for a in cls.annotations}
        if "dataclass" not in ann_names:
            return cls

        cls.is_value_type = True

        for ann in cls.annotations:
            if ann.name != "dataclass":
                continue
            for arg in ann.arguments:
                # Two forms possible:
                #   1) StatementNode(ASSIGN, target=VariableNode("frozen"), value=LiteralNode(True))
                #      — produced by _parse_pratt -> _transform_infix_node for `frozen=True`
                #   2) BinaryOpNode(op="=", left=VariableNode("frozen"), right=LiteralNode(True))
                #      — raw Pratt output (if transform disabled)
                target_name = None
                value_node = None

                if isinstance(arg, StatementNode) and arg.type == StatementType.ASSIGN:
                    target = arg.target
                    if isinstance(target, VariableNode):
                        target_name = target.name
                    value_node = arg.value
                elif isinstance(arg, BinaryOpNode) and arg.op == "=":
                    left = arg.left
                    if isinstance(left, VariableNode):
                        target_name = left.name
                    value_node = arg.right

                if target_name == "frozen":
                    if isinstance(value_node, LiteralNode) and value_node.value is True:
                        cls.is_frozen = True

        return cls


    # ======================================================================
    # Class body post-processing: @property / @x.setter linking
    # ======================================================================
    def postprocess_class_body(self, body: List[Any]) -> List[Any]:
        """
        Python-specific class body post-processing:
          1. Apply base transform (transform_method_node / transform_property_node / ...).
          2. Link @property / @x.setter into PropertyNode.getter_method / setter_method.
        """
        body = super().postprocess_class_body(body)
        body = self._link_python_properties(body)
        return body

    def _link_python_properties(self, body: List[Any]) -> List[Any]:
        """
        Convert @property / @x.setter methods into PropertyNode instances.

        Rules:
          * @property       -> PropertyNode(name=<method>, getter_method=<method>)
          * @<name>.setter  -> attached to existing PropertyNode(name=<name>) as setter_method
                              (or creates an empty PropertyNode if none exists)
          * @<name>.deleter -> skipped (TODO)
          * all other nodes pass through unchanged
        """
        properties: dict = {}
        passthrough: List[Any] = []

        for item in body:
            if not isinstance(item, MethodNode):
                passthrough.append(item)
                continue

            ann_names = {a.name for a in item.annotations}

            # @property — getter
            if "property" in ann_names:
                prop = PropertyNode(
                    name=item.name,
                    getter_method=item,
                    pos=item.pos,
                    pos_after=item.pos_after,
                    annotations=[a for a in item.annotations if a.name != "property"],
                )
                properties[item.name] = prop
                continue

            # @x.setter — attach to existing property (or create empty one)
            setter_target = self._annotation_setter_target(ann_names, ".setter")
            if setter_target is not None:
                prop = properties.get(setter_target)
                if prop is None:
                    prop = PropertyNode(
                        name=setter_target,
                        setter_method=item,
                        pos=item.pos,
                        pos_after=item.pos_after,
                    )
                    properties[setter_target] = prop
                else:
                    prop.setter_method = item
                continue

            # @x.deleter — skipped (TODO)
            if self._annotation_setter_target(ann_names, ".deleter") is not None:
                continue

            # Regular method (or @staticmethod / @classmethod, already transformed) — passthrough
            passthrough.append(item)

        # Properties go after regular methods — order is not strict, but stable.
        return passthrough + list(properties.values())

    @staticmethod
    def _annotation_setter_target(ann_names: set, suffix: str) -> Optional[str]:
        """Return the base property name for an annotation like 'x.setter', else None."""
        for name in ann_names:
            if name.endswith(suffix):
                base = name[: -len(suffix)]
                if base:
                    return base
        return None