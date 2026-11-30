from __future__ import annotations

from typing import List, Optional, Tuple

from .ast_parser_expression import AstParserExpression
from .enums import *
from .types import *


class AstParserWorkflow(AstParserExpression):
    """
    Workflow / statement layer.

    Responsibilities:
      * statement dispatch (if / while / for / return / break / continue / pass);
      * block assembly — indented (Python) or braced (C-family);
      * single-statement inline bodies (C-family / Swift without braces);
      * Kotlin expression-body functions (`fun f() = expr`) at the method layer;
      * C-style `for(;;)` with fallback to `foreach`.

    Not in scope (inherited slots):
      * `_parse_method`     — implemented by AstParserFunc
      * `_parse_class`      — implemented by AstParserClass
      * `_parse_annotations`— implemented by AstParserClass
      * `_parse_generics`   — implemented by AstParserGenerics
      * `_parse_extensions` — implemented by AstParserGenerics
    """

    # =====================================================================
    # ROUTER: AstParserA._parse_next_node -> 3-arg entrypoint
    # =====================================================================
    def _parse_workflow(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> Optional[ASTNode]:
        """
        Slot compatible with AstParserA._parse_next_node (3 args).
        Resolves the WorkflowType from the token text and dispatches.
        """
        token_text = token_data[0]
        kind = self.lang_helper.as_workflow(token_text)
        if kind == WorkflowType.UNKNOWN:
            return None
        return self._dispatch_workflow(source_code, pos, token_data, kind)

    def _dispatch_workflow(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
        kind: WorkflowType,
    ) -> Optional[ASTNode]:
        """
        Internal dispatcher (4 args — includes the resolved WorkflowType).
        Returns None for unimplemented workflows (try/switch/case/finally);
        callers should fall back to expression parsing in that case.
        """
        match kind:
            case WorkflowType.IF:
                return self._parse_workflow_if(source_code, pos, token_data)
            case WorkflowType.WHILE:
                return self._parse_workflow_while(source_code, pos, token_data)
            case WorkflowType.FOR:
                return self._parse_workflow_for(source_code, pos, token_data)

            case WorkflowType.BREAK:
                return StatementNode(type=StatementType.BREAK, pos=pos, pos_after=token_data[2])
            case WorkflowType.CONTINUE:
                return StatementNode(type=StatementType.CONTINUE, pos=pos, pos_after=token_data[2])
            case WorkflowType.PASS:
                return StatementNode(type=StatementType.PASS, pos=pos, pos_after=token_data[2])

            case WorkflowType.RETURN:
                return self._parse_return_statement(source_code, pos, token_data)
            case WorkflowType.RAISE:
                return self._parse_raise_statement(source_code, pos, token_data)
            case WorkflowType.DO:
                return self._parse_do_while(source_code, pos, token_data)
            case WorkflowType.EXTENSION:
                return self._parse_extension_decl(source_code, pos, token_data)

            case _:
                # TRY / CATCH / FINALLY / SWITCH / CASE — not yet implemented.
                # Returning None lets the caller fall back to expression parsing.
                return None
    
    # =====================================================================
    # STATEMENT STREAM
    # =====================================================================
    def _parse_statement_stream(self, source_code: str, pos: int) -> Optional[ASTNode]:
        """
        Parses a single statement: comment, workflow, variable, or expression.
        """
        current_pos = self.lang_helper.skip_whitespaces(source_code, pos)

        # Inline comment before the statement
        comment_token = self.lang_helper.match_token(source_code, current_pos, refine=False)
        if comment_token and comment_token[1] == "comment":
            return self._parse_comment(source_code, current_pos, comment_token)

        token_data = self._peek_token(source_code, current_pos)
        if not token_data:
            return None

        token_text = token_data[0]

        workflow_kind = self.lang_helper.as_workflow(token_text)
        if workflow_kind != WorkflowType.UNKNOWN:
            node = self._dispatch_workflow(source_code, current_pos, token_data, workflow_kind)
            if node is not None:
                return node
            # Unsupported workflow (try/switch/...) — fall through to expression fallback.

        return self._parse_fallback_variable_or_expr(source_code, current_pos, token_data)

    # =====================================================================
    # BLOCK ASSEMBLY (indented vs braced)
    # =====================================================================
    def _parse_block_stream(self, source_code: str, pos: int, target_list: List[ASTNode]) -> int:
        current_pos = self.lang_helper.skip_whitespaces(source_code, pos)

        if self.lang_helper.has_indentation:
            return self._parse_indented_block(source_code, current_pos, target_list)

        if self.lang_helper.has_code_block_braces:
            return self._parse_braced_block(source_code, current_pos, target_list)

        raise SyntaxError(f"Unsupported block syntax strategy at position {current_pos}")

    def _parse_indented_block(self, source_code: str, pos: int, target_list: List[ASTNode]) -> int:
        """
        Python-style indented block.

        Compares each line's indent to the base indent measured at `pos`.
        Returns when a line with smaller indent is encountered (DEDENT),
        leaving current_pos at the start of that line.

        Assumes `pos` points at the start of the first content line
        (after ':' and the newline) — `_parse_workflow_body` handles that.
        """
        helper = self.lang_helper
        current_pos = helper.skip_whitespaces(source_code, pos)

        # Base indent = the indent of the first non-blank line in the block
        base_indent = helper.measure_indent(source_code, helper.line_start(source_code, current_pos))

        while current_pos < len(source_code):
            line_start = helper.line_start(source_code, current_pos)

            # End of source
            line_end = source_code.find("\n", line_start)
            if line_end == -1:
                line_end = len(source_code)

            # Blank / whitespace-only line — skip to the next line
            line_text = source_code[line_start:line_end]
            if line_text.strip() == "":
                if line_end >= len(source_code):
                    return len(source_code)
                current_pos = line_end + 1
                continue

            # Comment-only line — collect it as a comment node (docstring-aware)
            line_indent = helper.measure_indent(source_code, line_start)
            if line_indent < base_indent:
                # DEDENT — block ends before this line
                return line_start

            # Try to capture an inline comment at the start of this line
            if self._catch_inline_comment(source_code, line_start, target_list):
                current_pos = target_list[-1].pos_after
                continue

            # Parse a single statement
            stmt = self._parse_statement_stream(source_code, line_start)
            if stmt is None:
                current_pos = line_start + 1
                continue

            target_list.append(stmt)
            current_pos = stmt.pos_after

            # Ensure we advance at least to the next line if the statement
            # ended at/before the newline (multi-line statements end past line_end).
            if current_pos <= line_end:
                if line_end >= len(source_code):
                    return len(source_code)
                current_pos = line_end + 1

        return current_pos

    def _parse_braced_block(self, source_code: str, pos: int, target_list: List[ASTNode]) -> int:
        """C-family `{ ... }` block assembly."""
        current_pos = pos
        token_data = self._peek_token(source_code, current_pos)

        if not token_data:
            raise SyntaxError(f"Expected '{{' at start of braced block, got EOF")

        if token_data[0] != "{":
            raise SyntaxError(f"Expected '{{' at start of braced block, got {token_data}")

        current_pos = token_data[2]
        start_loop_pos = current_pos

        while True:
            current_pos = self.lang_helper.skip_whitespaces(source_code, current_pos)

            if self._catch_inline_comment(source_code, current_pos, target_list):
                current_pos = target_list[-1].pos_after
                continue

            close_check = self._peek_token(source_code, current_pos)
            if close_check and close_check[0] == "}":
                current_pos = close_check[2]
                break

            stmt = self._parse_statement_stream(source_code, current_pos)
            if stmt:
                target_list.append(stmt)
                current_pos = stmt.pos_after
            else:
                current_pos += 1

            if current_pos == start_loop_pos:
                current_pos += 1
            start_loop_pos = current_pos

        return current_pos

    def _catch_inline_comment(self, source_code: str, pos: int, target_list: List[ASTNode]) -> bool:
        """Utility: capture an inline comment into target_list."""
        comment_token = self.lang_helper.match_token(source_code, pos, refine=False)
        if comment_token and comment_token[1] == "comment":
            cmt_node = self._parse_comment(source_code, pos, comment_token)
            if cmt_node:
                target_list.append(cmt_node)
                return True
        return False

    # =====================================================================
    # WORKFLOW BODY (single canonical implementation)
    # =====================================================================
    def _parse_workflow_body(self, source_code: str, pos: int) -> Tuple[List[ASTNode], int]:
        """
        Universal body assembler. Returns (statements, final_pos).

        Strategy selection:
          1. lang_helper.has_indentation -> skip optional ':' then indented block
          2. '{' on the current position     -> braced block
          3. ';'                             -> empty body (C-style `while(cond);`)
          4. otherwise                       -> single inline statement
        """
        current_pos = self.lang_helper.skip_whitespaces(source_code, pos)
        token_data = self._peek_token(source_code, current_pos)
        statements: List[ASTNode] = []

        if not token_data:
            if self.lang_helper.allows_incomplete_block:
                return statements, current_pos
            raise SyntaxError(f"Unexpected EOF while parsing workflow body at {current_pos}")

        token_text = token_data[0]

        # 1. Indentation-based (Python)
        if self.lang_helper.has_indentation:
            if token_text == ":":
                current_pos = token_data[2]
            final_pos = self._parse_indented_block(source_code, current_pos, statements)
            return statements, final_pos

        # 2. Braced block
        if token_text == "{":
            final_pos = self._parse_braced_block(source_code, current_pos, statements)
            return statements, final_pos

        # 3. Empty C-style body
        if token_text == ";":
            return [], token_data[2]

        # 4. Single inline statement (no braces)
        stmt = self._parse_statement_stream(source_code, current_pos)
        if stmt:
            return [stmt], stmt.pos_after

        return statements, current_pos + 1

    # =====================================================================
    # IF / WHILE
    # =====================================================================
    def _parse_workflow_if(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> StatementNode:
        if_node = StatementNode(
            type=StatementType.IF,
            condition=None,
            body=[],
            else_body=[],
            pos=pos,
            pos_after=pos,
        )
        current_pos = token_data[2]

        if_node.condition, current_pos = self._parse_workflow_condition(source_code, current_pos)
        if_node.body, current_pos = self._parse_workflow_body(source_code, current_pos)

        # else / else if
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        else_token = self._peek_token(source_code, current_pos)
        if else_token and else_token[0] == "else":
            current_pos = else_token[2]
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

            next_tok = self._peek_token(source_code, current_pos)
            if next_tok and next_tok[0] == "if":
                nested_if = self._parse_workflow_if(source_code, current_pos, next_tok)
                if_node.else_body.append(nested_if)
                current_pos = nested_if.pos_after
            else:
                if_node.else_body, current_pos = self._parse_workflow_body(source_code, current_pos)

        if_node.pos_after = current_pos
        return if_node

    def _parse_workflow_while(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> StatementNode:
        while_node = StatementNode(
            type=StatementType.WHILE,
            condition=None,
            body=[],
            pos=pos,
            pos_after=pos,
        )
        current_pos = token_data[2]

        while_node.condition, current_pos = self._parse_workflow_condition(source_code, current_pos)
        while_node.body, current_pos = self._parse_workflow_body(source_code, current_pos)

        while_node.pos_after = current_pos
        return while_node

    # =====================================================================
    # CONDITION
    # =====================================================================
    def _parse_workflow_condition(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[Optional[BaseExpression], int]:
        """
        Parses a control-flow condition.

        Contract: returns (expr, pos_of_separator). The separator itself
        (':' for Python, '{' for Swift, ')' for C-family) is NOT consumed here;
        _parse_workflow_body handles it.

        Boundary detection uses nesting-aware scanners from AstParserA:
          * ':' -> _find_top_level_colon (Python)
          * '{' -> _find_top_level_char  (Swift)
          * otherwise -> helper.extract_condition_boundary fallback
        """
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        helper = self.lang_helper

        has_paren = False
        if helper.requires_parenthesized_condition:
            open_paren = self._peek_token(source_code, current_pos)
            if open_paren and open_paren[0] == "(":
                has_paren = True
                current_pos = open_paren[2]
                current_pos = helper.skip_comments_and_whitespaces(source_code, current_pos)

        # Nesting-aware boundary detection
        boundary_idx: Optional[int] = None
        boundary_char = getattr(helper, "condition_boundary_char", None)
        if boundary_char == ":":
            idx = self._find_top_level_colon(source_code, current_pos)
            boundary_idx = idx if idx != -1 else None
        elif boundary_char is not None:
            idx = self._find_top_level_char(source_code, current_pos, boundary_char)
            boundary_idx = idx if idx != -1 else None
        else:
            boundary_idx = helper.extract_condition_boundary(source_code, current_pos)

        # Boundary path: parse expression strictly up to the separator
        if boundary_idx is not None:
            condition_expr = self._parse_pratt(
                source_code, current_pos, min_precedence=0, stop_at=boundary_idx
            )
            return condition_expr, boundary_idx

        # Standard parse (no explicit boundary)
        condition_expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
        if condition_expr:
            current_pos = condition_expr.pos_after

        if has_paren:
            current_pos = helper.skip_comments_and_whitespaces(source_code, current_pos)
            close_paren = self._peek_token(source_code, current_pos)
            if close_paren and close_paren[0] == ")":
                current_pos = close_paren[2]

        return condition_expr, current_pos

    # =====================================================================
    # FOR  (C-style with fallback to foreach)
    # =====================================================================
    def _parse_workflow_for(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> StatementNode:
        for_node = StatementNode(
            type=StatementType.FOREACH,
            target=None,
            collection=None,
            condition=None,
            update=None,
            body=[],
            pos=pos,
            pos_after=pos,
        )
        current_pos = token_data[2]

        c_for_ok = False
        if self.lang_helper.supports_traditional_c_for:
            snapshot_pos = current_pos
            c_for_ok = self._try_parse_c_for_header(source_code, current_pos, for_node)
            if c_for_ok:
                current_pos = for_node.pos_after
            else:
                # Roll back and reset node fields — will try foreach
                current_pos = snapshot_pos
                for_node.type = StatementType.FOREACH
                for_node.target = None
                for_node.collection = None
                for_node.condition = None
                for_node.update = None
                for_node.inits = []        # ← НОВОЕ
                for_node.updates = []      # ← НОВОЕ
                for_node.pos_after = pos

        if not c_for_ok:
            current_pos = self._parse_foreach_header(source_code, current_pos, for_node)

        for_node.body, current_pos = self._parse_workflow_body(source_code, current_pos)
        for_node.pos_after = current_pos
        return for_node
    
    def _try_parse_c_for_header(
        self,
        source_code: str,
        pos: int,
        for_node: StatementNode,
    ) -> bool:
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)

        open_paren = self._peek_token(source_code, current_pos)
        if not open_paren or open_paren[0] != "(":
            return False

        header_end = self._find_matching_paren(source_code, open_paren[2])
        if header_end == -1:
            return False
        if ";" not in source_code[open_paren[2]:header_end]:
            return False

        current_pos = open_paren[2]
        for_node.type = StatementType.FOR

        # ---------- init (comma-separated allowed) ----------
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        init_tok = self._peek_token(source_code, current_pos)
        if init_tok and init_tok[0] != ";":
            inits: List[ASTNode] = []
            while True:
                init_tok = self._peek_token(source_code, current_pos)
                if not init_tok:
                    return False

                init_node = None
                try:
                    init_node = self._parse_variable(source_code, current_pos, init_tok)
                except (NotImplementedError, AttributeError, ValueError):
                    init_node = None
                if init_node is None:
                    init_node = self._parse_expression_tree(source_code, current_pos, init_tok)
                if init_node is None:
                    return False

                # Unwrap pure expressions; keep ASSIGN nodes as-is.
                init_node = self._unwrap_expr(init_node)
                inits.append(init_node)
                current_pos = init_node.pos_after

                # comma operator?
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                comma = self._peek_token(source_code, current_pos)
                if comma and comma[0] == ",":
                    current_pos = comma[2]
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                    continue
                break

            if len(inits) == 1:
                for_node.target = inits[0]
            else:
                for_node.target = inits[0]
                for_node.inits = inits

        # consume init-section ';'
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        semi1 = self._peek_token(source_code, current_pos)
        if not semi1 or semi1[0] != ";":
            return False
        current_pos = semi1[2]

        # ---------- condition ----------
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        next_tok = self._peek_token(source_code, current_pos)
        if next_tok and next_tok[0] != ";":
            for_node.condition = self._parse_pratt(source_code, current_pos, min_precedence=0)
            if for_node.condition is None:
                return False
            current_pos = for_node.condition.pos_after

        # consume condition-section ';'
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        semi2 = self._peek_token(source_code, current_pos)
        if not semi2 or semi2[0] != ";":
            return False
        current_pos = semi2[2]

        # ---------- step (comma-separated allowed, i++ / i-- / i = i + 1) ----------
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        step_tok = self._peek_token(source_code, current_pos)
        if step_tok and step_tok[0] != ")":
            updates: List[ASTNode] = []
            while True:
                step_tok = self._peek_token(source_code, current_pos)
                if not step_tok:
                    return False

                step_node = self._parse_fallback_variable_or_expr(source_code, current_pos, step_tok)
                if step_node is None:
                    return False

                # Unwrap pure expression; keep ASSIGN nodes as-is.
                core = self._unwrap_expr(step_node)

                # `i++` / `i--` — postfix on VariableNode
                if isinstance(core, VariableNode):
                    after = self.lang_helper.skip_comments_and_whitespaces(source_code, core.pos_after)
                    pp = self._peek_token(source_code, after)
                    if pp and pp[0] in ("++", "--"):
                        core = UnaryOpNode(
                            op=pp[0], operand=core, is_postfix=True,
                            pos=core.pos, pos_after=pp[2],
                        )

                updates.append(core)
                current_pos = core.pos_after

                # comma operator?
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                comma = self._peek_token(source_code, current_pos)
                if comma and comma[0] == ",":
                    current_pos = comma[2]
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                    continue
                break

            if len(updates) == 1:
                for_node.update = updates[0]
            else:
                for_node.update = updates[0]
                for_node.updates = updates

        # consume ')'
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        close_paren = self._peek_token(source_code, current_pos)
        if not close_paren or close_paren[0] != ")":
            return False

        for_node.pos_after = close_paren[2]
        return True

    def _parse_foreach_header(self, source_code: str, pos: int, for_node: StatementNode) -> int:
        """
        Parses a foreach-style header:
          `(x : xs)`, `(x in xs)`, `x in xs`, `x in xs {`.
        Returns the position right after the header (before the body).

        Collection boundary uses _find_top_level_char (nesting-aware),
        so a nested `{...}` inside the collection does not falsely
        terminate it.
        """
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)

        has_paren = False
        open_paren = self._peek_token(source_code, current_pos)
        if open_paren and open_paren[0] == "(":
            has_paren = True
            current_pos = open_paren[2]
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # 1. Iterator target
        pure_prefix = self._parse_prefix(source_code, current_pos)
        if pure_prefix:
            if isinstance(pure_prefix, StatementNode) and pure_prefix.type == StatementType.EXPR:
                for_node.target = pure_prefix.value
            else:
                for_node.target = pure_prefix
            current_pos = pure_prefix.pos_after

        # 2. Separator ('in' or ':')
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        sep_token = self._peek_token(source_code, current_pos)
        if sep_token and sep_token[0] in ("in", ":"):
            current_pos = sep_token[2]

        # 3. Collection — nesting-aware boundary
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        boundary_char = self.lang_helper.foreach_collection_boundary
        boundary_idx: Optional[int] = None
        if boundary_char:
            idx = self._find_top_level_char(source_code, current_pos, boundary_char)
            boundary_idx = idx if idx != -1 else None

        collection_expr = self._parse_pratt(
            source_code, current_pos, min_precedence=0, stop_at=boundary_idx
        )
        if collection_expr:
            for_node.collection = collection_expr
            current_pos = collection_expr.pos_after
        elif boundary_idx is not None:
            current_pos = boundary_idx

        # 4. Closing paren
        if has_paren:
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            close_paren = self._peek_token(source_code, current_pos)
            if close_paren and close_paren[0] == ")":
                current_pos = close_paren[2]

        for_node.pos_after = current_pos
        return current_pos

    # =====================================================================
    # RETURN
    # =====================================================================
    def _parse_return_statement(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> StatementNode:
        start_ret = pos
        current_pos = token_data[2]
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        next_token = self._peek_token(source_code, current_pos)
        if next_token and next_token[0] in {";", "}"}:
            final_pos = next_token[2] if next_token[0] == ";" else current_pos
            return StatementNode(
                type=StatementType.RETURN,
                value=None,
                pos=start_ret,
                pos_after=final_pos,
            )

        expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
        current_pos = expr.pos_after if expr else current_pos

        semi = self._peek_token(source_code, current_pos)
        if semi and semi[0] == ";":
            current_pos = semi[2]

        return StatementNode(
            type=StatementType.RETURN,
            value=expr,
            pos=start_ret,
            pos_after=current_pos,
        )

    # =====================================================================
    # FALLBACK: variable / expression
    # =====================================================================
    def _parse_fallback_variable_or_expr(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> Optional[ASTNode]:
        """
        Safe fallback: try variable parsing, then expression parsing.
        Wraps plain expressions into StatementNode(EXPR) and consumes trailing ';'.

        If neither parser recognizes the token, returns ErrorNode
        (so the construct is not silently dropped by callers).
        """
        current_pos = pos
        node: Optional[ASTNode] = None

        try:
            node = self._parse_variable(source_code, current_pos, token_data)
        except (NotImplementedError, AttributeError, ValueError):
            node = None

        if node is None:
            expr_node = self._parse_expression_tree(source_code, current_pos, token_data)
            if expr_node:
                node = StatementNode(
                    type=StatementType.EXPR,
                    value=expr_node,
                    pos=current_pos,
                    pos_after=expr_node.pos_after,
                )
            else:
                return ErrorNode(
                    message=f"Unhandled token '{token_data[0]}' with role '{token_data[1]}'",
                    filename="",
                    bad_line=token_data[0],
                    pos=current_pos,
                    pos_after=token_data[2],
                )

        if node:
            current_pos = node.pos_after
        else:
            current_pos += 1

        semi = self._peek_token(source_code, current_pos)
        if semi and semi[0] == ";":
            current_pos = semi[2]
            if node:
                node.pos_after = current_pos

        return node

    # =====================================================================
    # RAISE / THROW
    # =====================================================================
    def _parse_raise_statement(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> StatementNode:
        """
        Parses `raise <expr>` (Python) / `throw <expr>;` (Java/C++/JS).
        Produces StatementNode(RAISE, value=expr).

        Supports bare re-throw `raise;` / `throw;` (C++) — value=None.
        """
        start_pos = pos
        current_pos = token_data[2]
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # Bare `raise;` / `throw;` (C++ re-throw)
        next_tok = self._peek_token(source_code, current_pos)
        if next_tok and next_tok[0] in (";", "}"):
            final_pos = next_tok[2] if next_tok[0] == ";" else current_pos
            return StatementNode(
                type=StatementType.RAISE,
                value=None,
                pos=start_pos,
                pos_after=final_pos,
            )

        # Parse the expression
        expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
        current_pos = expr.pos_after if expr else current_pos

        # Consume trailing ';'
        semi = self._peek_token(source_code, current_pos)
        if semi and semi[0] == ";":
            current_pos = semi[2]

        return StatementNode(
            type=StatementType.RAISE,
            value=expr,
            pos=start_pos,
            pos_after=current_pos,
        )



    # =====================================================================
    # DO / WHILE  (C-family `do { } while (c);` / Swift `repeat { } while c`)
    # =====================================================================
    def _parse_do_while(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> StatementNode:
        """
        Parses `do { body } while (cond);` (C-family) or
        `repeat { body } while cond` (Swift).

        Produces StatementNode(DO_WHILE, body=..., condition=...).
        """
        do_node = StatementNode(
            type=StatementType.DO_WHILE,
            body=[],
            condition=None,
            pos=pos,
            pos_after=pos,
        )
        current_pos = token_data[2]

        # 1. Body
        do_node.body, current_pos = self._parse_workflow_body(source_code, current_pos)

        # 2. Trailing `while`
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        while_tok = self._peek_token(source_code, current_pos)
        if not while_tok or while_tok[0] != "while":
            # No trailing while — leave node as-is (best-effort).
            do_node.pos_after = current_pos
            return do_node

        current_pos = while_tok[2]

        # 3. Condition
        condition_expr, current_pos = self._parse_workflow_condition(source_code, current_pos)
        do_node.condition = condition_expr

        # 4. Trailing ';' (C-family)
        semi = self._peek_token(source_code, current_pos)
        if semi and semi[0] == ";":
            current_pos = semi[2]

        do_node.pos_after = current_pos
        return do_node



    # =====================================================================
    # EXTENSION (Swift `extension Name: Base, Proto { body }`)
    # =====================================================================
    def _parse_extension_decl(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> StatementNode:
        """
        Parses Swift `extension Name: Base, Proto { body }`.

        Produces StatementNode(EXPR, target=VariableNode(Name), body=[...]).
        Base types are consumed but not stored yet — pending AstParserClass
        and its base_types field.
        """
        token_text, token_role, next_pos = token_data
        start_pos = pos
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)

        # 1. Target type name
        target_tok = self._peek_token(source_code, current_pos)
        if not target_tok or target_tok[1] not in ("identifier", "type"):
            return ErrorNode(
                message="Expected type name after 'extension'",
                filename="", bad_line=token_text,
                pos=current_pos, pos_after=current_pos + 1,
            )
        target_name = target_tok[0]
        target_pos = current_pos
        current_pos = target_tok[2]
        target_var = VariableNode(name=target_name, pos=target_pos, pos_after=current_pos)

        # 2. Optional `: Base, Proto` — bases consumed but not stored
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        colon = self._peek_token(source_code, current_pos)
        if colon and colon[0] == ":":
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, colon[2])
            while True:
                base_tok = self._peek_token(source_code, current_pos)
                if not base_tok or base_tok[1] not in ("identifier", "type"):
                    break
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, base_tok[2])
                comma = self._peek_token(source_code, current_pos)
                if comma and comma[0] == ",":
                    current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, comma[2])
                    continue
                break

        # 3. Body
        body, final_pos = self._parse_workflow_body(source_code, current_pos)

        return StatementNode(
            type=StatementType.EXPR,
            target=target_var,
            value=None,
            body=body,
            pos=start_pos,
            pos_after=final_pos,
        )
    