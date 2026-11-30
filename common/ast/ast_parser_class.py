from __future__ import annotations

from typing import List, Optional, Tuple

from .ast_parser_generics import AstParserGenerics
from .enums import *
from .types import *


class AstParserClass(AstParserGenerics):
    """
    Class declaration layer.

    Parses:
      * C++:    `class Foo : public Bar, private Baz { ... }`
      * Java:   `public class Foo<T> extends Bar<T> implements I { ... }`
      * Kotlin: `open class Foo<T> : Bar<T>(), I { ... }`
      * Swift:  `class Foo<T>: Bar, I { ... }`
      * JS:     `class Foo extends Bar { ... }`
      * Python: `class Foo(Base1, Base2):` + indented body (requires INDENT/DEDENT)

    Annotations:
      * `_parse_declaration_with_annotations` — единая точка сбора `@A @B ...`
        и применения к следующей декларации (class / method / property).
      * Используется и на top-level (`_parse_next_node`), и внутри тела класса
        (`_parse_class_body_braced`), без дублирования.
    """

    # =====================================================================
    # NEXT NODE OVERRIDE: case 'annotation' → declaration with annotations
    # =====================================================================
    def _parse_next_node(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> Optional[ASTNode]:
        if token_data[1] == "annotation":
            return self._parse_declaration_with_annotations(source_code, pos, is_global_scope=True)

        # `open class`, `public class`, `abstract class`, `data class`, ...
        if token_data[1] == "specifier":
            probe = pos
            while True:
                t = self._peek_token(source_code, probe)
                if not t or t[1] != "specifier":
                    break
                probe = self.lang_helper.skip_comments_and_whitespaces(source_code, t[2])
            after = self._peek_token(source_code, probe)
            if after and (after[1] == "class" or after[0] in ("class", "interface", "struct", "enum")):
                return self._parse_class(source_code, pos, token_data)

        return super()._parse_next_node(source_code, pos, token_data)

    # =====================================================================
    # ANNOTATIONS → TARGET DECLARATION (единая точка входа)
    # =====================================================================
    def _parse_declaration_with_annotations(
        self,
        source_code: str,
        pos: int,
        is_global_scope: bool = True,
    ) -> Optional[ASTNode]:
        """
        Collect leading @annotations, then dispatch to the next declaration:
        class / method / property / statement.

        Used from both _parse_next_node (top-level, is_global_scope=True)
        and _parse_class_body_braced / _parse_class_body_python
        (inside class, is_global_scope=False).
        """
        annotations, current_pos = self._parse_annotations_sequence(source_code, pos)
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        tok = self._peek_token(source_code, current_pos)
        if not tok:
            if annotations:
                return ErrorNode(
                    message="Annotation without target declaration",
                    filename="", bad_line="@",
                    pos=pos, pos_after=current_pos,
                )
            return None

        # ---- specifier(s) + class ----
        if tok[1] == "specifier":
            probe = current_pos
            while True:
                t = self._peek_token(source_code, probe)
                if not t or t[1] != "specifier":
                    break
                probe = self.lang_helper.skip_comments_and_whitespaces(source_code, t[2])
            after = self._peek_token(source_code, probe)
            if after and (after[1] == "class" or after[0] in ("class", "interface", "struct", "enum")):
                return self._parse_class(source_code, current_pos, tok, annotations=annotations)

        # ---- class / interface / struct / enum ----
        if tok[1] == "class" or tok[0] in ("class", "interface", "struct", "enum"):
            return self._parse_class(source_code, current_pos, tok, annotations=annotations)

        # ---- method (keyword, or C-family type-first via is_start_method) ----
        is_method = tok[1] == "method"
        if not is_method and tok[1] in ("type", "specifier"):
            is_method = self.lang_helper.is_start_method(source_code, current_pos)
        if is_method:
            return self._parse_method(
                source_code, current_pos, tok,
                is_global_scope=is_global_scope,
                annotations=annotations,
            )

        # ---- property / variable ----
        if tok[1] in ("identifier", "type", "specifier"):
            var_node = None
            try:
                var_node = self._parse_variable(
                    source_code, current_pos, tok,
                    is_class_member_context=not is_global_scope,
                )
            except (NotImplementedError, AttributeError, ValueError):
                var_node = None

            if var_node is not None:
                prop = self._variable_to_property(var_node, annotations)
                if prop is not None:
                    # Language-specific post-processing
                    prop = self.lang_helper.transform_property_node(prop)
                    # consume trailing ';'
                    semi = self._peek_token(source_code, var_node.pos_after)
                    if semi and semi[0] == ";":
                        prop.pos_after = semi[2]
                    return prop
                return var_node

        # ---- fallback: any other statement ----
        return self._parse_fallback_variable_or_expr(source_code, current_pos, tok)
    
    # =====================================================================
    # ANNOTATIONS — sequence and single
    # =====================================================================
    def _parse_annotations_sequence(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[List[AnnotationNode], int]:
        """
        Parse zero or more `@Name` / `@Name(args)` annotations.
        Returns (annotations, pos_after_last_annotation).
        """
        annotations: List[AnnotationNode] = []
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)

        while True:
            tok = self._peek_token(source_code, current_pos)
            if not tok or tok[1] != "annotation":
                break

            ann = self._parse_annotation(source_code, current_pos, tok)
            if not ann:
                break
            annotations.append(ann)
            current_pos = ann.pos_after
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        return annotations, current_pos

    def _parse_annotation(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> Optional[AnnotationNode]:
        """Parse a single `@Name` / `@Name(args)` annotation."""
        token_text, _, next_pos = token_data
        start_pos = pos

        name = token_text.lstrip("@")
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)

        arguments: List[BaseExpression] = []

        open_paren = self._peek_token(source_code, current_pos)
        if open_paren and open_paren[0] == "(":
            current_pos = open_paren[2]
            while True:
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                arg_tok = self._peek_token(source_code, current_pos)
                if not arg_tok or arg_tok[0] == ")":
                    if arg_tok:
                        current_pos = arg_tok[2]
                    break

                arg = self._parse_pratt(source_code, current_pos, min_precedence=0)
                if arg:
                    arguments.append(arg)
                    current_pos = arg.pos_after
                else:
                    current_pos = arg_tok[2]

                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                comma = self._peek_token(source_code, current_pos)
                if comma and comma[0] == ",":
                    current_pos = comma[2]

        return AnnotationNode(
            name=name,
            arguments=arguments,
            pos=start_pos,
            pos_after=current_pos,
        )

    def _parse_annotations(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> Optional[ASTNode]:
        """
        Slot AstParserA._parse_annotations.
        Not invoked directly by _parse_next_node (we override it above).
        Kept for compatibility; returns a single AnnotationNode.
        """
        return self._parse_annotation(source_code, pos, token_data)

    # =====================================================================
    # CLASS
    # =====================================================================
    def _parse_class(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
        annotations: Optional[List[AnnotationNode]] = None,
    ) -> ClassNode:
        """
        Parse a class declaration.

        Shapes:
          * C++:    `class Foo : public Bar, private Baz { ... }`
          * Java:   `class Foo<T> extends Bar<T> implements I1, I2 { ... }`
          * Kotlin: `data class Foo<T> : Bar<T>(), I { ... }`
          * Swift:  `class Foo<T>: Bar, I { ... }`
          * JS:     `class Foo extends Bar { ... }`
          * Python: `class Foo(Base1, Base2):` — requires indentation

        Body is a single list (ClassNode.body), containing methods,
        properties, nested classes, and comments — analogous to
        ModuleNode.global_body and MethodNode.body.

        Specifiers (`data`, `open`, `public`, `abstract`, ...) are collected
        into `class_specifiers` and forwarded to the resulting ClassNode.
        """
        token_text, token_role, next_pos = token_data
        start_pos = pos
        current_pos = pos
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # Skip leading specifiers: `open class`, `public class`, `abstract class`, `data class`, ...
        class_specifiers: List[str] = []
        while True:
            t = self._peek_token(source_code, current_pos)
            if not t or t[1] != "specifier":
                break
            class_specifiers.append(t[0])
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, t[2])

        # Consume the class keyword itself
        class_tok = self._peek_token(source_code, current_pos)
        if class_tok and (class_tok[1] == "class" or class_tok[0] in ("class", "interface", "struct", "enum")):
            token_text = class_tok[0]
            current_pos = class_tok[2]
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 1. Name
        name_tok = self._peek_token(source_code, current_pos)
        if not name_tok or name_tok[1] != "identifier":
            return ErrorNode(
                message=f"Expected class name, got {name_tok}",
                filename="", bad_line=name_tok[0] if name_tok else "",
                pos=current_pos, pos_after=current_pos + 1,
            )
        class_name = name_tok[0]
        current_pos = name_tok[2]
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 2. Generics (postfix `<T>`)
        generics: List[GenericNode] = []
        gt = self._peek_token(source_code, current_pos)
        if gt and gt[0] == "<":
            generics, current_pos = self._parse_generic_declaration(source_code, current_pos)
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 3. Inheritance
        base_types: List[TypeNode] = []
        current_pos = self._parse_class_inheritance(source_code, current_pos, base_types)

        # 4. Body — single list
        is_interface = token_text in ("interface",)
        is_value_type = token_text in ("struct",)

        if self.lang_helper.supports_python_class_body and self.lang_helper.has_indentation:
            body, final_pos = self._parse_class_body_python(source_code, current_pos)
        else:
            body, final_pos = self._parse_class_body_braced(source_code, current_pos)

        node = ClassNode(
            name=class_name,
            base_types=base_types,
            is_interface=is_interface,
            is_value_type=is_value_type,
            is_frozen=False,                       # fill in transform_class_node (e.g. @dataclass(frozen=True))
            generics=generics,
            body=body,
            specifiers=class_specifiers,
            docstring=None,
            annotations=annotations if annotations is not None else [],
            pos=start_pos,
            pos_after=final_pos,
        )

        # 5. Language-specific post-processing
        return self.lang_helper.transform_class_node(node)

    def _parse_class_inheritance(
        self,
        source_code: str,
        pos: int,
        base_types: List[TypeNode],
    ) -> int:
        """
        Parse `extends A implements B, C` / `: A, B` / `(A, B)` / `extends A`.
        Appends to base_types. Returns pos_after inheritance clause.

        NOTE: For indentation-based languages (Python), ':' starts the class body,
        NOT an inheritance list. Inheritance there uses `(Base1, Base2)`.
        """
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        tok = self._peek_token(source_code, current_pos)
        if not tok:
            return current_pos

        # Python: `(Base1, Base2)` — inheritance
        if tok[0] == "(":
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
            while True:
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                bt = self._peek_token(source_code, current_pos)
                if not bt or bt[0] == ")":
                    if bt:
                        current_pos = bt[2]
                    break
                if bt[1] in ("identifier", "type"):
                    base_types.append(TypeNode(name=bt[0], pos=current_pos, pos_after=bt[2]))
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, bt[2])
                comma = self._peek_token(source_code, current_pos)
                if comma and comma[0] == ",":
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, comma[2])
                    continue
                close = self._peek_token(source_code, current_pos)
                if close and close[0] == ")":
                    current_pos = close[2]
                break
            return current_pos

        # Indentation-based languages: ':' starts the class body, not inheritance
        if self.lang_helper.has_indentation and tok[0] == ":":
            return current_pos

        # C++/Kt/Swift: `: A, B`
        if tok[0] == ":":
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
            return self._collect_base_types(source_code, current_pos, base_types, allow_access=True)

        # Java: `extends A [implements B, C]`
        if tok[0] == "extends":
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
            current_pos = self._collect_base_types(source_code, current_pos, base_types, allow_access=False)
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            impl = self._peek_token(source_code, current_pos)
            if impl and impl[0] == "implements":
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, impl[2])
                current_pos = self._collect_base_types(source_code, current_pos, base_types, allow_access=False)
            return current_pos

        # Java: `implements B, C` only
        if tok[0] == "implements":
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
            return self._collect_base_types(source_code, current_pos, base_types, allow_access=False)

        return current_pos

    def _collect_base_types(
        self,
        source_code: str,
        pos: int,
        base_types: List[TypeNode],
        allow_access: bool,
    ) -> int:
        """
        Collect comma-separated base types until `{` or `(` (constructor call) or `:`.
        Handles access modifiers (public/private/protected/virtual) for C++.
        Skips optional `()` after Kotlin/Swift constructor calls.
        """
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        while True:
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            tok = self._peek_token(source_code, current_pos)
            if not tok:
                return current_pos

            if tok[0] in ("{", ":", ";"):
                return current_pos
            if tok[0] == ")":
                return current_pos

            if allow_access and tok[1] == "specifier":
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
                continue

            if tok[1] in ("identifier", "type"):
                bt_pos = current_pos
                bt_name = tok[0]
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
                args: List[TypeNode] = []
                gt = self._peek_token(source_code, current_pos)
                if gt and gt[0] == "<":
                    args, current_pos = self._parse_generic_bound_args(source_code, gt[2])
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                base_types.append(TypeNode(name=bt_name, arguments=args, pos=bt_pos, pos_after=current_pos))
                # Kotlin/Swift constructor call `Base()`
                paren = self._peek_token(source_code, current_pos)
                if paren and paren[0] == "(":
                    close = self._find_matching_paren(source_code, paren[2])
                    if close != -1:
                        current_pos = close + 1
                        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

                sep = self._peek_token(source_code, current_pos)
                if sep and sep[0] == ",":
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, sep[2])
                    continue
                return current_pos

            return current_pos

    # =====================================================================
    # CLASS BODY — BRACED
    # =====================================================================
    def _parse_class_body_braced(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[List[ASTNode], int]:
        """
        Parse `{ decl* }` — collects every declaration (method, property,
        nested class, comment, statement) into a single body list.
        Returns (body, pos_after_closing_brace).

        C++ access blocks (`public:`, `private:`, `protected:`) are represented
        as `AccessSpecifierNode` in `body`. Subsequent members inherit the
        current access until the next access block (or explicit override
        on the member). Members with explicit access are left as-is.
        """
        body: List[ASTNode] = []
        current_access: Optional[AccessLevel] = None

        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        open_brace = self._peek_token(source_code, current_pos)
        if not open_brace or open_brace[0] != "{":
            return body, current_pos

        current_pos = open_brace[2]

        while True:
            current_pos = self.lang_helper.skip_whitespaces(source_code, current_pos)
            tok = self._peek_token(source_code, current_pos)
            if not tok:
                break
            if tok[0] == "}":
                current_pos = tok[2]
                break

            if tok[1] == "comment":
                cmt = self._parse_comment(source_code, current_pos, tok)
                if cmt is not None:
                    body.append(cmt)
                    current_pos = cmt.pos_after
                else:
                    current_pos = tok[2]
                continue

            # C++ access block: `public:`, `private:`, `protected:`
            if (
                tok[1] == "specifier"
                and tok[0] in ("public", "private", "protected")
            ):
                after_access_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
                colon_tok = self._peek_token(source_code, after_access_pos)
                if colon_tok and colon_tok[0] == ":":
                    access_level = {
                        "public": AccessLevel.PUBLIC,
                        "private": AccessLevel.PRIVATE,
                        "protected": AccessLevel.PROTECTED,
                    }[tok[0]]
                    body.append(AccessSpecifierNode(
                        access=access_level,
                        pos=current_pos,
                        pos_after=colon_tok[2],
                    ))
                    current_access = access_level
                    current_pos = colon_tok[2]
                    continue
                # else: `public static int foo` — specifier on member, fall through

            decl = self._parse_declaration_with_annotations(
                source_code, current_pos, is_global_scope=False
            )
            if decl is not None:
                if isinstance(decl, (PropertyNode, MethodNode)) and decl.access is None:
                    decl.access = current_access
                body.append(decl)
                current_pos = decl.pos_after
            else:
                current_pos = tok[2]

        # Language-specific post-processing (e.g. @property linking in Python)
        body = self.lang_helper.postprocess_class_body(body)

        return body, current_pos
    
    def _variable_to_property(
        self,
        var_node: ASTNode,
        annotations: List[AnnotationNode],
    ) -> Optional[PropertyNode]:
        """Convert a VariableNode or StatementNode(ASSIGN/EXPR) to PropertyNode."""
        # Case 1: ASSIGN statement (e.g. `x = 10`)
        if isinstance(var_node, StatementNode) and var_node.type == StatementType.ASSIGN:
            target = var_node.target
            if isinstance(target, VariableNode):
                return PropertyNode(
                    name=target.name,
                    type_hint=target.type_hint,
                    initial_value=var_node.value,
                    annotations=annotations,
                    pos=var_node.pos,
                    pos_after=var_node.pos_after,
                )

        # Case 2: EXPR statement wrapping a VariableNode (e.g. `x;` or `name: str`)
        if isinstance(var_node, StatementNode) and var_node.type == StatementType.EXPR:
            inner = var_node.value
            if isinstance(inner, VariableNode):
                return PropertyNode(
                    name=inner.name,
                    type_hint=inner.type_hint,
                    initial_value=None,
                    annotations=annotations,
                    pos=var_node.pos,
                    pos_after=var_node.pos_after,
                )

        # Case 3: bare VariableNode
        if isinstance(var_node, VariableNode):
            return PropertyNode(
                name=var_node.name,
                type_hint=var_node.type_hint,
                initial_value=var_node.initial_value,
                annotations=annotations,
                pos=var_node.pos,
                pos_after=var_node.pos_after,
            )

        return None

    # =====================================================================
    # CLASS BODY — PYTHON (requires INDENT/DEDENT — stub for now)
    # =====================================================================
    def _parse_class_body_python(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[List[ASTNode], int]:
        """
        Parse a Python class body via indentation:
          - after ':', move to the first non-blank line;
          - every line at base_indent is one class member;
          - members are methods (def), properties (x = ... / x: T = ...),
            nested classes (class ...), and comments;
          - block ends when a line with smaller indent appears.
        """
        helper = self.lang_helper
        body: List[ASTNode] = []

        current_pos = helper.skip_comments_and_whitespaces(source_code, pos)

        # 1. Consume ':'
        colon = self._peek_token(source_code, current_pos)
        if colon and colon[0] == ":":
            current_pos = colon[2]

        # 2. Move to the start of the next line (after ':')
        nl = source_code.find("\n", current_pos)
        if nl == -1:
            return body, current_pos
        current_pos = nl + 1

        # 3. Skip blank lines to the first real content line
        while current_pos < len(source_code):
            line_end = source_code.find("\n", current_pos)
            if line_end == -1:
                line_end = len(source_code)
            line_text = source_code[current_pos:line_end]
            if line_text.strip() == "":
                if line_end >= len(source_code):
                    return body, len(source_code)
                current_pos = line_end + 1
                continue
            break

        if current_pos >= len(source_code):
            return body, current_pos

        base_indent = helper.measure_indent(source_code, current_pos)

        # 4. Parse members until dedent
        while current_pos < len(source_code):
            line_start = helper.line_start(source_code, current_pos)
            line_end = source_code.find("\n", line_start)
            if line_end == -1:
                line_end = len(source_code)

            line_text = source_code[line_start:line_end]
            if line_text.strip() == "":
                if line_end >= len(source_code):
                    return body, len(source_code)
                current_pos = line_end + 1
                continue

            line_indent = helper.measure_indent(source_code, line_start)
            if line_indent < base_indent:
                # DEDENT — post-process and return
                body = self.lang_helper.postprocess_class_body(body)
                return body, line_start

            decl = self._parse_declaration_with_annotations(
                source_code, line_start, is_global_scope=False
            )
            if decl is None:
                current_pos = line_start + 1
                continue

            body.append(decl)
            current_pos = decl.pos_after

            # Advance to the next line if the decl ended at/before the newline
            if current_pos <= line_end:
                if line_end >= len(source_code):
                    body = self.lang_helper.postprocess_class_body(body)
                    return body, len(source_code)
                current_pos = line_end + 1

        # Loop ended — post-process and return
        body = self.lang_helper.postprocess_class_body(body)
        return body, current_pos


    def _parse_enum(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> EnumNode:
        """
        Parse enum declaration.

        Shapes:
          * C++:    `enum Color { RED, GREEN }` / `enum class Color { RED = 1 }`
          * Java:   `enum Color { RED, GREEN }`
          * Kotlin: `enum class Color { RED, GREEN }`
          * Swift:  `enum Color { case red, green }`
          * TS:     `enum Color { RED, GREEN }`
        """
        token_text, token_role, next_pos = token_data
        start_pos = pos
        current_pos = next_pos
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 1. Optional `class` / `struct` (Kotlin `enum class`, C++ `enum class`)
        next_tok = self._peek_token(source_code, current_pos)
        if next_tok and next_tok[0] in ("class", "struct"):
            current_pos = next_tok[2]
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 2. Name
        name_tok = self._peek_token(source_code, current_pos)
        if not name_tok or name_tok[1] != "identifier":
            return ErrorNode(
                message=f"Expected enum name, got {name_tok}",
                filename="", bad_line=name_tok[0] if name_tok else "",
                pos=current_pos, pos_after=current_pos + 1,
            )
        enum_name = name_tok[0]
        current_pos = name_tok[2]
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 3. Optional `: Base, Proto` — skip until `{`
        colon_tok = self._peek_token(source_code, current_pos)
        if colon_tok and colon_tok[0] == ":":
            brace_idx = source_code.find("{", colon_tok[2])
            if brace_idx != -1:
                current_pos = brace_idx
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 4. Body `{ ... }`
        open_brace = self._peek_token(source_code, current_pos)
        if not open_brace or open_brace[0] != "{":
            return ErrorNode(
                message=f"Expected '{{' in enum body, got {open_brace}",
                filename="", bad_line="{",
                pos=current_pos, pos_after=current_pos + 1,
            )
        current_pos = open_brace[2]

        # 5. Parse members
        members: List[VariableNode] = []
        case_kw = getattr(self.lang_helper, "enum_case_keyword", None)

        while True:
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            tok = self._peek_token(source_code, current_pos)
            if not tok:
                break
            if tok[0] == "}":
                current_pos = tok[2]
                break

            # Optional `case` (Swift)
            if case_kw and tok[0] == case_kw:
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
                tok = self._peek_token(source_code, current_pos)
                if not tok:
                    break

            # Member name
            if tok[1] != "identifier":
                current_pos = tok[2]
                continue

            member_name = tok[0]
            member_pos = current_pos
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])

            # Optional `= value`
            member_value: Optional[BaseExpression] = None
            eq_tok = self._peek_token(source_code, current_pos)
            if eq_tok and eq_tok[0] == "=":
                val_expr = self._parse_pratt(source_code, eq_tok[2], min_precedence=0)
                if val_expr:
                    member_value = val_expr
                    current_pos = val_expr.pos_after
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

            members.append(VariableNode(
                name=member_name,
                initial_value=member_value,
                is_mutable=False,
                pos=member_pos,
                pos_after=current_pos,
            ))

            # Separator: `,` or `;`
            sep_tok = self._peek_token(source_code, current_pos)
            if sep_tok and sep_tok[0] in (",", ";"):
                current_pos = sep_tok[2]
                continue

        return EnumNode(
            name=enum_name,
            members=members,
            base_types=[],
            annotations=[],
            pos=start_pos,
            pos_after=current_pos,
        )