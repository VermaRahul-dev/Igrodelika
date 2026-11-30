
from typing import Any, List, Optional, Tuple

from .types import *

SUPPORTED_LANGS = ("py", "kt", "js", "cpp", "java", "swift", "default")

class AstParserA:
    """
    Abstract/Base layer for Igrodelika AST Parser Pipeline.
    Defines the core structural token scan loop and top-level dispatching.
    """
    
    def __init__(self, lang: str = "py"):
        self.lang = lang
        self.lang_helper = None
        self._bootstrap_helper(lang)

    def _bootstrap_helper(self, lang: str):
        if lang not in SUPPORTED_LANGS:
            raise ValueError(
                f"Unsupported language: {lang!r}. "
                f"Supported: {', '.join(SUPPORTED_LANGS)}."
            )
        match lang:
            case "py":
                from common.ast.helpers.py_helper import PYHelper
                self.lang_helper = PYHelper()
            case "kt":
                from common.ast.helpers.kt_helper import KTHelper
                self.lang_helper = KTHelper()
            case "js":
                from common.ast.helpers.js_helper import JSHelper
                self.lang_helper = JSHelper()
            case "cpp":
                from common.ast.helpers.cpp_helper import CPPHelper
                self.lang_helper = CPPHelper()
            case "java":
                from common.ast.helpers.java_helper import JAVAHelper
                self.lang_helper = JAVAHelper()
            case "swift":
                from common.ast.helpers.swift_helper import SwiftHelper
                self.lang_helper = SwiftHelper()
            case "default":
                # Pseudo-C-like baseline (calculator / generic expression parsing).
                from common.ast.helpers.base_helper import BaseHelper
                self.lang_helper = BaseHelper()

    def _peek_token(self, source_code: str, pos: int) -> Optional[Tuple[str, str, int]]:
        """
        Scans the source code to inspect the next token without advancing the main pointer.
        Returns: Tuple[token_text, token_role, next_pos] or None
        """
        if pos >= len(source_code):
            return None
            
        pos = self.lang_helper.skip_whitespaces(source_code, pos)
        if pos >= len(source_code):
            return None
        
        return self.lang_helper.match_token(source_code, pos)

    def parse(self, source_code: str, file_path: str = "") -> ModuleNode:
        """
        Core structural loop. Drives token scanning and aggregates nodes into a ModuleNode structure.
        """
        module_node = ModuleNode(
            file_path=file_path,
            source_bytes=source_code.encode('utf-8'),
            global_body=[],
            imports=set(),
            errors=[],
            line_number=0,
            col_offset=0,
            pos=0,
            pos_after=len(source_code)
        )

        current_pos = 0

        while current_pos < len(source_code):
            current_pos = self.lang_helper.skip_whitespaces(source_code, current_pos)
            if current_pos >= len(source_code):
                break

            token_data = self._peek_token(source_code, current_pos)
            if not token_data:
                # Если токен не распознан вообще (лексическая ошибка на верхнем уровне)
                module_node.errors.append(ErrorNode(
                    message=f"Lexical error: Unable to tokenize at position {current_pos}",
                    filename=file_path,
                    bad_line=source_code[current_pos:current_pos + 20],  # берем кусочек строки для контекста
                    pos=current_pos,
                    pos_after=current_pos + 1
                ))
                current_pos += 1
                continue

            token_text, token_role, next_pos = token_data

            # 1. Извлекаем глобальные импорты верхнего уровня
            if token_role == "import":
                module_node.imports.add(token_text)
                current_pos = next_pos
                continue

            # 2. Пропускаем технические разделители строк (точки с запятой)
            if token_text == ";":
                current_pos = next_pos
                continue

            # 3. Запуск каскадного конвейера парсинга (MRO)
            node = self._parse_next_node(source_code, current_pos, token_data)
            
            if node:
                if isinstance(node, ErrorNode):
                    module_node.errors.append(node)
                else:
                    module_node.global_body.append(node)
                current_pos = node.pos_after
            else:
                # Регистрируем ошибку только если встретили действительно неизвестный синтаксис
                module_node.errors.append(ErrorNode(
                    message=f"Unhandled token '{token_text}' with role '{token_role}' at core pipeline layer",
                    filename=file_path,
                    bad_line=token_text,
                    pos=current_pos,
                    pos_after=next_pos
                ))
                current_pos = next_pos

        return module_node

    def _parse_next_node(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> Optional[ASTNode]:
        """
        Unified routing junction that decides which parsing branch to trigger based on the token's role.
        """
        token_text, token_role, next_pos = token_data
        
        match token_role:
          
            case 'enum':
                return self._parse_enum(source_code, pos, token_data)
            case 'class': 
                return self._parse_class(source_code, pos, token_data)
            case 'method': 
                return self._parse_method(source_code, pos, token_data)
            case 'workflow': 
                return self._parse_workflow(source_code, pos, token_data)
            case 'annotation': 
                return self._parse_annotations(source_code, pos, token_data)
            case 'generic_decl': 
                return self._parse_generics(source_code, pos, token_data)
            case 'extension':
                return self._parse_extensions(source_code, pos, token_data)
            case 'comment': 
                return self._parse_comment(source_code, pos, token_data)
            case 'type' | 'specifier' | 'identifier':
                # C-family: `int foo(...) { ... }` — method disguised as variable
                if token_role in ('type', 'specifier') and self.lang_helper.is_start_method(source_code, pos):
                    return self._parse_method(source_code, pos, token_data)
                if token_role == 'identifier' and self.lang_helper.is_start_method(source_code, pos):
                    return self._parse_method(source_code, pos, token_data)
                return self._parse_variable(source_code, pos, token_data) 
            case _: 
               # Все остальные токены напрямую уходят в дерево выражений Пратта
                return self._parse_expression_tree(source_code, pos, token_data)

    # --- СЛОТЫ-ЗАГЛУШКИ ДЛЯ НАСЛЕДОВАНИЯ (Будут переопределены в дочерних классах) ---
    def _parse_enum(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()       
    def _parse_class(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_method(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_variable(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_workflow(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_annotations(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_generics(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()    
    def _parse_extensions(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_comment(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()
    def _parse_expression_tree(self, source_code: str, pos: int, token_data) -> ASTNode: raise NotImplementedError()



    def _resolve_callee_name(self, node: Any) -> str:
        """
        [Base Utility] Recursively resolves the string path of a function, 
        method, or annotation path (e.g., AccessNode(Map, of) -> 'Map.of').
        """
     
        if isinstance(node, VariableNode): return node.name
        if isinstance(node, AccessNode):
            left_name = self._resolve_callee_name(node.object)
            return f"{left_name}.{node.property}" if left_name else node.property
        return ""



    def _find_matching_paren(self, source_code: str, open_pos: int) -> int:
        """
        Scan from `open_pos` (the char right after an opening '(')
        to its matching ')'. Handles nested (), [], {} and skips
        string literals and comments.

        Returns the absolute index of the matching ')' or -1.
        """
        depth_paren = 1
        depth_bracket = 0
        depth_brace = 0
        i = open_pos
        n = len(source_code)

        while i < n:
            ch = source_code[i]

            # String literals — skip entirely (with escape handling)
            if ch in ('"', "'"):
                quote = ch
                i += 1
                while i < n:
                    if source_code[i] == '\\' and i + 1 < n:
                        i += 2
                        continue
                    if source_code[i] == quote:
                        i += 1
                        break
                    i += 1
                continue

            # Comments — skip // and /* */
            if ch == '/' and i + 1 < n:
                if source_code[i + 1] == '/':
                    j = source_code.find('\n', i + 2)
                    i = j if j != -1 else n
                    continue
                if source_code[i + 1] == '*':
                    j = source_code.find('*/', i + 2)
                    i = j + 2 if j != -1 else n
                    continue

            if ch == '(':
                depth_paren += 1
            elif ch == ')':
                depth_paren -= 1
                if depth_paren == 0:
                    return i
            elif ch == '[':
                depth_bracket += 1
            elif ch == ']':
                depth_bracket -= 1
            elif ch == '{':
                depth_brace += 1
            elif ch == '}':
                depth_brace -= 1

            i += 1

        return -1

    def _find_top_level_colon(self, source_code: str, start: int) -> int:
        """
        Find ':' at depth 0 (skipping (), [], {}, string literals, comments).
        Used by Python's `extract_condition_boundary` so that slice-colons
        (`x[1:3]`) do not falsely terminate the condition.

        Returns absolute index or -1.
        """
        depth = 0
        i = start
        n = len(source_code)

        while i < n:
            ch = source_code[i]

            if ch in ('"', "'"):
                quote = ch
                i += 1
                while i < n:
                    if source_code[i] == '\\' and i + 1 < n:
                        i += 2
                        continue
                    if source_code[i] == quote:
                        i += 1
                        break
                    i += 1
                continue

            if ch == '/' and i + 1 < n:
                if source_code[i + 1] == '/':
                    j = source_code.find('\n', i + 2)
                    i = j if j != -1 else n
                    continue
                if source_code[i + 1] == '*':
                    j = source_code.find('*/', i + 2)
                    i = j + 2 if j != -1 else n
                    continue

            if ch in '([{':
                depth += 1
            elif ch in ')]}':
                depth -= 1
            elif ch == ':' and depth == 0:
                return i

            i += 1

        return -1

    def _find_top_level_char(self, source_code: str, start: int, target_char: str) -> int:
        """
        Find `target_char` at depth 0 (skipping (), [], {}, string literals,
        comments). Used by Swift's `extract_condition_boundary` and
        `foreach_collection_boundary` so that a nested `{...}` inside a
        collection/condition does not falsely terminate it.

        Returns absolute index or -1.
        """
        depth = 0
        i = start
        n = len(source_code)

        while i < n:
            ch = source_code[i]

            if ch in ('"', "'"):
                quote = ch
                i += 1
                while i < n:
                    if source_code[i] == '\\' and i + 1 < n:
                        i += 2
                        continue
                    if source_code[i] == quote:
                        i += 1
                        break
                    i += 1
                continue

            if ch == '/' and i + 1 < n:
                if source_code[i + 1] == '/':
                    j = source_code.find('\n', i + 2)
                    i = j if j != -1 else n
                    continue
                if source_code[i + 1] == '*':
                    j = source_code.find('*/', i + 2)
                    i = j + 2 if j != -1 else n
                    continue

            if depth == 0 and ch == target_char:
                return i

            if ch in '([{':
                depth += 1
            elif ch in ')]}':
                depth -= 1

            i += 1

        return -1



    def _unwrap_expr(self, node: Optional[ASTNode]) -> Optional[ASTNode]:
        """
        Unwrap `StatementNode(EXPR)` into its inner expression.
        All other nodes (including ASSIGN statements) are returned unchanged.
        """
        if isinstance(node, StatementNode) and node.type == StatementType.EXPR:
            return node.value
        return node


    def _parse_generic_args_simple(
        self,
        source_code: str,
        pos: int,
    ) -> Tuple[List[TypeNode], int]:
        """
        Simple generic-argument scanner for <T, U, ...>.
        Does NOT handle nested generics or bounds — use _parse_generic_bound_args
        (AstParserGenerics) for full support.
        Returns (args, pos_after_gt) or ([], pos) if no '<' at pos.
        """
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        tok = self._peek_token(source_code, current)
        if not tok or tok[0] != "<":
            return [], pos

        current = tok[2]
        args: List[TypeNode] = []
        while True:
            current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)
            t = self._peek_token(source_code, current)
            if not t:
                return args, current
            if t[0] == ">":
                return args, t[2]
            if t[1] in ("identifier", "type"):
                args.append(TypeNode(name=t[0], pos=current, pos_after=t[2]))
                current = self.lang_helper.skip_comments_and_whitespaces(source_code, t[2])
                comma = self._peek_token(source_code, current)
                if comma and comma[0] == ",":
                    current = self.lang_helper.skip_comments_and_whitespaces(source_code, comma[2])
                    continue
                continue
            # Unexpected — skip
            current = t[2]