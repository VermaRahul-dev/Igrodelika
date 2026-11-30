from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from common.ast.ast_parser import AstParser
from common.ast.types import *


# =========================================================================
# Control-flow signals (raised as exceptions for `return`/`break`/`continue`)
# =========================================================================
class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


class _ReturnSignal(Exception):
    def __init__(self, value: Any):
        self.value = value
        super().__init__()


# =========================================================================
# Language directive regexes
# =========================================================================
# Supported forms:
#   /* @astscript lang=cpp encoding=utf-8 */
#   /* @astscript
#    * lang: cpp
#    * encoding: utf-8
#    */
#   # @astscript lang=cpp        (single line, native comment style)
#   -- @astscript lang=cpp       (single line, native comment style)
_DIRECTIVE_RE = re.compile(
    r'^\s*(?:/\*\s*@astscript\s+(.*?)\*/'
    r'|#\s*@astscript\s+(.*?)(?:\n|$)'
    r'|--\s*@astscript\s+(.*?)(?:\n|$))',
    re.DOTALL,
)

_KV_RE = re.compile(
    r'(\w+)\s*[:=]\s*("[^"]*"|\'[^\']*\'|\S+)',
)


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


# =========================================================================
# AstScript — interpreter of a parsed AST against an external context
# =========================================================================
class AstScript:
    """
    High-level script interpreter built on top of the full AstParser.

    Source may start with a directive comment:

        /* @astscript
         * lang: cpp
         * version: 1
         * context: game
         */

    The directive is stripped from the source before parsing (so it works
    even in languages where `/* */` is not a valid comment, like Python).
    Parsed directive is stored in `self.directive` for user introspection.

    Language priority: `run(lang=...)` > directive `lang` > `self.lang`.

    Supported syntax features:
      * variables, operators, literals (list/dict/tuple/range);
      * `if`/`else`/`else if`, `while`, `do-while`, `for` (C-style + foreach);
      * `break`, `continue`, `pass`, `return`;
      * user-defined functions (`def`/`fun`/`func`/`function`/C-style);
      * function calls (default context, external context, user-defined);
      * attribute access (`obj.field`), method calls (`obj.method()`);
      * `print` builtin; language-specific output helpers
        (`System.out.println`, `console.log`, `println`).

    NOT supported (yet):
      * class definitions in source;
      * `new X(...)`;
      * `try`/`except`/`finally`;
      * subscript `a[0]`, slices `a[1:3]`;
      * `lambda`, `async`, `yield`, decorators, `global`/`nonlocal`.
    """

    def __init__(
        self,
        lang: str = "py",
        parser_instance: Optional[AstParser] = None,
    ):
        self.lang = lang
        self.parser = parser_instance if parser_instance else AstParser(lang=lang)
        self.default_context = self._build_default_context(lang)
        self._functions: Dict[str, MethodNode] = {}
        self.directive: Dict[str, str] = {}

    # =====================================================================
    # Default context per language
    # =====================================================================
    def _build_default_context(self, lang: str) -> Dict[str, Any]:
        base: Dict[str, Any] = {
            "print": print,
            "len": len,
            "range": range,
            "int": int,
            "float": float,
            "str": str,
            "bool": bool,
            "abs": abs,
            "min": min,
            "max": max,
            "sum": sum,
            "round": round,
            "list": list,
            "dict": dict,
            "tuple": tuple,
            "enumerate": enumerate,
            "zip": zip,
        }
        if lang in ("java", "cpp", "csharp"):
            class _Out:
                def println(self, *a, sep=" ", end="\n"):
                    print(*a, sep=sep, end=end)

                def print(self, *a, sep=" ", end=""):
                    print(*a, sep=sep, end=end)

                def printf(self, fmt, *args):
                    print(fmt % args if args else fmt, end="")

            class _System:
                def __init__(self):
                    self.out = _Out()
                    self.err = _Out()

            base["System"] = _System()
            base["println"] = base["print"]
        elif lang == "js":
            base["console"] = {
                "log": print,
                "error": print,
                "warn": print,
                "info": print,
            }
            import math as _math
            base["Math"] = _math
        elif lang in ("kt", "swift"):
            base["println"] = print
        return base

    # =====================================================================
    # Directive extraction
    # =====================================================================
    def _extract_directive(self, source_code: str) -> Tuple[Dict[str, str], str]:
        """
        Extract `/* @astscript ... */` (or `# @astscript ...` / `-- @astscript ...`)
        from the beginning of the source.

        Returns (directive_dict, cleaned_source), where cleaned_source has the
        directive replaced with the same number of newlines, so line numbers
        in the AST remain correct.
        """
        m = _DIRECTIVE_RE.match(source_code.lstrip())
        if not m:
            return {}, source_code

        body = m.group(1) or m.group(2) or m.group(3) or ""
        directive: Dict[str, str] = {}
        for k, v in _KV_RE.findall(body):
            directive[k.lower()] = _strip_quotes(v.strip().rstrip(",;"))

        # Preserve original leading whitespace before the directive
        leading_ws_len = len(source_code) - len(source_code.lstrip())
        directive_end = leading_ws_len + m.end()
        removed = source_code[:directive_end]
        newline_count = removed.count("\n")
        cleaned = ("\n" * newline_count) + source_code[directive_end:]
        return directive, cleaned

    # =====================================================================
    # Public API
    # =====================================================================
    def load(
            self,
            source_code: str,
            external_context: Optional[Dict[str, Any]] = None,
        ) -> None:
            """
            Parse `source_code` and register user-defined functions
            (classes are NOT supported yet) WITHOUT executing top-level statements.
    
            Call once before a series of `run()` calls to avoid re-parsing
            the same script on every tick / iteration.
    
            `external_context` is currently unused for load — it exists for API
            symmetry with run(). Top-level statements (if any) are NOT executed.
            """
            directive, cleaned = self._extract_directive(source_code)
            self.directive = directive
    
            effective_lang = directive.get("lang") or self.lang
            if effective_lang != self.lang:
                self.lang = effective_lang
                try:
                    self.parser = AstParser(lang=effective_lang)
                    self.default_context = self._build_default_context(effective_lang)
                except ValueError as e:
                    raise ValueError(
                        f"Unsupported language directive: {effective_lang!r}"
                    ) from e
    
            module = self.parser.parse(cleaned)
            if module.errors:
                err = module.errors[0]
                raise RuntimeError(f"AST parse error: {err.message}")
    
            for node in module.global_body:
                if isinstance(node, MethodNode):
                    self._functions[node.name] = node
                elif isinstance(node, ClassNode):
                    raise ValueError(
                        f"Class definitions are not supported in AstScript: '{node.name}'"
                    )
    
    def run(
        self,
        source_code: str,
        external_context: Optional[Dict[str, Any]] = None,
        lang: Optional[str] = None,
    ) -> Any:
        """
        Parse and execute `source_code`.

        `lang` — overrides directive and `self.lang`.
        `external_context` — user-provided variables/functions.

        NOTE: do NOT reset self._functions — they may have been registered
        via load(). Functions from the current source are added/updated.
        """
        directive, cleaned_source = self._extract_directive(source_code)
        self.directive = directive

        # Language resolution: parameter > directive > self.lang
        effective_lang = lang or directive.get("lang") or self.lang

        if effective_lang != self.lang:
            self.lang = effective_lang
            try:
                self.parser = AstParser(lang=effective_lang)
                self.default_context = self._build_default_context(effective_lang)
            except ValueError as e:
                raise ValueError(
                    f"Unsupported language directive: {effective_lang!r}"
                ) from e

        # Runtime context
        runtime_ctx: Dict[str, Any] = dict(self.default_context)
        if external_context is not None:
            runtime_ctx.update(external_context)

        # Parse cleaned source
        module_node: ModuleNode = self.parser.parse(cleaned_source)
        if module_node.errors:
            err = module_node.errors[0]
            raise RuntimeError(f"AST parse error: {err.message}")

        # Pass 1: collect user-defined functions (add/update by name)
        for node in module_node.global_body:
            if isinstance(node, MethodNode):
                self._functions[node.name] = node
            elif isinstance(node, ClassNode):
                raise ValueError(
                    f"Class definitions are not supported in AstScript: '{node.name}'"
                )

        # Pass 2: execute top-level
        last_result: Any = None
        for node in module_node.global_body:
            if isinstance(node, (MethodNode, CommentNode)):
                continue
            try:
                last_result = self._execute_node(node, runtime_ctx)
            except _ReturnSignal as r:
                last_result = r.value
                break

        # Sync back to external context
        if external_context is not None:
            for key, value in runtime_ctx.items():
                if key not in self.default_context:
                    external_context[key] = value

        return last_result

    # =====================================================================
    # Execution dispatcher
    # =====================================================================
    def _execute_node(self, node: Any, ctx: Dict[str, Any]) -> Any:
        if node is None:
            return None

        if isinstance(node, LiteralNode):
            return node.value

        if isinstance(node, VariableNode):
            if node.name in ctx:
                return ctx[node.name]
            if node.initial_value is not None:
                val = self._execute_node(node.initial_value, ctx)
                ctx[node.name] = val
                return val
            return None

        if isinstance(node, ListNode):
            return [self._execute_node(e, ctx) for e in node.elements]

        if isinstance(node, DictNode):
            result = {}
            for k, v in zip(node.keys, node.values):
                key = self._execute_node(k, ctx)
                result[key] = self._execute_node(v, ctx)
            return result

        if isinstance(node, TupleNode):
            return tuple(self._execute_node(e, ctx) for e in node.elements)

        if isinstance(node, RangeNode):
            left = self._execute_node(node.left, ctx)
            right = self._execute_node(node.right, ctx)
            if node.operator in ("..<", "..."):
                return range(left, right + 1)
            return range(left, right)

        if isinstance(node, AccessNode):
            obj = self._execute_node(node.object, ctx)
            prop = node.property
            if isinstance(obj, dict):
                return obj.get(prop)
            return getattr(obj, prop, None)

        if isinstance(node, SubscriptNode):
            obj = self._execute_node(node.value, ctx)
            if node.index is not None:
                idx = self._execute_node(node.index, ctx)
                return obj[idx]
            start = self._execute_node(node.slice_start, ctx) if node.slice_start else None
            stop = self._execute_node(node.slice_stop, ctx) if node.slice_stop else None
            step = self._execute_node(node.slice_step, ctx) if node.slice_step else None
            return obj[start:stop:step]

        if isinstance(node, CallNode):
            return self._execute_call(node, ctx)

        if isinstance(node, BinaryOpNode):
            if node.op in ("=", ":="):
                val = self._execute_node(node.right, ctx)
                if isinstance(node.left, VariableNode):
                    ctx[node.left.name] = val
                return val
            left_val = self._execute_node(node.left, ctx)
            right_val = self._execute_node(node.right, ctx)
            return self._eval_binary(node.op, left_val, right_val)

        if isinstance(node, UnaryOpNode):
            val = self._execute_node(node.operand, ctx)
            return self._eval_unary(node.op, val)

        if isinstance(node, TernaryOpNode):
            cond = self._execute_node(node.condition, ctx)
            return self._execute_node(
                node.true_expr if cond else node.false_expr, ctx
            )

        if isinstance(node, StatementNode):
            return self._execute_statement(node, ctx)

        if isinstance(node, ErrorNode):
            raise RuntimeError(f"AST error: {node.message}")

        if isinstance(node, NewNode):
            raise ValueError(
                f"'new {node.type_ref.name}(...)' is not supported in AstScript"
            )

        if isinstance(node, EnumNode):
            enum_ns: Dict[str, Any] = {}
            next_auto = 0
            for member in node.members:
                if member.initial_value is not None:
                    val = self._execute_node(member.initial_value, ctx)
                    enum_ns[member.name] = val
                    if isinstance(val, int):
                        next_auto = val + 1
                else:
                    enum_ns[member.name] = next_auto
                    next_auto += 1
            ctx[node.name] = enum_ns
            return enum_ns
        
        if isinstance(node, ClassNode):
            raise ValueError(
                f"Class definitions are not supported in AstScript: '{node.name}'"
            )

        raise ValueError(f"Unsupported AST node: {type(node).__name__}")

    # =====================================================================
    # Calls
    # =====================================================================
    def _execute_call(self, node: CallNode, ctx: Dict[str, Any]) -> Any:
        callee = node.callee
        args = [self._execute_node(a, ctx) for a in node.arguments]

        if isinstance(callee, VariableNode):
            name = callee.name
            func = ctx.get(name)
            if callable(func):
                return func(*args)
            method = self._functions.get(name)
            if method is not None:
                return self._call_user_function(method, args, ctx)
            raise ValueError(
                f"Function '{name}' is not defined or not callable in active context"
            )

        if isinstance(callee, AccessNode):
            obj = self._execute_node(callee.object, ctx)
            method_name = callee.property
            if isinstance(obj, dict):
                method = obj.get(method_name)
            else:
                method = getattr(obj, method_name, None)
            if callable(method):
                return method(*args)
            raise ValueError(
                f"Method '{method_name}' is not callable on object {obj!r}"
            )

        func = self._execute_node(callee, ctx)
        if callable(func):
            return func(*args)
        raise ValueError(f"Callee is not callable: {callee!r}")

    def _call_user_function(
        self, method: MethodNode, args: List[Any], parent_ctx: Dict[str, Any]
    ) -> Any:
        local_ctx: Dict[str, Any] = dict(parent_ctx)
        params = method.parameters
        for i, param in enumerate(params):
            if param.is_vararg and not param.is_kwarg:
                local_ctx[param.name] = list(args[i:])
                break
            elif param.is_kwarg:
                local_ctx[param.name] = {}
                break
            else:
                if i < len(args):
                    local_ctx[param.name] = args[i]
                elif param.initial_value is not None:
                    local_ctx[param.name] = self._execute_node(
                        param.initial_value, local_ctx
                    )
                else:
                    local_ctx[param.name] = None

        try:
            self._execute_block(method.body, local_ctx)
        except _ReturnSignal as r:
            return r.value
        return None

    # =====================================================================
    # Statements
    # =====================================================================
    def _execute_statement(self, node: StatementNode, ctx: Dict[str, Any]) -> Any:
        st = node.type

        if st in (StatementType.ASSIGN, "assign"):
            val = self._execute_node(node.value, ctx)
            self._assign_to_target(node.target, val, ctx)
            return val

        if st in (StatementType.EXPR, "expr"):
            return self._execute_node(node.value, ctx)

        if st in (StatementType.IF, "if"):
            cond = self._execute_node(node.condition, ctx)
            if cond:
                self._execute_block(node.body, ctx)
            else:
                self._execute_block(node.else_body, ctx)
            return None

        if st in (StatementType.WHILE, "while"):
            while self._execute_node(node.condition, ctx):
                try:
                    self._execute_block(node.body, ctx)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    continue
            return None

        if st in (StatementType.DO_WHILE, "do_while"):
            while True:
                try:
                    self._execute_block(node.body, ctx)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    pass
                if not self._execute_node(node.condition, ctx):
                    break
            return None

        if st in (StatementType.FOR, "for"):
            if node.target is not None:
                self._execute_node(node.target, ctx)
            for init in node.inits:
                self._execute_node(init, ctx)

            while True:
                if node.condition is not None:
                    if not self._execute_node(node.condition, ctx):
                        break
                try:
                    self._execute_block(node.body, ctx)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    pass
                if node.update is not None:
                    self._execute_node(node.update, ctx)
                for upd in node.updates:
                    self._execute_node(upd, ctx)
            return None

        if st in (StatementType.FOREACH, "foreach"):
            collection = self._execute_node(node.collection, ctx)
            if collection is None:
                return None
            target = node.target
            if not isinstance(target, VariableNode):
                raise ValueError(
                    f"Foreach target must be a variable, got {target!r}"
                )
            for item in collection:
                ctx[target.name] = item
                try:
                    self._execute_block(node.body, ctx)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    continue
            return None

        if st in (StatementType.RETURN, "return"):
            value = self._execute_node(node.value, ctx) if node.value else None
            raise _ReturnSignal(value)

        if st in (StatementType.BREAK, "break"):
            raise _BreakSignal()

        if st in (StatementType.CONTINUE, "continue"):
            raise _ContinueSignal()

        if st in (StatementType.PASS, "pass"):
            return None

        if st in (StatementType.RAISE, "raise"):
            exc_value = self._execute_node(node.value, ctx) if node.value else None
            raise RuntimeError(f"Script raised: {exc_value!r}")

        raise ValueError(f"Statement type '{st}' is not supported in AstScript")

    def _assign_to_target(
        self,
        target: Any,
        value: Any,
        ctx: Dict[str, Any],
    ) -> None:
        """
        Assign `value` to `target`.

        Supported targets:
          * VariableNode       -> ctx[name] = value
          * AccessNode         -> setattr(obj, prop, value) or obj[prop] = value (dict)
          * SubscriptNode      -> obj[index] = value or obj[start:stop:step] = value

        Raises ValueError for unsupported targets.
        """
        # 1. Plain variable: `x = 5`
        if isinstance(target, VariableNode):
            ctx[target.name] = value
            return

        # 2. Attribute: `obj.attr = 5` / `obj[key].attr = 5` / `obj["key"].attr = 5`
        if isinstance(target, AccessNode):
            obj = self._execute_node(target.object, ctx)
            prop = target.property
            if isinstance(obj, dict):
                obj[prop] = value
            else:
                try:
                    setattr(obj, prop, value)
                except AttributeError as e:
                    raise ValueError(
                        f"Cannot set attribute '{prop}' on {type(obj).__name__}: {e}"
                    ) from e
            return

        # 3. Subscript: `obj[i] = 5` / `obj[a:b] = [..]`
        if isinstance(target, SubscriptNode):
            obj = self._execute_node(target.value, ctx)

            if target.index is not None:
                idx = self._execute_node(target.index, ctx)
                obj[idx] = value
                return

            start = self._execute_node(target.slice_start, ctx) if target.slice_start else None
            stop = self._execute_node(target.slice_stop, ctx) if target.slice_stop else None
            step = self._execute_node(target.slice_step, ctx) if target.slice_step else None
            obj[start:stop:step] = value
            return

        raise ValueError(
            f"Assignment target is not a variable, attribute or subscript: {target!r}"
        )
    
    def _execute_block(self, statements: List[Any], ctx: Dict[str, Any]) -> None:
        for stmt in statements:
            if isinstance(stmt, MethodNode):
                # nested def: register into global function table (MVP)
                self._functions[stmt.name] = stmt
                continue
            if isinstance(stmt, CommentNode):
                continue
            self._execute_node(stmt, ctx)

    # =====================================================================
    # Operators
    # =====================================================================
    @staticmethod
    def _eval_binary(op: str, left: Any, right: Any) -> Any:
        match op:
            case '+': return left + right
            case '-': return left - right
            case '*': return left * right
            case '/': return left / right
            case '%': return left % right
            case '**': return left ** right
            case '<<': return left << right
            case '>>': return left >> right
            case '&': return left & right
            case '|': return left | right
            case '^': return left ^ right
            case '==': return left == right
            case '!=': return left != right
            case '<=': return left <= right
            case '>=': return left >= right
            case '<': return left < right
            case '>': return left > right
            case 'and' | '&&': return left and right
            case 'or' | '||': return left or right
            case _:
                raise ValueError(f"Unsupported binary operator: {op}")

    @staticmethod
    def _eval_unary(op: str, val: Any) -> Any:
        match op:
            case '-': return -val
            case '+': return +val
            case 'not' | '!': return not val
            case '~': return ~val
            case _:
                raise ValueError(f"Unsupported unary operator: {op}")


    