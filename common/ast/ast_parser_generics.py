from __future__ import annotations

from typing import List, Optional, Tuple

from .ast_parser_func import AstParserFunc
from .enums import *
from .types import *


class AstParserGenerics(AstParserFunc):
    """
    Generics / extensions layer.

    Provides `_parse_generic_declaration` — a utility used by AstParserClass
    and (potentially) by AstParserFunc for method-level generics.

    Slots implemented:
      * _parse_generics    (case 'generic_decl' in _parse_next_node)
      * _parse_extensions  (case 'extension'   in _parse_next_node)
    """

    # =====================================================================
    # GENERIC PARAMETERS:  <T>, <T extends U>, <T: Codable>, <typename T>
    # =====================================================================
    def _parse_generic_declaration(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[List[GenericNode], int]:
        """
        Parse a generic-parameter list.

        `pos` may point at:
          * '<'                     — <T, U extends V, ...>
          * 'template'              — template<typename T, int N> ...

        Returns (params, pos_after_closing_'>').
        If no generic list is present, returns ([], pos) — pos unchanged.
        """
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)

        # C++ template<...>
        tok = self._peek_token(source_code, current)
        if tok and tok[0] == "template":
            current = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])

        tok = self._peek_token(source_code, current)
        if not tok or tok[0] != "<":
            return [], pos  # no generic list

        current = tok[2]
        params: List[GenericNode] = []

        while True:
            current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)

            # closing '>'
            close = self._peek_token(source_code, current)
            if not close:
                return params, current
            if close[0] == ">":
                return params, close[2]

            # C++ `typename T` / `class T`
            tok = self._peek_token(source_code, current)
            if tok and tok[0] in ("typename", "class", "struct"):
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
                tok = self._peek_token(source_code, current)

            # Non-type template param: `int N` (C++)
            if tok and tok[1] == "type":
                bound_type = TypeNode(name=tok[0], pos=current, pos_after=tok[2])
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, tok[2])
                tok = self._peek_token(source_code, current)
                # Expect identifier (N)
                if not tok or tok[1] != "identifier":
                    return params, current
                name = tok[0]
                current = tok[2]
                params.append(GenericNode(name=name, bound=bound_type, pos=current, pos_after=current))
                # NOTE: bound here is really "type of N", but GenericNode.bound is TypeNode — acceptable.
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)
                sep = self._peek_token(source_code, current)
                if sep and sep[0] == ",":
                    current = sep[2]
                    continue
                if sep and sep[0] == ">":
                    return params, sep[2]
                return params, current

            # Regular generic param: identifier
            if not tok or tok[1] != "identifier":
                return params, current

            param_name = tok[0]
            param_pos = current
            current = tok[2]
            current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)

            # Optional bound: `: T` / `extends T` / `super T` / `= T`
            bound_node: Optional[TypeNode] = None
            sep = self._peek_token(source_code, current)
            if sep and sep[0] in (":", "extends"):
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, sep[2])
                bound_node, current = self._parse_generic_bound_type(source_code, current)
            elif sep and sep[0] == "super":
                # lower bound — parse and store as bound
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, sep[2])
                bound_node, current = self._parse_generic_bound_type(source_code, current)
            elif sep and sep[0] == "=":
                # C++ default — parse and ignore (or store as bound)
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, sep[2])
                _, current = self._parse_generic_bound_type(source_code, current)

            current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)
            params.append(GenericNode(name=param_name, bound=bound_node, pos=param_pos, pos_after=current))

            # Next separator: ',' or '>'
            sep = self._peek_token(source_code, current)
            if not sep:
                return params, current
            if sep[0] == ",":
                current = sep[2]
                continue
            if sep[0] == ">":
                return params, sep[2]

            # Unexpected token — stop
            return params, current

    def _parse_generic_bound_type(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[Optional[TypeNode], int]:
        """
        Parse a bound type: `Comparable<T>`, `Codable`, `Type & Other` (Java).
        Returns (TypeNode or None, pos_after).
        """
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        tok = self._peek_token(source_code, current)
        if not tok or tok[1] not in ("type", "identifier"):
            return None, current

        type_name = tok[0]
        type_pos = current
        current = tok[2]
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)

        args: List[TypeNode] = []

        # `<...>` args on the bound type
        next_tok = self._peek_token(source_code, current)
        if next_tok and next_tok[0] == "<":
            inner, current = self._parse_generic_bound_args(source_code, next_tok[2])
            args = inner

        return TypeNode(name=type_name, arguments=args, pos=type_pos, pos_after=current), current

    def _parse_generic_bound_args(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[List[TypeNode], int]:
        """Parse `<A, B, ...>` inside a bound type."""
        args: List[TypeNode] = []
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        while True:
            current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)
            tok = self._peek_token(source_code, current)
            if not tok:
                return args, current
            if tok[0] == ">":
                return args, tok[2]
            if tok[0] == ",":
                current = tok[2]
                continue
            if tok[1] in ("type", "identifier"):
                arg_name = tok[0]
                arg_pos = current
                current = tok[2]
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)
                inner_args: List[TypeNode] = []
                inner_tok = self._peek_token(source_code, current)
                if inner_tok and inner_tok[0] == "<":
                    inner_args, current = self._parse_generic_bound_args(source_code, inner_tok[2])
                args.append(TypeNode(name=arg_name, arguments=inner_args, pos=arg_pos, pos_after=current))
                continue
            current = tok[2]

    # =====================================================================
    # SLOT: case 'generic_decl' — reserved for standalone declarations
    # =====================================================================
    def _parse_generics(self, source_code: str, pos: int, token_data) -> Optional[ASTNode]:
        """
        Slot for _parse_next_node case 'generic_decl'.
        Currently unused (no token role 'generic_decl' is produced).
        Falls back to expression parsing.
        """
        return self._parse_expression_tree(source_code, pos, token_data)

    def _parse_extensions(self, source_code: str, pos: int, token_data) -> Optional[ASTNode]:
        """
        Slot for _parse_next_node case 'extension'.
        Not used: Swift extensions are handled as WorkflowType.EXTENSION
        (see _parse_extension_decl in AstParserWorkflow).
        """
        return None