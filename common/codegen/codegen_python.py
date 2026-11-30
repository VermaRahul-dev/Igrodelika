from __future__ import annotations

from typing import List

from common.ast.types import *

from .codegen_base import CodegenBase


class CodegenPython(CodegenBase):
    """
    Python code generator.

    Inherits from CodegenBase:
      * dispatchers (`_gen_top_level`, `_gen_statement`, `_gen_expr`,
        `_gen_call`, `_gen_subscript`, `_gen_literal`, `_gen_binary_expr`,
        `_gen_params`, `_gen_block`);
      * statement hooks (`_gen_assign`, `_gen_return`, `_gen_break`,
        `_gen_continue`, `_gen_pass`, `_gen_raise`);
      * `_gen_annotation`, `_gen_comment`, `_map_import`,
        `_resolve_callee_name`.

    Overrides (Python-specific):
      * style flags (indentation, no braces, no semicolons, True/False/None,
        repr string style);
      * `generate()` — build from `global_body`;
      * `_gen_class` / `_gen_method` / `_gen_property` / `_gen_enum`;
      * `_gen_param` — Python postfix style (`x: type`, `*args`, `**kwargs`);
      * `_gen_call` — kwargs without spaces around `=`;
      * `_gen_if` / `_gen_while` / `_gen_foreach` / `_gen_do_while`
        (indent-based bodies);
      * `_gen_for_c_style` — Python has no C-style for (inherited comment).
    """

    # ------------------------------------------------------------------
    # Style
    # ------------------------------------------------------------------
    language = "py"
    indent_unit = "    "
    class_keyword = "class"
    method_keyword = "def"
    has_semicolons = False
    has_braces = False
    uses_indentation = True
    bool_true = "True"
    bool_false = "False"
    none_keyword = "None"
    string_style = "repr"

    # ==================================================================
    # Top-level
    # ==================================================================
    def generate(self) -> str:
        parts: List[str] = []
        for node in self.module.global_body:
            parts.append(self._gen_top_level(node))
        return "\n".join(parts)

    # ==================================================================
    # Class
    # ==================================================================
    def _gen_class(self, cls: ClassNode) -> str:
        lines: List[str] = [""]

        for ann in cls.annotations:
            lines.append(self._gen_annotation(ann))

        base_names = [t.name for t in cls.base_types if t.name]
        base_str = f"({', '.join(base_names)})" if base_names else ""

        if cls.generics:
            gen_names = ", ".join(g.name for g in cls.generics)
            lines.append(f"# generics: <{gen_names}>")

        lines.append(f"class {cls.name}{base_str}:")
        self._indent_level += 1

        if not cls.body:
            lines.append(self._indent() + "pass")
        else:
            for member in cls.body:
                rendered = self._gen_class_member(member)
                if rendered:
                    lines.append(rendered.rstrip())

        self._indent_level -= 1
        return "\n".join(lines) + "\n"

    def _gen_class_member(self, member: ASTNode) -> str:
        if isinstance(member, MethodNode):
            return self._gen_method(member)
        if isinstance(member, PropertyNode):
            return self._gen_property(member)
        if isinstance(member, EnumNode):
            return self._gen_enum(member)
        if isinstance(member, CommentNode):
            return self._gen_comment(member).rstrip()
        if isinstance(member, ClassNode):
            return self._gen_class(member)
        return f"# <unhandled member {type(member).__name__}>"

    # ==================================================================
    # Method
    # ==================================================================
    def _gen_method(self, method: MethodNode) -> str:
        lines: List[str] = []

        for ann in method.annotations:
            lines.append(self._indent() + self._gen_annotation(ann).strip())

        if method.is_static:
            lines.append(self._indent() + "@staticmethod")
        elif method.is_class_level:
            lines.append(self._indent() + "@classmethod")

        params_str = self._gen_params(method.parameters)

        # Return type: skip for __init__/__new__ and for 'self'/'cls' (parser bug workaround)
        ret = ""
        if method.return_type and method.name not in ("__init__", "__new__"):
            if method.return_type.name not in ("self", "cls"):
                ret = f" -> {method.return_type.name}"

        lines.append(self._indent() + f"def {method.name}({params_str}){ret}:")

        self._indent_level += 1
        if not method.body:
            lines.append(self._indent() + "pass")
        else:
            for stmt in method.body:
                stmt_code = self._gen_statement(stmt)
                if stmt_code:
                    for line in stmt_code.rstrip("\n").split("\n"):
                        lines.append(self._indent() + line)
        self._indent_level -= 1

        return "\n".join(lines) + "\n"

    def _gen_param(self, param: VariableNode) -> str:
        parts: List[str] = []
        if param.is_vararg and not param.is_kwarg:
            parts.append("*")
        elif param.is_kwarg:
            parts.append("**")
        parts.append(param.name)
        if param.type_hint:
            parts.append(f": {param.type_hint.name}")
        if param.initial_value is not None:
            parts.append(f" = {self._gen_expr(param.initial_value)}")
        return "".join(parts)

    # ==================================================================
    # Property
    # ==================================================================
    def _gen_property(self, prop: PropertyNode) -> str:
        line = self._indent() + prop.name
        if prop.type_hint:
            line += f": {prop.type_hint.name}"
        if prop.initial_value is not None:
            line += f" = {self._gen_expr(prop.initial_value)}"
        return line + "\n"

    # ==================================================================
    # Enum
    # ==================================================================
    def _gen_enum(self, enum: EnumNode) -> str:
        lines = ["", "from enum import Enum", ""]
        lines.append(f"class {enum.name}(Enum):")
        self._indent_level += 1
        if not enum.members:
            lines.append(self._indent() + "pass")
        else:
            for i, member in enumerate(enum.members):
                if member.initial_value is not None:
                    val = self._gen_expr(member.initial_value)
                else:
                    val = str(i)
                lines.append(self._indent() + f"{member.name} = {val}")
        self._indent_level -= 1
        return "\n".join(lines) + "\n"

    # ==================================================================
    # Expressions: kwargs without spaces in calls
    # ==================================================================
    def _gen_call(self, node: CallNode) -> str:
        callee = self._gen_expr(node.callee)
        callee_name = self._resolve_callee_name(node.callee)
        mapped = self._map_import(callee_name) if callee_name else None
        if mapped:
            callee = mapped
        elif callee_name and self.import_mapping:
            callee = f"{callee}  # <unmapped: {callee_name}>"

        args_parts: List[str] = []
        for a in node.arguments:
            # kwargs: either BinaryOpNode(op='=') or StatementNode(ASSIGN)
            if isinstance(a, BinaryOpNode) and a.op == "=":
                left = self._gen_expr(a.left)
                right = self._gen_expr(a.right)
                args_parts.append(f"{left}={right}")
                continue

            if isinstance(a, StatementNode) and a.type in (StatementType.ASSIGN, "assign"):
                left = self._gen_expr(a.target)
                right = self._gen_expr(a.value)
                args_parts.append(f"{left}={right}")
                continue

            args_parts.append(self._gen_expr(a))

        return f"{callee}({', '.join(args_parts)})"

    # ==================================================================
    # Statements: indent-based bodies
    # ==================================================================
    def _gen_if(self, node: StatementNode) -> str:
        cond = self._gen_expr(node.condition)
        lines = [f"if {cond}:"]
        if not node.body:
            self._indent_level += 1
            lines.append(self._indent() + "pass")
            self._indent_level -= 1
        else:
            lines.extend(self._gen_block(node.body))

        if node.else_body:
            lines.append(self._indent() + "else:")
            lines.extend(self._gen_block(node.else_body))
        return "\n".join(lines)

    def _gen_while(self, node: StatementNode) -> str:
        cond = self._gen_expr(node.condition)
        lines = [f"while {cond}:"]
        if not node.body:
            self._indent_level += 1
            lines.append(self._indent() + "pass")
            self._indent_level -= 1
        else:
            lines.extend(self._gen_block(node.body))
        return "\n".join(lines)

    def _gen_foreach(self, node: StatementNode) -> str:
        target = self._gen_expr(node.target) if node.target else "x"
        collection = self._gen_expr(node.collection) if node.collection else "[]"
        lines = [f"for {target} in {collection}:"]
        if not node.body:
            self._indent_level += 1
            lines.append(self._indent() + "pass")
            self._indent_level -= 1
        else:
            lines.extend(self._gen_block(node.body))
        return "\n".join(lines)

    def _gen_do_while(self, node: StatementNode) -> str:
        lines = ["while True:"]
        self._indent_level += 1
        for s in node.body:
            rendered = self._gen_statement(s)
            if rendered:
                for line in rendered.rstrip("\n").split("\n"):
                    lines.append(self._indent() + line)
        cond = self._gen_expr(node.condition)
        lines.append(self._indent() + f"if not ({cond}): break")
        self._indent_level -= 1
        return "\n".join(lines)