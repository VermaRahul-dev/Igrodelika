from __future__ import annotations

from typing import List

from common.ast.types import *

from .codegen_base import CodegenBase


class CodegenKotlin(CodegenBase):
    """
    Kotlin code generator (MVP).

    Inherits dispatchers/hooks from CodegenBase and overrides
    Kotlin-specific syntax:
      * braces, no semicolons, `true`/`false`/`null`, double quotes;
      * `class` / `fun` keywords;
      * postfix param types (`x: Int`) and return types (`: Int`);
      * `enum class`;
      * `if`/`while`/`for` with braces;
      * `fun f() = expr` when body has single return;
      * `val` / `var` inferred from AST usage;
      * drop implicit `this`/`self` from params (Python → Kotlin);
      * `self.x` / `this.x` → `x` in bodies;
      * `self.method()` → `method()`;
      * access modifiers applied on members (`private`, `protected`,
        `internal`; `public` is default and not emitted).
    """

    language = "kt"
    indent_unit = "    "
    class_keyword = "class"
    method_keyword = "fun"
    has_semicolons = False
    has_braces = True
    uses_indentation = False
    bool_true = "true"
    bool_false = "false"
    none_keyword = "null"
    string_style = "double"

    # Kotlin supports: public (default), protected, private, internal.
    ACCESS_TO_KOTLIN = {
        "PUBLIC": "public",
        "PROTECTED": "protected",
        "PRIVATE": "private",
        "INTERNAL": "internal",
        "PACKAGE": "internal",     # Java package-private → Kotlin internal
        "FILE": "private",          # Swift fileprivate → Kotlin private
        "OPEN": "public",           # Swift open → Kotlin public (TODO: keep open override)
    }

    def __init__(self, module, import_mapping=None):
        super().__init__(module, import_mapping)
        self._current_class: Optional[ClassNode] = None
        self._current_access: Optional[AccessLevel] = None

    # ==================================================================
    # Top-level
    # ==================================================================
    def generate(self) -> str:
        parts: List[str] = []
        for node in self.module.global_body:
            parts.append(self._gen_top_level(node))
        return "\n".join(parts)

    # ==================================================================
    # Access prefix helper
    # ==================================================================
    def _access_prefix(self, access: Optional[AccessLevel]) -> str:
        """Emit Kotlin access keyword prefix; `public` is default → empty."""
        if access is None or access == AccessLevel.PUBLIC:
            return ""
        name = getattr(access, "name", str(access))
        kw = self.ACCESS_TO_KOTLIN.get(name)
        return f"{kw} " if kw else ""

    # ==================================================================
    # Class
    # ==================================================================
    def _gen_class(self, cls: ClassNode) -> str:
        old_class = self._current_class
        self._current_class = cls
        try:
            return self._gen_class_impl(cls)
        finally:
            self._current_class = old_class

    def _gen_class_impl(self, cls: ClassNode) -> str:
        lines: List[str] = [""]

        for ann in cls.annotations:
            lines.append(self._indent() + self._gen_annotation(ann))

        specifiers = " ".join(cls.specifiers) + " " if cls.specifiers else ""
        generics = ""
        if cls.generics:
            generics = "<" + ", ".join(g.name for g in cls.generics) + ">"

        bases = ""
        if cls.base_types:
            bases = " : " + ", ".join(
                f"{t.name}"
                + (f"<{', '.join(a.name for a in t.arguments)}>" if t.arguments else "")
                + "()"
                for t in cls.base_types
            )

        header = f"{specifiers}{self.class_keyword} {cls.name}{generics}{bases} {{"
        lines.append(self._indent() + header)
        self._indent_level += 1

        self._current_access = None
        if cls.body:
            for member in cls.body:
                if isinstance(member, AccessSpecifierNode):
                    self._current_access = member.access
                    continue
                if isinstance(member, ErrorNode):
                    continue
                rendered = self._gen_class_member(member)
                if rendered:
                    lines.append(rendered.rstrip())

        self._current_access = None

        self._indent_level -= 1
        lines.append(self._indent() + "}")
        return "\n".join(lines) + "\n"

    def _gen_class_member(self, member: ASTNode) -> str:
        if isinstance(member, AccessSpecifierNode):
            return ""
        if isinstance(member, ErrorNode):
            return ""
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
        return f"{self._indent()}// <unhandled member {type(member).__name__}>"

    # ==================================================================
    # Method
    # ==================================================================
    def _gen_method(self, method: MethodNode) -> str:
        lines: List[str] = []

        for ann in method.annotations:
            lines.append(self._indent() + self._gen_annotation(ann).strip())

        access_prefix = self._access_prefix(method.access)

        if method.is_static:
            lines.append(self._indent() + "// @staticmethod (Kotlin: use companion object)")
        elif method.is_class_level:
            lines.append(self._indent() + "// @classmethod (Kotlin: use companion object)")

        if method.first_param_is_this:
            params = [
                p for p in method.parameters
                if p.name not in ("self", "cls", "this")
            ]
        else:
            params = list(method.parameters)

        params_str = self._gen_params(params)

        ret = ""
        if method.return_type and method.name not in ("__init__", "__new__"):
            if method.return_type.name not in ("self", "cls"):
                ret = f": {method.return_type.name}"

        # Collapse single-return body to `= expr`
        if (
            len(method.body) == 1
            and isinstance(method.body[0], StatementNode)
            and method.body[0].type in (StatementType.RETURN, "return")
            and method.body[0].value is not None
        ):
            expr = self._gen_expr(method.body[0].value)
            lines.append(
                self._indent()
                + f"{access_prefix}{self.method_keyword} {method.name}({params_str}){ret} = {expr}"
            )
            return "\n".join(lines) + "\n"

        lines.append(
            self._indent()
            + f"{access_prefix}{self.method_keyword} {method.name}({params_str}){ret} {{"
        )
        self._indent_level += 1
        for stmt in method.body:
            stmt_code = self._gen_statement(stmt)
            if stmt_code:
                for line in stmt_code.rstrip("\n").split("\n"):
                    lines.append(self._indent() + line)
        self._indent_level -= 1
        lines.append(self._indent() + "}")
        return "\n".join(lines) + "\n"

    def _gen_param(self, param: VariableNode) -> str:
        parts: List[str] = []
        if param.is_vararg and not param.is_kwarg:
            parts.append("vararg ")
        parts.append(param.name)
        if param.type_hint:
            parts.append(f": {param.type_hint.name}")
        if param.initial_value is not None:
            parts.append(f" = {self._gen_expr(param.initial_value)}")
        return "".join(parts)

    # ==================================================================
    # Expr override: `self.x` / `this.x` → `x`
    # ==================================================================
    def _gen_expr(self, node: Optional[ASTNode]) -> str:
        if isinstance(node, AccessNode):
            if isinstance(node.object, VariableNode) and node.object.name in ("self", "this"):
                return node.property
        return super()._gen_expr(node)

    # ==================================================================
    # Call override: `self.method()` / `this.method()` → `method()`
    # ==================================================================
    def _gen_call(self, node: CallNode) -> str:
        callee = node.callee

        if (
            isinstance(callee, AccessNode)
            and isinstance(callee.object, VariableNode)
            and callee.object.name in ("self", "this")
        ):
            callee_str = callee.property
            callee_name = callee.property
        else:
            callee_str = self._gen_expr(callee)
            callee_name = self._resolve_callee_name(callee)

        mapped = self._map_import(callee_name) if callee_name else None
        if mapped:
            callee_str = mapped
        elif callee_name and self.import_mapping:
            callee_str = f"{callee_str} /* unmapped: {callee_name} */"

        args_parts: List[str] = []
        for a in node.arguments:
            if isinstance(a, BinaryOpNode) and a.op == "=":
                args_parts.append(
                    f"{self._gen_expr(a.left)} = {self._gen_expr(a.right)}"
                )
                continue
            if isinstance(a, StatementNode) and a.type in (StatementType.ASSIGN, "assign"):
                args_parts.append(
                    f"{self._gen_expr(a.target)} = {self._gen_expr(a.value)}"
                )
                continue
            args_parts.append(self._gen_expr(a))

        return f"{callee_str}({', '.join(args_parts)})"

    # ==================================================================
    # Property: val/var inference + access
    # ==================================================================
    def _gen_property(self, prop: PropertyNode) -> str:
        is_mut = self._infer_property_mutable(prop)
        keyword = "var" if is_mut else "val"
        access_prefix = self._access_prefix(prop.access)
        line = self._indent() + f"{access_prefix}{keyword} {prop.name}"
        if prop.type_hint:
            line += f": {prop.type_hint.name}"
        if prop.initial_value is not None:
            line += f" = {self._gen_expr(prop.initial_value)}"
        return line + "\n"

    def _infer_property_mutable(self, prop: PropertyNode) -> bool:
        if prop.is_mutable is False:
            return False
        cls = self._current_class
        if cls is None:
            return True
        prop_name = prop.name
        for member in cls.body:
            if not isinstance(member, MethodNode):
                continue
            is_init = member.name in ("__init__", "init", "constructor")
            if self._method_mutates_self_attr(member, prop_name):
                if not is_init:
                    return True
        return False

    def _method_mutates_self_attr(self, method: MethodNode, prop_name: str) -> bool:
        return self._statements_mutate_self_attr(method.body, prop_name)

    def _statements_mutate_self_attr(self, statements, prop_name: str) -> bool:
        for stmt in statements:
            if self._statement_mutates_self_attr(stmt, prop_name):
                return True
        return False

    def _statement_mutates_self_attr(self, node: ASTNode, prop_name: str) -> bool:
        if isinstance(node, StatementNode):
            if node.type in (StatementType.ASSIGN, "assign"):
                if self._target_is_self_attr(node.target, prop_name):
                    return True
            if self._statements_mutate_self_attr(node.body, prop_name):
                return True
            if self._statements_mutate_self_attr(node.else_body, prop_name):
                return True
        return False

    def _target_is_self_attr(self, target: ASTNode, prop_name: str) -> bool:
        if isinstance(target, AccessNode):
            if isinstance(target.object, VariableNode) and target.object.name in ("self", "cls", "this"):
                return target.property == prop_name
            if isinstance(target.object, AccessNode):
                return self._target_is_self_attr(target.object, prop_name)
        if isinstance(target, SubscriptNode):
            return self._target_is_self_attr(target.value, prop_name)
        return False

    # ==================================================================
    # Enum
    # ==================================================================
    def _gen_enum(self, enum: EnumNode) -> str:
        lines: List[str] = [""]
        for ann in enum.annotations:
            lines.append(self._indent() + self._gen_annotation(ann))

        lines.append(self._indent() + f"enum class {enum.name} {{")
        self._indent_level += 1

        if enum.members:
            member_lines: List[str] = []
            for member in enum.members:
                if member.initial_value is not None:
                    val = self._gen_expr(member.initial_value)
                    member_lines.append(f"{self._indent()}{member.name}({val})")
                else:
                    member_lines.append(f"{self._indent()}{member.name}")
            lines.append(",\n".join(member_lines) + ";")

        self._indent_level -= 1
        lines.append(self._indent() + "}")
        return "\n".join(lines) + "\n"

    # ==================================================================
    # Statements
    # ==================================================================
    def _gen_if(self, node: StatementNode) -> str:
        cond = self._gen_expr(node.condition)
        lines = [f"if ({cond}) {{"]
        self._indent_level += 1
        for s in node.body:
            rendered = self._gen_statement(s)
            if rendered:
                for line in rendered.rstrip("\n").split("\n"):
                    lines.append(self._indent() + line)
        self._indent_level -= 1
        lines.append(self._indent() + "}")

        if node.else_body:
            lines.append(self._indent() + "else {")
            self._indent_level += 1
            for s in node.else_body:
                rendered = self._gen_statement(s)
                if rendered:
                    for line in rendered.rstrip("\n").split("\n"):
                        lines.append(self._indent() + line)
            self._indent_level -= 1
            lines.append(self._indent() + "}")
        return "\n".join(lines)

    def _gen_while(self, node: StatementNode) -> str:
        cond = self._gen_expr(node.condition)
        lines = [f"while ({cond}) {{"]
        self._indent_level += 1
        for s in node.body:
            rendered = self._gen_statement(s)
            if rendered:
                for line in rendered.rstrip("\n").split("\n"):
                    lines.append(self._indent() + line)
        self._indent_level -= 1
        lines.append(self._indent() + "}")
        return "\n".join(lines)

    def _gen_foreach(self, node: StatementNode) -> str:
        target = self._gen_expr(node.target) if node.target else "it"
        collection = self._gen_expr(node.collection) if node.collection else "listOf()"
        lines = [f"for ({target} in {collection}) {{"]
        self._indent_level += 1
        for s in node.body:
            rendered = self._gen_statement(s)
            if rendered:
                for line in rendered.rstrip("\n").split("\n"):
                    lines.append(self._indent() + line)
        self._indent_level -= 1
        lines.append(self._indent() + "}")
        return "\n".join(lines)

    def _gen_do_while(self, node: StatementNode) -> str:
        lines = ["do {"]
        self._indent_level += 1
        for s in node.body:
            rendered = self._gen_statement(s)
            if rendered:
                for line in rendered.rstrip("\n").split("\n"):
                    lines.append(self._indent() + line)
        self._indent_level -= 1
        cond = self._gen_expr(node.condition)
        lines.append(self._indent() + f"}} while ({cond})")
        return "\n".join(lines)