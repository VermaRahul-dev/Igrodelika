from __future__ import annotations

from typing import Any, Dict, Optional

from common.ast.types import *

from .ast_parser_expression import AstParserExpression


class AstExpressionCalculator:
    """
    High-level expression calculator built on top of AstParserExpression.

    Supports:
      * literals (numbers, strings, booleans, None);
      * variables (read/write via assignment);
      * arithmetic, comparison, logical, unary operators;
      * function calls (`max(1, 2)`, `foo.bar()`);
      * collection literals: list, dict, tuple;
      * indexing/subscript is parsed as CallNode or List/Dict access depending
        on the language; simple `.attr` access works for dicts and objects;
      * range() / range-like factory calls (transformed to RangeNode).

    Not supported:
      * classes, methods, `new` expressions, statements (`if`, `while`, `for`);
      * assignments to attributes (`a.b = 1`) — only `x = expr` and `x := expr`
        for plain variables.

    External functions must be provided via `context` — they are never parsed
    from the source code. Only *calls* are executed against the context.
    """

    def __init__(self, lang: str = "py", parser_instance: Optional[AstParserExpression] = None):
        self.parser = parser_instance if parser_instance else AstParserExpression(lang=lang)
        self.default_context: Dict[str, Any] = {
            "abs": abs,
            "min": min,
            "max": max,
            "sum": sum,
            "len": len,
            "int": int,
            "float": float,
            "str": str,
            "bool": bool,
            "round": round,
            "range": range,
        }

    # =====================================================================
    # Public API
    # =====================================================================
    def calc(self, text: str, external_context: Optional[Dict[str, Any]] = None) -> Any:
        """
        Parse `text`, execute it against the runtime context, return the last result.

        `external_context` — user-provided variables/functions. After execution,
        mutated and newly-created plain variables are written back into it.
        Functions from `default_context` are not written back.
        """
        runtime_context = dict(self.default_context)
        if external_context is not None:
            runtime_context.update(external_context)

        module_node: ModuleNode = self.parser.parse(text)
        if module_node.errors:
            err = module_node.errors[0]
            raise RuntimeError(f"AST parse error: {err.message}")

        last_result = None
        for node in module_node.global_body:
            last_result = self._execute_node(node, runtime_context)

        if external_context is not None:
            for key, value in runtime_context.items():
                if key not in self.default_context:
                    external_context[key] = value

        return last_result

    # =====================================================================
    # Execution dispatcher
    # =====================================================================
    def _execute_node(self, node: Any, ctx: Dict[str, Any]) -> Any:
        if node is None:
            return None

        # ---- Literals ----
        if isinstance(node, LiteralNode):
            return node.value

        # ---- Variables ----
        if isinstance(node, VariableNode):
            if node.name in ctx:
                return ctx[node.name]
            if node.initial_value is not None:
                val = self._execute_node(node.initial_value, ctx)
                ctx[node.name] = val
                return val
            # Bare variable with no value — return None instead of 0 to be explicit.
            return None

        # ---- Collection literals ----
        if isinstance(node, ListNode):
            return [self._execute_node(e, ctx) for e in node.elements]

        if isinstance(node, DictNode):
            result = {}
            for k, v in zip(node.keys, node.values):
                key = self._execute_node(k, ctx)
                value = self._execute_node(v, ctx)
                result[key] = value
            return result

        if isinstance(node, TupleNode):
            return tuple(self._execute_node(e, ctx) for e in node.elements)

        if isinstance(node, RangeNode):
            left = self._execute_node(node.left, ctx)
            right = self._execute_node(node.right, ctx)
            # Inclusive vs exclusive depends on operator; default to exclusive like Python range
            if node.operator in ("..<", "..."):
                return range(left, right + 1)
            return range(left, right)

        # ---- Attribute access ----
        if isinstance(node, AccessNode):
            obj = self._execute_node(node.object, ctx)
            prop = node.property
            if isinstance(obj, dict):
                return obj.get(prop)
            # Support objects (including builtins) — safest fallback
            return getattr(obj, prop, None)

        # ---- Subscript (index / slice) ----
        if isinstance(node, SubscriptNode):
            obj = self._execute_node(node.value, ctx)
            if node.index is not None:
                idx = self._execute_node(node.index, ctx)
                return obj[idx]
            start = self._execute_node(node.slice_start, ctx) if node.slice_start else None
            stop = self._execute_node(node.slice_stop, ctx) if node.slice_stop else None
            step = self._execute_node(node.slice_step, ctx) if node.slice_step else None
            return obj[start:stop:step]

        # ---- Function call ----
        if isinstance(node, CallNode):
            callee = node.callee
            args = [self._execute_node(a, ctx) for a in node.arguments]

            # 1. Direct callable in ctx (function or builtin)
            if isinstance(callee, VariableNode):
                func = ctx.get(callee.name)
                if callable(func):
                    return func(*args)
                # Not callable / not found
                raise ValueError(
                    f"Function '{callee.name}' is not defined or not callable in active context"
                )

            # 2. Method call `obj.method(...)` → getattr(obj, "method")(...)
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

            # 3. Subscript as call: `obj(arg)` where obj is a collection-like — try __call__
            func = self._execute_node(callee, ctx)
            if callable(func):
                return func(*args)
            raise ValueError(f"Callee is not callable: {callee!r}")

        # ---- Binary / unary / ternary ----
        if isinstance(node, BinaryOpNode):
            # Assignments as BinaryOp are rare after _transform_infix_node,
            # but keep the fallback.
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
            return self._execute_node(node.true_expr if cond else node.false_expr, ctx)

        # ---- StatementNode ----
        if isinstance(node, StatementNode):
            if node.type in (StatementType.ASSIGN, "assign"):
                val = self._execute_node(node.value, ctx)
                if isinstance(node.target, VariableNode):
                    ctx[node.target.name] = val
                    return val
                # Attribute assignment (a.b = v) — not supported
                raise ValueError(
                    f"Assignment to non-variable target is not supported: {node.target!r}"
                )
            if node.type in (StatementType.EXPR, "expr"):
                return self._execute_node(node.value, ctx)
            # Other statement kinds (if/while/for/return) — not supported
            raise ValueError(f"Statement type '{node.type}' is not supported in calculator")

        # ---- Errors / unsupported ----
        if isinstance(node, ErrorNode):
            raise RuntimeError(f"AST error: {node.message}")

        if isinstance(node, NewNode):
            raise ValueError(
                f"'new {node.type_ref.name}(...)' is not supported in calculator context"
            )

        # ---- Unknown node ----
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")

    # =====================================================================
    # Operator evaluation
    # =====================================================================
    @staticmethod
    def _eval_binary(op: str, left: Any, right: Any) -> Any:
        match op:
            case '+':  return left + right
            case '-':  return left - right
            case '*':  return left * right
            case '/':  return left / right
            case '%':  return left % right
            case '**': return left ** right
            case '<<': return left << right
            case '>>': return left >> right
            case '&':  return left & right
            case '|':  return left | right
            case '^':  return left ^ right
            case '==': return left == right
            case '!=': return left != right
            case '<=': return left <= right
            case '>=': return left >= right
            case '<':  return left < right
            case '>':  return left > right
            case 'and' | '&&': return left and right
            case 'or'  | '||': return left or right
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