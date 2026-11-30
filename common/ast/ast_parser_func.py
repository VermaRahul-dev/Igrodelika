from __future__ import annotations

from typing import List, Optional, Tuple

from .ast_parser_workflow import AstParserWorkflow
from .enums import *
from .types import *


class AstParserFunc(AstParserWorkflow):
    """
    Function / method declaration layer.

    Implements `_parse_method` and its helper stages. Everything else
    (workflow, blocks, expressions, statements) is inherited from
    AstParserWorkflow / AstParserExpression / AstParserA.

    Supports (per helper flags):
      * Python-style `def f(...)`, Kotlin `fun f(...)`, Swift `func f(...)`,
        JS `function f(...)`;
      * C++/Java type-first `int f(...)` / `public static void f(...)`;
      * postfix parameter types (`x: Int`) when helper.type_first_params is False;
      * prefix parameter types (`int x`) when helper.type_first_params is True;
      * defaults (`x = 5`, `x: Int = 5`, `int x = 5`);
      * varargs: `*args`, `**kwargs`, `vararg x: T`, `T... x`;
      * return types: `-> T` and `: T` (helper.return_type_separators);
      * Kotlin expression body: `fun f() = expr` (helper.supports_expression_body);
      * indented bodies (helper.has_indentation) or braced bodies.
    """

    # =====================================================================
    # STEP 0: entry point
    # =====================================================================
    def _parse_method(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
        is_global_scope: bool = True,
        annotations: Optional[List[AnnotationNode]] = None,
    ) -> MethodNode:
        method_node = MethodNode(
            name="",
            parameters=[],
            return_type=None,
            body=[],
            annotations=annotations if annotations is not None else [],
            is_global=is_global_scope,
            is_instance_level=not is_global_scope,
            pos=pos,
            pos_after=pos,
        )

        self._parse_method_prefix(source_code, method_node, token_data)
        self._parse_method_params(source_code, method_node)
        self._parse_method_suffix(source_code, method_node)
        self._parse_method_body(source_code, method_node)

        # Detect implicit `this`/`self`
        if not method_node.is_static and not method_node.is_class_level and not method_node.is_global:
            if self.lang_helper.uses_implicit_self_as_first_param:
                # Python-style: `self`/`cls` is the first parameter
                if (
                    method_node.parameters
                    and method_node.parameters[0].name in self.lang_helper.implicit_self_names
                ):
                    method_node.first_param_is_this = True
            else:
                # C-family / Kt / Swift: `this` is implicit, not in `parameters`
                method_node.first_param_is_this = True

        return self.lang_helper.transform_method_node(method_node)

    # =====================================================================
    # STEP 1: prefix — modifiers, return type, name
    # =====================================================================
    def _parse_method_prefix(
        self,
        source_code: str,
        method_node: MethodNode,
        token_data: Tuple[str, str, int],
    ) -> None:
        current_pos = method_node.pos
        token_text, token_role, next_pos = token_data

        modifiers: List[str] = []
        type_parts: List[str] = []

        # --- Scenario A: C-family (C++/Java) — type and specifiers before the name
        if token_role in {"type", "specifier"}:
            current_token = token_data
            while current_token:
                t_text, t_role, t_next = current_token
                if t_role not in {"type", "specifier"}:
                    break

                if t_role == "type":
                    type_parts.append(t_text)
                elif t_role == "specifier":
                    modifiers.append(t_text)

                current_pos = t_next
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                current_token = self._peek_token(source_code, current_pos)

            if type_parts:
                method_node.return_type = TypeNode(
                    name=" ".join(type_parts),
                    pos=method_node.pos,
                    pos_after=current_pos,
                )
            name_token = current_token

        # --- Scenario B: explicit keyword (def / fun / func / function)
        elif token_role == "method":
            current_pos = next_pos
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            name_token = self._peek_token(source_code, current_pos)
        else:
            name_token = token_data

        # Name must be an identifier
        if not name_token or name_token[1] != "identifier":
            raise SyntaxError(
                f"Expected function name identifier at position {current_pos}, got {name_token}"
            )

        func_name, _, name_next_pos = name_token
        method_node.name = func_name

        # --- Modifiers: static / access level
        if "static" in modifiers:
            method_node.is_static = True
            method_node.is_class_level = True
            method_node.is_instance_level = False

        # Explicit access on the member (Java/Kt/Swift/JS: `public`, `private`, ...)
        for m in modifiers:
            if m == "public":
                method_node.access = AccessLevel.PUBLIC
            elif m == "private":
                method_node.access = AccessLevel.PRIVATE
            elif m == "protected":
                method_node.access = AccessLevel.PROTECTED
            elif m == "internal":
                method_node.access = AccessLevel.INTERNAL
            elif m == "open":
                method_node.access = AccessLevel.OPEN
            elif m == "fileprivate":
                method_node.access = AccessLevel.FILE

        method_node.pos_after = name_next_pos

    # =====================================================================
    # STEP 2: parameters — (...) with all cross-language variants
    # =====================================================================
    def _parse_method_params(self, source_code: str, method_node: MethodNode) -> None:
        current_pos = self.lang_helper.skip_whitespaces(source_code, method_node.pos_after)
        token_data = self._peek_token(source_code, current_pos)

        if not token_data or token_data[0] != "(":
            raise SyntaxError(f"Expected '(' at start of parameters, got {token_data}")

        current_pos = token_data[2]
        start_loop_pos = current_pos

        while True:
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            next_token = self._peek_token(source_code, current_pos)

            if not next_token or next_token[0] == ")":
                if next_token:
                    current_pos = next_token[2]
                break

            param_node = self._parse_method_param(source_code, current_pos)
            if param_node:
                method_node.parameters.append(param_node)
                current_pos = param_node.pos_after
            else:
                current_pos += 1

            # Consume ',' separator
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            comma_check = self._peek_token(source_code, current_pos)
            if comma_check and comma_check[0] == ",":
                current_pos = comma_check[2]

            # Infinite loop guard
            if current_pos == start_loop_pos:
                current_pos += 1
            start_loop_pos = current_pos

        method_node.pos_after = current_pos

    # =====================================================================
    # STEP 2.1: single parameter — supports all cross-language syntaxes
    # =====================================================================
    def _parse_method_param(self, source_code: str, pos: int) -> Optional[VariableNode]:
        """
        Parse a single parameter. Supported forms:
          * C-family prefix type: `int speed`, `int... messages`
          * postfix type:         `speed: Int`, `speed: int`
          * vararg prefix:        `*args` (Python), `vararg x: T` (Kotlin)
          * kwarg prefix:         `**kwargs` (Python)
          * defaults:             `x = 5`, `x: Int = 5`, `int x = 5`
          * bare identifier:      `x`
        """
        current_pos = self.lang_helper.skip_whitespaces(source_code, pos)
        next_token = self._peek_token(source_code, current_pos)
        if not next_token:
            return None

        t_text, t_role, t_next = next_token

        is_vararg = False
        is_kwarg = False
        param_name = ""
        type_hint_node: Optional[TypeNode] = None
        default_value: Optional[BaseExpression] = None

        # --- Vararg / kwarg prefix detection ---------------------------------
        if t_text == "**":
            is_vararg = True
            is_kwarg = True
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, t_next)
            next_token = self._peek_token(source_code, current_pos)
            if not next_token:
                return None
            t_text, t_role, t_next = next_token
        elif t_text == "*":
            is_vararg = True
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, t_next)
            next_token = self._peek_token(source_code, current_pos)
            if not next_token:
                return None
            t_text, t_role, t_next = next_token
        elif t_text == "vararg":
            is_vararg = True
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, t_next)
            next_token = self._peek_token(source_code, current_pos)
            if not next_token:
                return None
            t_text, t_role, t_next = next_token

        # --- Type-first (C-family) or postfix-type (Kotlin/Swift/Python) ----
        if t_role == "type" or (self.lang_helper.type_first_params and t_role == "identifier"):
            type_name = t_text
            type_start = current_pos
            current_pos = t_next
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

            # C-style ellipsis `...` (three dots)
            is_ellipsis, after_dots = self._check_c_ellipsis(source_code, current_pos)
            if is_ellipsis:
                is_vararg = True
                current_pos = after_dots
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

            ident_token = self._peek_token(source_code, current_pos)
            if ident_token and ident_token[1] in ("identifier", "specifier"):
                param_name = ident_token[0]
                current_pos = ident_token[2]
            else:
                param_name = type_name
                current_pos = t_next

            type_hint_node = TypeNode(name=type_name, pos=type_start, pos_after=current_pos)
        else:
            if t_role not in ("identifier", "specifier"):
                return None

            param_name = t_text
            current_pos = t_next

            # Optional postfix type `: T`
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            colon_token = self._peek_token(source_code, current_pos)
            if colon_token and colon_token[0] == ":":
                current_pos = colon_token[2]
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                type_token = self._peek_token(source_code, current_pos)
                if type_token and type_token[1] in ("type", "identifier"):
                    type_hint_node = TypeNode(
                        name=type_token[0],
                        pos=current_pos,
                        pos_after=type_token[2],
                    )
                    current_pos = type_token[2]

        # --- Default value `= expr` -----------------------------------------
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        assign_token = self._peek_token(source_code, current_pos)
        if assign_token and assign_token[0] == "=":
            expr_node = self._parse_pratt(source_code, assign_token[2], min_precedence=0)
            if expr_node:
                default_value = expr_node
                current_pos = expr_node.pos_after

        return VariableNode(
            name=param_name,
            type_hint=type_hint_node,
            initial_value=default_value,
            is_mutable=True,
            is_vararg=is_vararg,
            is_kwarg=is_kwarg,
            pos=pos,
            pos_after=current_pos,
        )

    def _check_c_ellipsis(self, source_code: str, pos: int) -> Tuple[bool, int]:
        """
        Look for three consecutive '.' tokens at `pos`.
        Returns (is_ellipsis, pos_after_dots).
        """
        current = pos
        for _ in range(3):
            dot_tok = self._peek_token(source_code, current)
            if dot_tok and dot_tok[0] == ".":
                current = dot_tok[2]
                current = self.lang_helper.skip_whitespaces(source_code, current)
            else:
                return False, pos
        return True, current

    # =====================================================================
    # STEP 3: suffix — return type
    # =====================================================================
    def _parse_method_suffix(self, source_code: str, method_node: MethodNode) -> None:
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, method_node.pos_after)
        token_data = self._peek_token(source_code, current_pos)

        if token_data and token_data[0] in self.lang_helper.return_type_separators:
            current_pos = token_data[2]
            type_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            type_token = self._peek_token(source_code, type_pos)

            if type_token and type_token[1] in {"type", "identifier"}:
                method_node.return_type = TypeNode(
                    name=type_token[0],
                    pos=type_pos,
                    pos_after=type_token[2],
                )
                current_pos = type_token[2]

        method_node.pos_after = current_pos

    # =====================================================================
    # STEP 4: body — {} / indentation / `= expr`
    # =====================================================================
    def _parse_method_body(self, source_code: str, method_node: MethodNode) -> None:
        """
        Body strategies:
          * Kotlin `fun f() = expr`        -> helper.supports_expression_body
          * indented block (Python)        -> helper.has_indentation
          * braced block / inline / empty  -> helper.has_code_block_braces
        """
        current_pos = self.lang_helper.skip_whitespaces(source_code, method_node.pos_after)
        token_data = self._peek_token(source_code, current_pos)

        # --- Kotlin expression body: `= expr` -------------------------------
        if (
            token_data
            and token_data[0] == "="
            and self.lang_helper.supports_expression_body
        ):
            _, _, next_pos = token_data
            expr = self._parse_pratt(source_code, next_pos, min_precedence=0)
            final_pos = expr.pos_after if expr else next_pos

            # Auto-infer return type from a literal
            if method_node.return_type is None and expr and isinstance(expr, LiteralNode):
                val_type = type(expr.value).__name__
                type_map = {
                    "int": "Int", "float": "Float", "str": "String",
                    "bool": "Boolean", "NoneType": "Void",
                }
                method_node.return_type = TypeNode(
                    name=type_map.get(val_type, "Any"),
                    pos=expr.pos,
                    pos_after=expr.pos_after,
                )

            method_node.body = [
                StatementNode(
                    type=StatementType.RETURN,
                    value=expr,
                    pos=next_pos,
                    pos_after=final_pos,
                )
            ]
            method_node.pos_after = final_pos
            return

        # --- Standard body: indented / braced / inline / empty --------------
        method_node.body, final_pos = self._parse_workflow_body(source_code, current_pos)
        method_node.pos_after = final_pos