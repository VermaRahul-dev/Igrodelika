from __future__ import annotations

from typing import Any, Dict, List, Optional

from common.ast.types import *


class CodegenBase:
    """
    Abstract code generator: ModuleNode -> source code string.

    Language-specific subclasses override:
      * class-level attributes (keywords, style flags);
      * `generate()`;
      * optional hooks (`_gen_class`, `_gen_method`, `_gen_statement`, ...).

    The base class provides generic dispatchers (`_gen_statement`, `_gen_expr`,
    `_gen_top_level`) and helpers (`_gen_params`, `_gen_binary_expr`,
    `_gen_literal`, `_gen_block`, `_map_import`).
    """

    language: str = "generic"
    indent_unit: str = "    "

    # ---------------------------------------------------------------------
    # Language style (override in subclasses)
    # ---------------------------------------------------------------------
    class_keyword: str = "class"
    method_keyword: Optional[str] = None      # None → C-family `type name(...)`
    has_semicolons: bool = False
    has_braces: bool = True
    uses_indentation: bool = False
    bool_true: str = "True"
    bool_false: str = "False"
    none_keyword: str = "None"
    string_style: str = "repr"                # "repr" (Python) / "double"

    def __init__(
        self,
        module: ModuleNode,
        import_mapping: Optional[Dict[str, str]] = None,
    ):
        self.module = module
        self.import_mapping = import_mapping or {}
        self._indent_level: int = 0

    # =====================================================================
    # Public API
    # =====================================================================
    def generate(self) -> str:
        """Generate source code from AST. Override in language subclass."""
        raise NotImplementedError(
            f"{type(self).__name__} must implement generate()"
        )

    # =====================================================================
    # Top-level dispatcher (override if needed)
    # =====================================================================
    def _gen_top_level(self, node: ASTNode) -> str:
        if isinstance(node, ClassNode):
            return self._gen_class(node)
        if isinstance(node, MethodNode):
            return self._gen_method(node)
        if isinstance(node, EnumNode):
            return self._gen_enum(node)
        if isinstance(node, CommentNode):
            return self._gen_comment(node)
        if isinstance(node, StatementNode):
            return self._gen_statement(node)
        return f"# <unhandled {type(node).__name__}>\n"

    # =====================================================================
    # Indentation helpers
    # =====================================================================
    def _indent(self) -> str:
        return self.indent_unit * self._indent_level

    def _emit(self, line: str) -> str:
        return self._indent() + line + "\n"

    def _gen_block(self, statements: List[ASTNode]) -> List[str]:
        """Render a block of statements, each line indented by current level."""
        self._indent_level += 1
        lines: List[str] = []
        for stmt in statements:
            rendered = self._gen_statement(stmt)
            if not rendered:
                continue
            for line in rendered.rstrip("\n").split("\n"):
                lines.append(self._indent() + line)
        self._indent_level -= 1
        return lines

    # =====================================================================
    # Name resolution / import mapping
    # =====================================================================
    def _resolve_callee_name(self, node: ASTNode) -> str:
        if isinstance(node, VariableNode):
            return node.name
        if isinstance(node, AccessNode):
            left = self._resolve_callee_name(node.object)
            return f"{left}.{node.property}" if left else node.property
        return ""

    def _map_import(self, name: str) -> Optional[str]:
        if not self.import_mapping or not name:
            return None
        if name in self.import_mapping:
            return self.import_mapping[name]
        best: Optional[str] = None
        for src_prefix in self.import_mapping:
            if name.startswith(src_prefix + "."):
                if best is None or len(src_prefix) > len(best):
                    best = src_prefix
        if best is not None:
            return self.import_mapping[best] + name[len(best):]
        return None

    # =====================================================================
    # Literal / generic helpers
    # =====================================================================
    def _gen_literal(self, value: Any) -> str:
        if value is None:
            return self.none_keyword
        if isinstance(value, bool):
            return self.bool_true if value else self.bool_false
        if isinstance(value, str):
            if self.string_style == "repr":
                return repr(value)
            return f'"{value}"'
        return str(value)

    def _gen_params(self, params: List[VariableNode]) -> str:
        return ", ".join(self._gen_param(p) for p in params)

    def _gen_param(self, param: VariableNode) -> str:
        """Override in subclass (C-style vs postfix)."""
        raise NotImplementedError(
            f"{type(self).__name__} must implement _gen_param()"
        )

    def _gen_binary_expr(self, node: BinaryOpNode) -> str:
        """Default: wrap in parens (safe MVP)."""
        return f"({self._gen_expr(node.left)} {node.op} {self._gen_expr(node.right)})"

    def _gen_annotation(self, ann: AnnotationNode) -> str:
        args = ", ".join(self._gen_expr(a) for a in ann.arguments)
        return f"@{ann.name}({args})" if args else f"@{ann.name}"

    # =====================================================================
    # Statement dispatcher (override only _gen_<stmt> in subclasses)
    # =====================================================================
    def _gen_statement(self, node: StatementNode) -> str:
        st = node.type
        if st in (StatementType.ASSIGN, "assign"):
            return self._gen_assign(node)
        if st in (StatementType.EXPR, "expr"):
            return self._gen_expr(node.value)
        if st in (StatementType.RETURN, "return"):
            return self._gen_return(node)
        if st in (StatementType.BREAK, "break"):
            return self._gen_break(node)
        if st in (StatementType.CONTINUE, "continue"):
            return self._gen_continue(node)
        if st in (StatementType.PASS, "pass"):
            return self._gen_pass(node)
        if st in (StatementType.RAISE, "raise"):
            return self._gen_raise(node)
        if st in (StatementType.IF, "if"):
            return self._gen_if(node)
        if st in (StatementType.WHILE, "while"):
            return self._gen_while(node)
        if st in (StatementType.FOR, "for"):
            return self._gen_for_c_style(node)
        if st in (StatementType.FOREACH, "foreach"):
            return self._gen_foreach(node)
        if st in (StatementType.DO_WHILE, "do_while"):
            return self._gen_do_while(node)
        return f"# <unhandled stmt {st}>"

    # --- Statement hooks (override in subclasses) -----------------------
    def _gen_assign(self, node: StatementNode) -> str:
        return f"{self._gen_expr(node.target)} = {self._gen_expr(node.value)}"

    def _gen_return(self, node: StatementNode) -> str:
        return f"return {self._gen_expr(node.value)}" if node.value else "return"

    def _gen_break(self, node: StatementNode) -> str:
        return "break"

    def _gen_continue(self, node: StatementNode) -> str:
        return "continue"

    def _gen_pass(self, node: StatementNode) -> str:
        return "pass"

    def _gen_raise(self, node: StatementNode) -> str:
        val = self._gen_expr(node.value) if node.value else ""
        return f"raise {val}".rstrip()

    def _gen_if(self, node: StatementNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_if")

    def _gen_while(self, node: StatementNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_while")

    def _gen_for_c_style(self, node: StatementNode) -> str:
        return "# <C-style for not supported>"

    def _gen_foreach(self, node: StatementNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_foreach")

    def _gen_do_while(self, node: StatementNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_do_while")

    # =====================================================================
    # Expression dispatcher (override only _gen_<expr> in subclasses)
    # =====================================================================
    def _gen_expr(self, node: Optional[ASTNode]) -> str:
        if node is None:
            return self.none_keyword

        if isinstance(node, LiteralNode):
            return self._gen_literal(node.value)

        if isinstance(node, VariableNode):
            return node.name

        if isinstance(node, BinaryOpNode):
            return self._gen_binary_expr(node)

        if isinstance(node, UnaryOpNode):
            op = node.op
            if node.is_postfix:
                return f"({self._gen_expr(node.operand)}{op})"
            return f"({op}{self._gen_expr(node.operand)})"

        if isinstance(node, TernaryOpNode):
            return (
                f"({self._gen_expr(node.true_expr)} if "
                f"{self._gen_expr(node.condition)} else "
                f"{self._gen_expr(node.false_expr)})"
            )

        if isinstance(node, CallNode):
            return self._gen_call(node)

        if isinstance(node, AccessNode):
            return f"{self._gen_expr(node.object)}.{node.property}"

        if isinstance(node, SubscriptNode):
            return self._gen_subscript(node)

        if isinstance(node, ListNode):
            return "[" + ", ".join(self._gen_expr(e) for e in node.elements) + "]"

        if isinstance(node, TupleNode):
            body = ", ".join(self._gen_expr(e) for e in node.elements)
            if len(node.elements) == 1:
                body += ","
            return f"({body})"

        if isinstance(node, DictNode):
            pairs = ", ".join(
                f"{self._gen_expr(k)}: {self._gen_expr(v)}"
                for k, v in zip(node.keys, node.values)
            )
            return "{" + pairs + "}"

        if isinstance(node, RangeNode):
            return self._gen_range(node)

        if isinstance(node, NewNode):
            args = ", ".join(self._gen_expr(a) for a in node.arguments)
            return f"{node.type_ref.name}({args})"

        if isinstance(node, StatementNode):
            return self._gen_statement(node)

        return f"<{type(node).__name__}>"

    # --- Expression hooks (override if syntax differs) ------------------
    def _gen_call(self, node: CallNode) -> str:
        callee = self._gen_expr(node.callee)
        callee_name = self._resolve_callee_name(node.callee)
        mapped = self._map_import(callee_name) if callee_name else None
        if mapped:
            callee = mapped
        elif callee_name and self.import_mapping:
            callee = f"{callee}  # <unmapped: {callee_name}>"
        args = ", ".join(self._gen_expr(a) for a in node.arguments)
        return f"{callee}({args})"

    def _gen_subscript(self, node: SubscriptNode) -> str:
        base = self._gen_expr(node.value)
        if node.index is not None:
            return f"{base}[{self._gen_expr(node.index)}]"
        start = self._gen_expr(node.slice_start) if node.slice_start else ""
        stop = self._gen_expr(node.slice_stop) if node.slice_stop else ""
        step = self._gen_expr(node.slice_step) if node.slice_step else ""
        if step:
            return f"{base}[{start}:{stop}:{step}]"
        return f"{base}[{start}:{stop}]"

    def _gen_range(self, node: RangeNode) -> str:
        left = self._gen_expr(node.left)
        right = self._gen_expr(node.right)
        return f"range({left}, {right} + 1)" if node.operator in ("..<", "...") else f"range({left}, {right})"

    # =====================================================================
    # Hooks for top-level entities (override in subclasses)
    # =====================================================================
    def _gen_class(self, cls: ClassNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_class")

    def _gen_method(self, method: MethodNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_method")

    def _gen_property(self, prop: PropertyNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_property")

    def _gen_enum(self, enum: EnumNode) -> str:
        raise NotImplementedError(f"{type(self).__name__} must implement _gen_enum")

    def _gen_comment(self, node: CommentNode) -> str:
        return "\n".join("# " + line for line in node.text.splitlines()) + "\n"