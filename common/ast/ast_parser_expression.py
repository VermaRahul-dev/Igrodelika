from __future__ import annotations

from .ast_parser_a import AstParserA
from .types import *


class AstParserExpression(AstParserA):
    """
    Expression parsing layer implementing the Pratt Parsing algorithm.
    Accurately structures pure math, nested calls, statements and variable types.
    """

    def _parse_expression_tree(self, source_code: str, pos: int, token_data=None) -> Optional[ASTNode]:
        """
        Public boundary method that kicks off expression parsing at the lowest baseline precedence.
        """
        return self._parse_pratt(source_code, pos, min_precedence=0)

    def _parse_pratt(
        self,
        source_code: str,
        pos: int,
        min_precedence: int,
        stop_at: Optional[int] = None,
    ) -> Optional[ASTNode]:
        """
        Core control cycle of Top-Down Operator Precedence (Pratt Parser).

        `stop_at` — optional absolute position. If set, the parser never
        advances beyond it. Used by callers that need to isolate a condition
        (e.g. Python `if x:` / Swift `if x {`) from the following block
        delimiter *without* slicing source_code.

        `stop_at` is also forwarded to _parse_prefix so that prefix constructs
        like `{ ... }` initializer lists or `<...>` generics cannot swallow
        the boundary delimiter.
        """
        left_node = self._parse_prefix(source_code, pos, stop_at=stop_at)
        if not left_node or isinstance(left_node, ErrorNode):
            return left_node

        current_pos = left_node.pos_after

        while True:
            # Hard boundary: never cross `stop_at`.
            if stop_at is not None and current_pos >= stop_at:
                break

            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

            # Re-check after whitespace skipping — could have moved past stop_at.
            if stop_at is not None and current_pos >= stop_at:
                break

            next_token_data = self._peek_token(source_code, current_pos)
            if not next_token_data:
                break

            next_text, next_role, next_next_pos = next_token_data
            next_precedence = self.lang_helper.get_operator_precedence(next_text)

            if next_precedence <= min_precedence:
                break

            left_node = self._parse_infix(
                source_code, current_pos, left_node, next_token_data, next_precedence
            )
            if isinstance(left_node, ErrorNode):
                break

            current_pos = left_node.pos_after

        return left_node

    # =====================================================================
    # СТАДИЯ 1: ПРЕФИКСЫ (Nud - Null Denominator)
    # =====================================================================
    def _parse_prefix(
        self,
        source_code: str,
        pos: int,
        stop_at: Optional[int] = None,
    ) -> Optional[ASTNode]:
        """
        Parses literals, groupings, collections, identifiers, or unary ops
        occupying the absolute beginning of an expression.

        `stop_at` — optional absolute position. If set, prefix constructs
        (type-constructor with `{`/`<`/`(`) are NOT entered when the opening
        token sits at or beyond `stop_at`. This prevents a boundary `{`
        (e.g. Swift `for x in xs { ... }`) from being treated as an
        initializer list / dict literal.
        """
        pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        if stop_at is not None and pos >= stop_at:
            return None

        token_data = self._peek_token(source_code, pos)
        if not token_data:
            return None

        token_text, token_role, next_pos = token_data

        # 0. `new X(...)` (Java/C++/JS/C#)
        if self.lang_helper.supports_new_operator and token_text == "new":
            return self._parse_new_expression(source_code, pos, token_data)

        # 1. Унарные операции (-x, not flag, !valid)
        if self.lang_helper.is_unary_operator(token_text):
            unary_prec = self.lang_helper.get_unary_precedence(token_text)
            operand = self._parse_pratt(source_code, next_pos, unary_prec, stop_at=stop_at)
            if not operand:
                return ErrorNode(
                    message=f"Expected expression after unary operator '{token_text}'",
                    filename="", bad_line=token_text, pos=next_pos, pos_after=next_pos
                )

            return self._fold_unary_constant(token_text, operand, pos)

        # 2. Группировка `(a + b)` или tuple `(a, b, ...)`
        if token_text == "(":
            return self._parse_parenthesis_or_tuple(source_code, pos, stop_at=stop_at)

        # 3. Литералы коллекций и констант
        if token_text == "[":
            return self._parse_list_literal(source_code, pos)
        if token_text == "{":
            if stop_at is not None and pos >= stop_at:
                return None
            return self._parse_dict_literal(source_code, pos)

        if token_role == "literal":
            return LiteralNode(
                value=self.lang_helper.cast_literal_value(token_text),
                pos=pos, pos_after=next_pos
            )

        # 4. Идентификаторы, типы и явные конструкторы C++/Java (std::map<...>{...})
        if token_role in ("type", "identifier"):
            check_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)

            if stop_at is not None and check_pos >= stop_at:
                if token_role == "identifier":
                    return VariableNode(name=token_text, pos=pos, pos_after=next_pos)
                return TypeNode(name=token_text, pos=pos, pos_after=next_pos)

            next_tok_data = self._peek_token(source_code, check_pos)

            if next_tok_data:
                next_text, _, _ = next_tok_data
                if next_text in ("<", "{", "(") and self.lang_helper.supports_type_constructors:
                    return self._parse_type_constructor(source_code, pos, token_data)

            if token_role == "identifier":
                return VariableNode(name=token_text, pos=pos, pos_after=next_pos)

            return TypeNode(name=token_text, pos=pos, pos_after=next_pos)

        return None


    # =====================================================================
    # PARENTHESIS OR TUPLE
    # =====================================================================
    def _parse_parenthesis_or_tuple(
        self,
        source_code: str,
        pos: int,
        stop_at: Optional[int] = None,
    ) -> ASTNode:
        """
        Parse either a grouping `(expr)` or a tuple literal `(a, b, ...)`.
        Empty `()` returns an empty TupleNode.
        """
        start_paren_pos = pos
        token_data = self._peek_token(source_code, pos)  # '('
        if not token_data:
            return ErrorNode(
                message="Expected '('", filename="", bad_line="(",
                pos=pos, pos_after=pos + 1,
            )

        current_pos = token_data[2]
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)

        # Empty tuple `()`
        close_tok = self._peek_token(source_code, current_pos)
        if close_tok and close_tok[0] == ")":
            return TupleNode(
                elements=[],
                pos=start_paren_pos,
                pos_after=close_tok[2],
            )

        # First element
        first_expr = self._parse_pratt(source_code, current_pos, min_precedence=0, stop_at=stop_at)
        if not first_expr:
            return ErrorNode(
                message="Expected expression inside parenthesis",
                filename="", bad_line="(",
                pos=current_pos, pos_after=current_pos,
            )

        after_first_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, first_expr.pos_after)
        next_tok = self._peek_token(source_code, after_first_pos)

        # Tuple: `(a, b, ...)`
        if next_tok and next_tok[0] == ",":
            elements: List[BaseExpression] = [first_expr]
            current_pos = next_tok[2]

            while True:
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                tok = self._peek_token(source_code, current_pos)
                if not tok:
                    return ErrorNode(
                        message="Missing closing parenthesis ')'",
                        filename="", bad_line=")",
                        pos=current_pos, pos_after=current_pos + 1,
                    )
                if tok[0] == ")":
                    return TupleNode(
                        elements=elements,
                        pos=start_paren_pos,
                        pos_after=tok[2],
                    )

                elem = self._parse_pratt(source_code, current_pos, min_precedence=0, stop_at=stop_at)
                if not elem:
                    return ErrorNode(
                        message="Expected tuple element",
                        filename="", bad_line=",",
                        pos=current_pos, pos_after=current_pos + 1,
                    )
                elements.append(elem)
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, elem.pos_after)
                sep = self._peek_token(source_code, current_pos)
                if sep and sep[0] == ",":
                    current_pos = sep[2]
                    continue
                if sep and sep[0] == ")":
                    return TupleNode(
                        elements=elements,
                        pos=start_paren_pos,
                        pos_after=sep[2],
                    )
                return ErrorNode(
                    message="Expected ',' or ')' in tuple",
                    filename="", bad_line=")",
                    pos=current_pos, pos_after=current_pos + 1,
                )

        # Grouping `(expr)`
        if next_tok and next_tok[0] == ")":
            first_expr.pos_after = next_tok[2]
            return first_expr

        return ErrorNode(
            message="Missing closing parenthesis ')'",
            filename="", bad_line=")",
            pos=after_first_pos, pos_after=after_first_pos + 1,
        )

    # =====================================================================
    # СТАДИЯ 2: ИНФИКСЫ И ПОСТФИКСЫ (Led - Left Denominator)
    # =====================================================================
    def _parse_infix(self, source_code: str, pos: int, left_node: ASTNode, token_data: Tuple[str, str, int], current_precedence: int) -> ASTNode:
        """
        Consumes the next operator and knits the incoming left expression with
        subsequent right-hand expressions into unified tree components.
        """
        token_text, token_role, next_pos = token_data

        # =====================================================================
        # 1. СТРУКТУРНЫЙ ПЕРЕХВАТ ОПЕРАТОРОВ ДОСТУПА (Динамический опрос хелпера)
        # =====================================================================
        if token_text in self.lang_helper.access_operators:
            next_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)
            prop_token_data = self._peek_token(source_code, next_pos)
            
            if not prop_token_data:
                return ErrorNode(
                    message=f"Expected identifier after '{token_text}'", 
                    filename="", bad_line=token_text, pos=next_pos, pos_after=next_pos + 1
                )
                
            prop_text, prop_role, prop_next_pos = prop_token_data  
            if prop_role != "identifier":
                return ErrorNode(
                    message=f"Expected property identifier after '{token_text}', got '{prop_text}'", 
                    filename="", bad_line=prop_text, pos=next_pos, pos_after=prop_next_pos
                )
                
            return AccessNode(
                object=left_node, 
                property=prop_text, 
                pos=left_node.pos, 
                pos_after=prop_next_pos
            )

        # =====================================================================
        # 2. ВЫЗОВЫ ФУНКЦИЙ И МЕТОДОВ (callee(arguments...))
        # =====================================================================
        if token_text == "(":
            return self._parse_call_expression(source_code, next_pos, left_node)

        # =====================================================================
        # 2.3. ПОДПИСЬ: obj[index] / obj[start:stop:step]
        # =====================================================================
        if token_text == "[":
            return self._parse_subscript_expression(source_code, pos, left_node, token_data)

        # =====================================================================
        # 2.5. ПОСТФИКСНЫЕ ++ / -- (i++, i--)
        # =====================================================================
        if token_text in ("++", "--"):
            return UnaryOpNode(
                op=token_text,
                operand=left_node,
                is_postfix=True,
                pos=left_node.pos,
                pos_after=next_pos,
            )

        # =====================================================================
        # 3. СТАНДАРТНЫЕ БИНАРНЫЕ МАТЕМАТИЧЕСКИЕ И ЛОГИЧЕСКИЕ ОПЕРАТОРЫ
        # =====================================================================
        if self.lang_helper.is_infix_operator(token_text):
            # Правая ассоциативность — из декларативного флага хелпера
            associativity_adjustment = 1 if token_text in self.lang_helper.right_associative_operators else 0
            
            right_node = self._parse_pratt(source_code, next_pos, current_precedence - associativity_adjustment)
            
            if not right_node or isinstance(right_node, ErrorNode):
                return ErrorNode(
                    message=f"Missing right-hand expression for operator '{token_text}'", 
                    filename="", bad_line=token_text, pos=next_pos, pos_after=next_pos
                )

            raw_binary = BinaryOpNode(
                left=left_node, 
                op=token_text, 
                right=right_node, 
                pos=left_node.pos, 
                pos_after=right_node.pos_after
            )
            
            return self._transform_infix_node(raw_binary, source_code)
    
    # =====================================================================
    # ОБЯЗАТЕЛЬНОЕ ПЕРЕОПРЕДЕЛЕНИЕ СЛОТОВ БАЗОВОГО КЛАССА (MRO КОНВЕЙЕР)
    # =====================================================================

    def _parse_comment(self, source_code: str, pos: int, token_data) -> ASTNode:
        """
        [SLOT] Overrides base implementation to parse standalone comments safely.
        """
        token_text, _, next_pos = token_data
        
        comment_type = "block" if (token_text.startswith("/*") or token_text.startswith("'''") or token_text.startswith('"""')) else "inline"
        is_doc = token_text.startswith("/**") or token_text.startswith('"""')
        
        clean_text = token_text
        for marker in ("//", "/*", "*/", "'''", '"""', "#"):
            clean_text = clean_text.replace(marker, "")
            
        return CommentNode(
            text=clean_text.strip(),
            type=comment_type,
            is_doc=is_doc,
            pos=pos,
            pos_after=next_pos
        )

    def _parse_variable(
        self,
        source_code: str,
        pos: int,
        token_data,
        is_class_member_context: bool = False,
    ) -> Optional[ASTNode]:
        """
        [SLOT] Overrides base configuration to parse typed variable declarations
        ('int a = 10', 'var a: Int = 10') directly at the module boundary level.
        """
        token_text, token_role, next_pos = token_data
        
        type_hint_node = None
        var_name = ""
        is_mutable = True
        current_pos = pos

        # --- СЦЕНАРИЙ А: C++/Java (Начинается с типа данных: 'int a = ...') ---
        if token_role == "type":
            type_hint_node = TypeNode(name=token_text, pos=pos, pos_after=next_pos)
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)
            
            ident_data = self._peek_token(source_code, current_pos)
            if ident_data:
                ident_text, ident_role, ident_next = ident_data
                if ident_role in ("identifier", "specifier"):
                    var_name = ident_text
                    current_pos = ident_next
                else:
                    return self._fallback_to_expression(source_code, pos, token_data)
            else:
                return self._fallback_to_expression(source_code, pos, token_data)

        # --- СЦЕНАРИЙ Б: Kotlin/Swift/JS (Начинается со спецификатора: 'var a', 'let a') ---
        elif token_role == "specifier":
            is_mutable = (token_text in ("var", "let")) and (token_text != "const")
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)
            
            ident_data = self._peek_token(source_code, current_pos)
            if ident_data:
                ident_text, ident_role, ident_next = ident_data
                if ident_role in ("identifier", "specifier"):
                    var_name = ident_text
                    current_pos = ident_next
                    
                    # Ищем возможную аннотацию типа через двоеточие (a: Int)
                    after_ident_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
                    colon_data = self._peek_token(source_code, after_ident_pos)
                    if colon_data:
                        colon_text, _, colon_next = colon_data
                        if colon_text == ":":
                            type_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, colon_next)
                            type_data = self._peek_token(source_code, type_pos)
                            if type_data:
                                type_text, type_role, type_next = type_data
                                if type_role in ("type", "identifier"):
                                    type_hint_node = TypeNode(name=type_text, pos=type_pos, pos_after=type_next)
                                    current_pos = type_next
                else:
                    return ErrorNode(message="Expected identifier after specifier", filename="", bad_line=ident_text, pos=current_pos, pos_after=ident_next)
            else:
                return ErrorNode(message="Expected identifier after specifier", filename="", bad_line="", pos=current_pos, pos_after=current_pos + 1)

        # --- СЦЕНАРИЙ В: Python / Общий операнд (Начинается с имени 'a: int = 10') ---
        elif token_role == "identifier":
            var_name = token_text
            current_pos = next_pos
            
            after_ident_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            colon_data = self._peek_token(source_code, after_ident_pos)
            if colon_data:
                colon_text, _, colon_next = colon_data
                if colon_text == ":":
                    type_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, colon_next)
                    type_data = self._peek_token(source_code, type_pos)
                    if type_data:
                        type_text, type_role, type_next = type_data
                        if type_role in ("type", "identifier"):
                            type_hint_node = TypeNode(name=type_text, pos=type_pos, pos_after=type_next)
                            current_pos = type_next
        else:
            return self._fallback_to_expression(source_code, pos, token_data)

        # Строим итоговый объект переменной (LHS)
        target_var = VariableNode(
            name=var_name,
            type_hint=type_hint_node,
            is_mutable=is_mutable,
            pos=pos,
            pos_after=current_pos
        )

        # --- ПРОДВИГАЕМ УКАЗАТЕЛЬ ЧЕРЕЗ ПРОБЕЛЫ К ЗНАКУ РАВЕНСТВА ---
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        assign_data = self._peek_token(source_code, current_pos)
        
        if assign_data:
            assign_text, _, assign_next = assign_data
            if assign_text in ("=", ":="):
                # Запускаем разбор правой части (RHS)
                right_node = self._parse_pratt(source_code, assign_next, min_precedence=0)
                if not right_node or isinstance(right_node, ErrorNode):
                    return right_node
                    
                target_var.initial_value = right_node

                # ВАЖНО: ';' здесь НЕ съедаем — это делает вызывающий
                # (_parse_statement_stream / parse / _try_parse_c_for_header).
                return StatementNode(
                    type=StatementType.ASSIGN,
                    target=target_var,
                    value=right_node,
                    pos=pos,
                    pos_after=right_node.pos_after,
                )

        # Если знака равенства не было, но это была 'val'/'var'/'int' декларация без присваивания
        # (например, просто объявление свойства класса), возвращаем саму переменную
        if token_role in ("specifier", "type"):
            return target_var

        # Python-style `name: str` inside a class body — still a property (type hint without default)
        if is_class_member_context and type_hint_node is not None:
            return target_var

        # Фолбэк для обычных идентификаторов, оказавшихся внутри выражений
        return self._fallback_to_expression(source_code, pos, token_data)

    def _fallback_to_expression(self, source_code: str, pos: int, token_data) -> ASTNode:
        """
        [Helper] Safely rolls back to pure expression tree parsing.

        NOTE: trailing ';' is NOT consumed here — the caller
        (_parse_statement_stream / parse) is responsible for that.
        """
        expr_node = self._parse_expression_tree(source_code, pos, token_data)
        if not expr_node or isinstance(expr_node, ErrorNode):
            return expr_node

        if isinstance(expr_node, StatementNode):
            return expr_node

        return StatementNode(
            type=StatementType.EXPR,
            target=None,
            value=expr_node,
            pos=expr_node.pos,
            pos_after=expr_node.pos_after,
        )
    
    # =====================================================================
    # СТРУКТУРНЫЕ ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ СБОРКИ ВЫРАЖЕНИЙ
    # =====================================================================
    def _parse_call_expression(self, source_code: str, pos: int, callee: ASTNode) -> ASTNode:
        """
        Collects independent functional execution arguments and constructs a unified CallNode,
        safely guarded against infinite loops on missing delimiters.
        """
        args = []
        current_pos = pos
        
        while True:
            start_loop_pos = current_pos  # Локальный трекер безопасности
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            
            token_data = self._peek_token(source_code, current_pos)
            if not token_data: 
                break
                
            token_text, _, next_pos = token_data
            if token_text == ")":
                current_pos = next_pos
                break

            expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
            if expr: 
                args.append(expr)
                # Гарантируем продвижение вперед на основе ноды
                current_pos = max(expr.pos_after, current_pos + 1) if not isinstance(expr, ErrorNode) else next_pos
            else:
                current_pos = next_pos

            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            next_token_data = self._peek_token(source_code, current_pos)
            if not next_token_data: 
                break
                
            next_text, _, next_next_pos = next_token_data
            if next_text == ",": 
                current_pos = next_next_pos
            elif next_text == ")":
                current_pos = next_next_pos
                break
            else:
                # Unexpected token after argument — stop collecting
                # instead of swallowing subsequent statements.
                break
                
        raw_call = CallNode(callee=callee, arguments=args, pos=callee.pos, pos_after=current_pos)
        return self._transform_call_node(raw_call)

    def _parse_list_literal(self, source_code: str, pos: int) -> ASTNode:
        """
        Processes standard comma-delimited brackets. Supports Swift-style 
        dictionary syntax wrapped in square brackets.
        """
        start_pos = pos
        token_data = self._peek_token(source_code, pos)
        _, _, current_pos = token_data  # Съели '['

        # --- КРОСС-ЯЗЫКОВОЙ СВИФТ-ХАК ---
        # Заглядываем вперед: если внутри квадратных скобок есть двоеточие перед запятой,
        # значит в Swift это литерал словаря! Перенаправляем в _parse_dict_literal.
        if self.lang_helper.brackets_are_dicts:
            check_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            first_expr = self._parse_pratt(source_code, check_pos, min_precedence=0)
            if first_expr:
                colon_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, first_expr.pos_after)
                colon_tok = self._peek_token(source_code, colon_pos)
                if colon_tok:
                    c_text, _, _ = colon_tok
                    if c_text == ":":
                        # Подменяем разбор на словарь
                        return self._parse_dict_literal(source_code, pos)
                    
        elements = []
        while True:
            start_loop_pos = current_pos
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            
            next_token_data = self._peek_token(source_code, current_pos)
            if not next_token_data: 
                break
                
            token_text, _, next_pos = next_token_data
            if token_text == "]":
                current_pos = next_pos
                break

            expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
            if expr: 
                elements.append(expr)
                current_pos = max(expr.pos_after, current_pos + 1) if not isinstance(expr, ErrorNode) else next_pos
            else:
                current_pos = next_pos

            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            sep_token_data = self._peek_token(source_code, current_pos)
            if not sep_token_data: 
                break
                
            sep_text, _, sep_next_pos = sep_token_data
            if sep_text == ",": 
                current_pos = sep_next_pos
            elif sep_text == "]":
                current_pos = sep_next_pos
                break
                
            if current_pos == start_loop_pos:
                current_pos += 1
                
        return ListNode(elements=elements, pos=start_pos, pos_after=current_pos)

    def _parse_dict_literal(self, source_code: str, pos: int) -> ASTNode:
        """
        Extracts key-value bindings wrapped inside syntax braces to generate hash-safe DictNodes.
        Supports standard JSON-style ':' separators and C++ nested initializer lists '{ {k, v} }'.
        """
        start_pos = pos
        token_data = self._peek_token(source_code, pos)
        _, _, current_pos = token_data  # Съели '{'

        keys: List[BaseExpression] = []
        values: List[BaseExpression] = []

        while True:
            start_loop_pos = current_pos
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            
            next_token_data = self._peek_token(source_code, current_pos)
            if not next_token_data: 
                break
                
            token_text, _, next_pos = next_token_data
            if token_text == "}":
                current_pos = next_pos
                break

            # --- СПЕЦИФИКА C++: Вложенные фигурные скобки пар парами { {k, v}, {k, v} } ---
            if self.lang_helper.dict_uses_pair_braces and token_text == "{":
                # Заходим внутрь вложенной скобки пары
                _, _, pair_pos = next_token_data
                pair_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pair_pos)
                
                # Парсим ключ
                key_expr = self._parse_pratt(source_code, pair_pos, min_precedence=0)
                if not key_expr: break
                
                # В C++ внутри пары разделителем является запятая ','
                comma_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, key_expr.pos_after)
                comma_tok = self._peek_token(source_code, comma_pos)
                if not comma_tok or comma_tok[0] != ",":
                    return ErrorNode(message="Expected ',' separator inside C++ pair literal", filename="", bad_line="", pos=comma_pos, pos_after=comma_pos + 1)
                
                # Парсим значение
                val_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, comma_tok[2])
                val_expr = self._parse_pratt(source_code, val_pos, min_precedence=0)
                if not val_expr: break
                
                # Ищем закрывающую скобку пары '}'
                close_pair_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, val_expr.pos_after)
                close_pair_tok = self._peek_token(source_code, close_pair_pos)
                if not close_pair_tok or close_pair_tok[0] != "}":
                    return ErrorNode(message="Expected '}' to close C++ pair literal", filename="", bad_line="", pos=close_pair_pos, pos_after=close_pair_pos + 1)
                
                keys.append(key_expr)
                values.append(val_expr)
                current_pos = close_pair_tok[2]
                
            # --- СТАНДАРТНЫЙ СЦЕНАРИЙ (Python, JS, Java, Kotlin) ---
            else:
                key_expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
                if not key_expr: break
                
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, key_expr.pos_after)
                colon_token_data = self._peek_token(source_code, current_pos)
                if not colon_token_data or colon_token_data[0] != ":":
                    return ErrorNode(message="Expected ':' separator", filename="", bad_line="", pos=current_pos, pos_after=current_pos + 1)
                
                val_expr = self._parse_pratt(source_code, colon_token_data[2], min_precedence=0)
                if not val_expr: break

                keys.append(key_expr)
                values.append(val_expr)
                current_pos = val_expr.pos_after

            # Проверяем разделители элементов (запятая между парами или закрывающая внешняя скобка)
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            sep_token_data = self._peek_token(source_code, current_pos)
            if not sep_token_data: 
                break
                
            sep_text, _, sep_next_pos = sep_token_data
            if sep_text == ",": 
                current_pos = sep_next_pos
            elif sep_text in ("}", "]"):
                current_pos = sep_next_pos
                break
                
            if current_pos == start_loop_pos:
                current_pos += 1

        return DictNode(keys=keys, values=values, pos=start_pos, pos_after=current_pos)


    def _fold_unary_constant(self, op: str, operand: ASTNode, start_pos: int) -> ASTNode:
        """
        [Helper] Tries to perform constant folding on a unary expression.
        If the operand is a literal, evaluates it on the fly and returns a flat LiteralNode.
        Otherwise, returns a standard structured UnaryOpNode.
        """
        if isinstance(operand, LiteralNode):
            val = operand.value
            
            # Схлопывание числового унарного минуса и плюса
            if op == "-" and isinstance(val, (int, float)):
                operand.value = -val
                operand.pos = start_pos  # Расширяем левую границу литерала, включая знак минуса
                return operand
            elif op == "+" and isinstance(val, (int, float)):
                operand.pos = start_pos  # Просто расширяем границу для знака плюс
                return operand
                
            # Схлопывание логического отрицания (not / !) для булевых констант
            elif op in ("not", "!") and isinstance(val, bool):
                operand.value = not val
                operand.pos = start_pos  # Расширяем границу литерала, включая оператор
                return operand

        # Если операнд динамический (переменная, вызов) — возвращаем честную унарную ноду
        return UnaryOpNode(
            op=op, 
            operand=operand, 
            is_postfix=False, 
            pos=start_pos, 
            pos_after=operand.pos_after
        )

    def _transform_infix_node(self, binary_node: BinaryOpNode, source_code: str) -> ASTNode:
        """
        [Optimization] Universal infix data structure transform layer.
        Normalizes specialized operators like RangeNode or wraps assignments into StatementNodes.
        """
        # --- ТРАНСФОРМАЦИЯ 1: Оператор диапазона (1..10) ---
        if binary_node.op == "..":
            return RangeNode(
                left=binary_node.left,
                right=binary_node.right,
                operator=binary_node.op,
                pos=binary_node.pos,
                pos_after=binary_node.pos_after
            )

        # --- ТРАНСФОРМАЦИЯ 2: Императивные присваивания (x = 5, y := 10) ---
        if binary_node.op in ("=", ":="):
            final_pos = binary_node.right.pos_after
            final_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, final_pos)
            
            # Поглощаем завершающую точку с запятой, если она есть
            delimiter_data = self._peek_token(source_code, final_pos)
            if delimiter_data:
                delim_text, _, delim_next = delimiter_data
                if delim_text == ";":
                    final_pos = delim_next
                    
            return StatementNode(
                type=StatementType.ASSIGN,
                target=binary_node.left,
                value=binary_node.right,
                pos=binary_node.pos,
                pos_after=final_pos
            )
        
        return binary_node

    def _transform_call_node(self, call_node: CallNode) -> ASTNode:
        if not isinstance(call_node, CallNode):
            return call_node
            
        # Метод успешно подтянется из базового класса AstParserA!
        func_name = self._resolve_callee_name(call_node.callee)
        if not func_name:
            return call_node

        return self.lang_helper.transform_call_node(call_node, func_name)

    def _parse_type_constructor(self, source_code: str, pos: int, token_data: Tuple[str, str, int]) -> ASTNode:
        """
        Parses explicit type initialization structures and C++ initializer lists (e.g., 'std::map<str, int>{...}').
        Extracts pristine full generic type names and links them to the underlying collection nodes.
        """
        token_text, token_role, next_pos = token_data
        current_pos = next_pos
        
        # Шаг 1: Проматываем угловые скобки дженерик-шаблонов C++ / Java (<...>)
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        generic_tok = self._peek_token(source_code, current_pos)
        
        if generic_tok:
            g_text, _, g_next = generic_tok
            if g_text == "<":
                current_pos = g_next
                brackets_depth = 1
                while current_pos < len(source_code) and brackets_depth > 0:
                    t_data = self._peek_token(source_code, current_pos)
                    if not t_data: 
                        break
                    t_text, _, t_next = t_data
                    if t_text == "<": 
                        brackets_depth += 1
                    elif t_text == ">": 
                        brackets_depth -= 1
                    current_pos = t_next

        # Извлекаем чистое имя типа вместе с дженериками для метаданных (например, "std::map<string, bool>")
        type_meta_name = source_code[pos:current_pos].strip()

        # Шаг 2: Проверяем, идет ли следом фигурная скобка инициализатора '{' или круглая скобка '('
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
        brace_tok = self._peek_token(source_code, current_pos)
        
        if brace_tok:
            b_text, _, _ = brace_tok
            
            # А) Специфика C++ initializer list: std::map{...} или std::vector{1, 2}
            if b_text == "{":
                # Передаем управление в метод разбора словаря (он у нас умеет парсить пары C++)
                collection_node = self._parse_dict_literal(source_code, current_pos)
                
                # Если внутри фигурных скобок были обычные элементы без двоеточий/пар, 
                # то это список (std::vector{1, 2}), а не словарь. Метод фолбэкнется или вернет ListNode.
                # Чтобы поддержать списки, проверяем возвращенный тип:
                if isinstance(collection_node, (DictNode, ListNode)):
                    collection_node.type_meta = type_meta_name
                    collection_node.pos = pos  # Расширяем левую границу, включая имя типа
                    return collection_node
                    
                return collection_node
                
            # Б) Специфика стандартного вызова конструктора: new Point(10, 20) или Point(10)
            elif b_text == "(":
                # Относимся к этому как к вызову функции (CallNode), где имя класса — это callee
                type_var_node = VariableNode(name=type_meta_name, pos=pos, pos_after=current_pos)
                call_node = self._parse_call_expression(source_code, g_next if 'g_next' in locals() else current_pos, type_var_node)
                return call_node

        # Фолбэк безопасности
        return VariableNode(name=token_text, pos=pos, pos_after=next_pos)


    def _parse_new_expression(
        self,
        source_code: str,
        pos: int,
        token_data: Tuple[str, str, int],
    ) -> ASTNode:
        """
        Parse `new TypeRef(args)` (Java/C++/JS/C#).
        Returns NewNode(type_ref=TypeNode(...), arguments=[...]).
        Generic args are scanned via _parse_generic_args_simple (from AstParserA).
        """
        _, _, next_pos = token_data
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, next_pos)

        # 1. Type reference (identifier or type)
        type_tok = self._peek_token(source_code, current)
        if not type_tok or type_tok[1] not in ("identifier", "type"):
            return ErrorNode(
                message=f"Expected type after 'new' at position {current}, got {type_tok}",
                filename="", bad_line="new",
                pos=current, pos_after=current + 1,
            )
        type_name = type_tok[0]
        type_pos = current
        current = type_tok[2]
        current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)

        # 2. Generic args — simple scan
        generic_args: List[TypeNode] = []
        gt = self._peek_token(source_code, current)
        if gt and gt[0] == "<":
            generic_args, current = self._parse_generic_args_simple(source_code, current)
            current = self.lang_helper.skip_comments_and_whitespaces(source_code, current)

        # 3. Constructor arguments `( ... )`
        call_args: List[BaseExpression] = []
        final = current
        paren = self._peek_token(source_code, current)
        if paren and paren[0] == "(":
            temp_callee = VariableNode(
                name=type_name, pos=type_pos, pos_after=type_pos + len(type_name)
            )
            call_expr = self._parse_call_expression(source_code, paren[2], temp_callee)
            if isinstance(call_expr, CallNode):
                call_args = call_expr.arguments
                final = call_expr.pos_after
            else:
                final = paren[2]

        type_ref = TypeNode(
            name=type_name,
            arguments=generic_args,
            pos=type_pos,
            pos_after=final,
        )
        return NewNode(
            type_ref=type_ref,
            arguments=call_args,
            pos=pos,
            pos_after=final,
        )


    def _peek_char(self, source_code: str, pos: int):
        """Skip whitespace/comments and return (char, pos) or (None, pos)."""
        pos = self.lang_helper.skip_comments_and_whitespaces(source_code, pos)
        if pos < len(source_code):
            return source_code[pos], pos
        return None, pos

    def _parse_subscript_expression(
        self,
        source_code: str,
        pos: int,
        value_node: ASTNode,
        token_data: Tuple[str, str, int],
    ) -> ASTNode:
        """
        Parse `value[...]` — subscript or slice.

        Uses direct character checks for ':' and ']' (not _peek_token),
        because `_peek_token` may merge '::' into a single accessor token,
        which breaks slices like `a[::2]`.
        """
        token_text, _, open_bracket_next_pos = token_data
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, open_bracket_next_pos)

        ch, _ = self._peek_char(source_code, current_pos)

        # Empty `[]` — invalid
        if ch == "]":
            pos2 = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos)
            return ErrorNode(
                message="Empty subscript '[]' is not allowed",
                filename="", bad_line="]",
                pos=pos2, pos_after=pos2 + 1,
            )

        slice_start_expr: Optional[BaseExpression] = None
        first_is_slice = False

        if ch == ":":
            first_is_slice = True
        else:
            first_expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
            if not first_expr:
                return ErrorNode(
                    message="Expected expression inside subscript",
                    filename="", bad_line="[",
                    pos=current_pos, pos_after=current_pos + 1,
                )
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, first_expr.pos_after)
            ch, _ = self._peek_char(source_code, current_pos)

            if ch == "]" or ch is None:
                end_pos = current_pos + 1 if ch == "]" else first_expr.pos_after
                return SubscriptNode(
                    value=value_node,
                    index=first_expr,
                    pos=value_node.pos,
                    pos_after=end_pos,
                )

            if ch != ":":
                return ErrorNode(
                    message=f"Expected ':' or ']' in subscript, got '{ch}'",
                    filename="", bad_line=ch or "",
                    pos=current_pos, pos_after=current_pos + 1,
                )

            slice_start_expr = first_expr
            first_is_slice = True

        # We are at first ':' — move past it
        current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos + 1)

        slice_stop_expr: Optional[BaseExpression] = None
        slice_step_expr: Optional[BaseExpression] = None

        # Try to parse slice_stop
        ch, _ = self._peek_char(source_code, current_pos)
        if ch not in (":", "]", None):
            slice_stop_expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
            if not slice_stop_expr:
                return ErrorNode(
                    message="Expected slice stop expression",
                    filename="", bad_line=":",
                    pos=current_pos, pos_after=current_pos + 1,
                )
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, slice_stop_expr.pos_after)
            ch, _ = self._peek_char(source_code, current_pos)

        # Try slice_step (after second ':')
        if ch == ":":
            current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, current_pos + 1)
            ch, _ = self._peek_char(source_code, current_pos)
            if ch not in ("]", None):
                slice_step_expr = self._parse_pratt(source_code, current_pos, min_precedence=0)
                if not slice_step_expr:
                    return ErrorNode(
                        message="Expected slice step expression",
                        filename="", bad_line=":",
                        pos=current_pos, pos_after=current_pos + 1,
                    )
                current_pos = self.lang_helper.skip_comments_and_whitespaces(source_code, slice_step_expr.pos_after)
                ch, _ = self._peek_char(source_code, current_pos)

        # Expect ']'
        if ch != "]":
            return ErrorNode(
                message="Expected ']' to close subscript",
                filename="", bad_line="]",
                pos=current_pos, pos_after=current_pos + 1,
            )

        return SubscriptNode(
            value=value_node,
            index=None,
            slice_start=slice_start_expr,
            slice_stop=slice_stop_expr,
            slice_step=slice_step_expr,
            pos=value_node.pos,
            pos_after=current_pos + 1,
        )