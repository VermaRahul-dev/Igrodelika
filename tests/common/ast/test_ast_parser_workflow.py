from __future__ import annotations

import pytest

from common.ast.ast_parser_workflow import AstParserWorkflow
from common.ast.enums import WorkflowType
from common.ast.types import (
    BaseExpression,
    BinaryOpNode,
    ErrorNode,
    LiteralNode,
    StatementNode,
    StatementType,
    UnaryOpNode,
    VariableNode,
)


# -------------------------------------------------------------------------
# Fixture: standalone workflow parser (no method/class layer)
# -------------------------------------------------------------------------
class WorkflowTestParser(AstParserWorkflow):
    """Stateless workflow parser: expressions + statements + blocks."""
    pass


AVAILABLE_LANGUAGES = ["py", "js", "cpp", "kt", "swift", "java"]


# =========================================================================
# Helpers: source builders for empty / non-empty bodies
# =========================================================================
def _if_source(lang: str, scenario: str, body_kind: str) -> str:
    """Build an if/else/else-if source with an empty or non-empty body."""
    body = "" if body_kind == "empty" else ("pass" if lang == "py" else "break")

    if scenario == "basic":
        if lang == "py":      return f"if flag:\n    {body}" if body else "if flag:\n    pass"
        elif lang == "swift": return f"if flag {{ {body} }}" if body else "if flag {}"
        else:                 return f"if (flag) {{ {body} }}" if body else "if (flag) {}"

    if scenario == "else":
        if lang == "py":
            return f"if flag:\n    {body}\nelse:\n    {body}" if body else \
                   "if flag:\n    pass\nelse:\n    pass"
        elif lang == "swift":
            return f"if flag {{ {body} }} else {{ {body} }}" if body else \
                   "if flag {} else {}"
        else:
            return f"if (flag) {{ {body} }} else {{ {body} }}" if body else \
                   "if (flag) {} else {}"

    if scenario == "else_if":
        if lang == "py":
            return f"if a:\n    {body}\nelif b:\n    {body}\nelse:\n    {body}" if body else \
                   "if a:\n    pass\nelif b:\n    pass\nelse:\n    pass"
        elif lang == "swift":
            return f"if a {{ {body} }} else if b {{ {body} }} else {{ {body} }}" if body else \
                   "if a {} else if b {} else {}"
        else:
            return f"if (a) {{ {body} }} else if (b) {{ {body} }} else {{ {body} }}" if body else \
                   "if (a) {} else if (b) {} else {}"

    # complex_cond
    if lang == "py":
        return f"if x > 0 and not flag:\n    {body}" if body else "if x > 0 and not flag:\n    pass"
    elif lang == "swift":
        return f"if x > 0 && !flag {{ {body} }}" if body else "if x > 0 && !flag {}"
    else:
        return f"if (x > 0 && !flag) {{ {body} }}" if body else "if (x > 0 && !flag) {}"


def _while_source(lang: str, scenario: str, body_kind: str) -> str:
    body = "" if body_kind == "empty" else ("pass" if lang == "py" else "break")

    if scenario == "block":
        if lang == "py":
            return f"while flag:\n    {body}" if body else "while flag:\n    pass"
        elif lang == "swift":
            return f"while flag {{ {body} }}" if body else "while flag {}"
        else:
            return f"while (flag) {{ {body} }}" if body else "while (flag) {}"

    if scenario == "inline":
        if lang == "swift":
            return "while flag { break }"
        return "while (flag) break;"

    if scenario == "empty_semi":
        return "while (flag);"

    # complex_cond
    if lang == "py":
        return f"while x > 0 and not flag:\n    {body}" if body else "while x > 0 and not flag:\n    pass"
    elif lang == "swift":
        return f"while x > 0 && !flag {{ {body} }}" if body else "while x > 0 && !flag {}"
    else:
        return f"while (x > 0 && !flag) {{ {body} }}" if body else "while (x > 0 && !flag) {}"


def _for_source(lang: str, scenario: str, body_kind: str) -> str:
    body = "" if body_kind == "empty" else ("pass" if lang == "py" else "break")

    if scenario == "block":
        if lang == "py":
            return f"for i in items:\n    {body}" if body else "for i in items:\n    pass"
        elif lang == "swift":
            return f"for i in items {{ {body} }}" if body else "for i in items {}"
        else:
            return f"for (i in items) {{ {body} }}" if body else "for (i in items) {}"

    if scenario == "inline":
        if lang == "swift":
            return "for i in items { break }"
        return "for (i in items) break;"

    if scenario == "empty_semi":
        return "for (i in items);"

    # range_bounds
    if lang == "py":
        return f"for i in range(0, 10):\n    {body}" if body else "for i in range(0, 10):\n    pass"
    elif lang == "kt":
        return f"for (i in 0..10) {{ {body} }}" if body else "for (i in 0..10) {}"
    elif lang == "swift":
        return f"for i in 0...10 {{ {body} }}" if body else "for i in 0...10 {}"
    return ""


# =========================================================================
# 1. IF / ELSE / ELSE IF
# =========================================================================
@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
@pytest.mark.parametrize("scenario", ["basic", "else", "else_if", "complex_cond"])
@pytest.mark.parametrize("body_kind", ["empty", "nonempty"])
def test_isolated_if_statements(lang: str, scenario: str, body_kind: str):
    # Python: пустое тело синтаксически невозможно — `pass` обязателен.
    if body_kind == "empty" and lang == "py":
        pytest.skip("Python has no empty body — `pass` is mandatory")

    # Python: else / else if требует INDENT/DEDENT (пока не реализовано в PYHelper).
    if lang == "py" and scenario in ("else", "else_if"):
        pytest.skip("Python else/else if requires INDENT/DEDENT — not implemented yet")

    source = _if_source(lang, scenario, body_kind)
    assert source, f"Empty source for {lang}/{scenario}/{body_kind}"

    parser = WorkflowTestParser(lang=lang)
    node = parser._parse_statement_stream(source, 0)

    assert node is not None, f"{lang}/{scenario}/{body_kind}: parser returned None"
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.IF
    assert node.condition is not None

    if scenario == "complex_cond":
        assert isinstance(node.condition, BinaryOpNode), \
            f"{lang}/{scenario}/{body_kind}: expected compound condition"

    # --- body ---
    if body_kind == "empty":
        assert len(node.body) == 0, \
            f"{lang}/{scenario}/{body_kind}: expected empty body, got {len(node.body)}"
    else:
        assert len(node.body) == 1, \
            f"{lang}/{scenario}/{body_kind}: expected one statement in body"
        inner = node.body[0]
        assert isinstance(inner, StatementNode)
        assert inner.type in (StatementType.BREAK, StatementType.PASS)

    # --- else ---
    if scenario == "else":
        if body_kind == "empty":
            assert len(node.else_body) == 0, \
                f"{lang}/{scenario}/{body_kind}: expected empty else_body"
        else:
            assert len(node.else_body) >= 1, \
                f"{lang}/{scenario}/{body_kind}: expected else_branch"

    # --- else if ---
    # else if всегда даёт ровно один вложенный IF в else_body,
    # независимо от того, пустые ли тела веток.
    elif scenario == "else_if":
        assert len(node.else_body) == 1, \
            f"{lang}/{scenario}/{body_kind}: else_if must produce one nested IF"
        nested = node.else_body[0]
        assert isinstance(nested, StatementNode)
        assert nested.type == StatementType.IF

        if body_kind == "empty":
            assert len(nested.body) == 0, \
                f"{lang}/{scenario}/{body_kind}: nested if body must be empty"
            assert len(nested.else_body) == 0, \
                f"{lang}/{scenario}/{body_kind}: trailing else body must be empty"
        else:
            assert len(nested.body) >= 1, \
                f"{lang}/{scenario}/{body_kind}: nested if body must be non-empty"
            assert len(nested.else_body) >= 1, \
                f"{lang}/{scenario}/{body_kind}: trailing else body must be non-empty"


def test_else_if_is_if_not_condition():
    """
    Регрессия: else if должен парситься как вложенный _parse_workflow_if,
    а не как _parse_workflow_condition (там другая сигнатура и возврат).
    """
    parser = WorkflowTestParser(lang="js")
    node = parser._parse_statement_stream("if (a) {} else if (b) {}", 0)
    assert isinstance(node, StatementNode) and node.type == StatementType.IF
    assert len(node.else_body) == 1
    nested = node.else_body[0]
    assert isinstance(nested, StatementNode)
    assert nested.type == StatementType.IF


# =========================================================================
# 2. WHILE
# =========================================================================
@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
@pytest.mark.parametrize("scenario", ["block", "inline", "empty_semi", "complex_cond"])
@pytest.mark.parametrize("body_kind", ["empty", "nonempty"])
def test_isolated_while_loop_scenarios(lang: str, scenario: str, body_kind: str):
    # Python: пустое тело невозможно.
    if body_kind == "empty" and lang == "py":
        pytest.skip("Python has no empty body — `pass` is mandatory")

    if scenario == "empty_semi" and lang in ("py", "swift"):
        pytest.skip("Empty semi-colon loops are illegal in Python/Swift")
    if scenario == "inline" and lang == "py":
        pytest.skip("Inline block statements without indentation are skipped for Python")

    # `inline` / `empty_semi` задают тело жёстко — фиксируем body_kind.
    if scenario == "inline" and body_kind == "empty":
        pytest.skip("Inline body is fixed to a single statement")
    if scenario == "empty_semi" and body_kind == "nonempty":
        pytest.skip("empty_semi body is fixed to empty")

    source = _while_source(lang, scenario, body_kind)
    assert source

    parser = WorkflowTestParser(lang=lang)
    node = parser._parse_statement_stream(source, 0)

    assert node is not None, f"{lang}/{scenario}/{body_kind}: parser returned None"
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.WHILE
    assert node.condition is not None

    if scenario == "complex_cond":
        assert isinstance(node.condition, BinaryOpNode)
    else:
        assert isinstance(node.condition, VariableNode)
        assert node.condition.name == "flag"

    if scenario == "empty_semi":
        assert len(node.body) == 0
    elif scenario == "inline":
        assert len(node.body) == 1
        assert node.body[0].type == StatementType.BREAK
    else:  # block / complex_cond
        if body_kind == "empty":
            assert len(node.body) == 0, \
                f"{lang}/{scenario}/{body_kind}: expected empty body"
        else:
            assert len(node.body) == 1
            inner = node.body[0]
            assert isinstance(inner, StatementNode)
            expected = StatementType.PASS if lang == "py" else StatementType.BREAK
            assert inner.type == expected


# =========================================================================
# 3. FOR / FOREACH
# =========================================================================
@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
@pytest.mark.parametrize("scenario", ["block", "inline", "empty_semi", "range_bounds"])
@pytest.mark.parametrize("body_kind", ["empty", "nonempty"])
def test_isolated_for_loop_scenarios(lang: str, scenario: str, body_kind: str):
    # Python: пустое тело невозможно.
    if body_kind == "empty" and lang == "py":
        pytest.skip("Python has no empty body — `pass` is mandatory")

    if scenario == "empty_semi" and lang in ("py", "swift"):
        pytest.skip("Empty semi-colon loops are illegal in Python/Swift")
    if scenario == "inline" and lang == "py":
        pytest.skip("Python requires indentation for loop bodies")
    if scenario == "range_bounds" and lang in ("js", "cpp", "java"):
        pytest.skip("C-like languages use traditional three-expression clauses here")

    if scenario == "inline" and body_kind == "empty":
        pytest.skip("Inline body is fixed to a single statement")
    if scenario == "empty_semi" and body_kind == "nonempty":
        pytest.skip("empty_semi body is fixed to empty")

    source = _for_source(lang, scenario, body_kind)
    assert source

    parser = WorkflowTestParser(lang=lang)
    node = parser._parse_statement_stream(source, 0)

    assert node is not None, f"{lang}/{scenario}/{body_kind}: parser returned None"
    assert isinstance(node, StatementNode)
    assert node.type in (StatementType.FOREACH, StatementType.FOR)

    assert node.target is not None
    assert isinstance(node.target, VariableNode)
    assert node.target.name == "i"

    assert node.collection is not None
    if scenario == "range_bounds":
        assert isinstance(node.collection, BaseExpression)
    else:
        assert isinstance(node.collection, VariableNode)
        assert node.collection.name == "items"

    if scenario == "empty_semi":
        assert len(node.body) == 0
    elif scenario == "inline":
        assert len(node.body) == 1
        assert node.body[0].type == StatementType.BREAK
    else:
        if body_kind == "empty":
            assert len(node.body) == 0, \
                f"{lang}/{scenario}/{body_kind}: expected empty body"
        else:
            assert len(node.body) == 1
            inner = node.body[0]
            assert isinstance(inner, StatementNode)
            expected = StatementType.PASS if lang == "py" else StatementType.BREAK
            assert inner.type == expected


def test_cpp_traditional_for_loop():
    """for (int i = 0; i < 10; i++) — C-style."""
    source = "for (int i = 0; i < 10; i++) { break }"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(source, 0)

    assert node is not None
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.FOR

    assert node.target is not None
    assert node.condition is not None
    assert isinstance(node.condition, BinaryOpNode)
    assert node.condition.op == "<"

    assert node.update is not None
    assert isinstance(node.update, UnaryOpNode)
    assert node.update.op == "++"


def test_cpp_traditional_for_empty_sections():
    """Регрессия: for(;;) — пустые секции. Должен остаться FOR, не FOREACH."""
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream("for (;;) {}", 0)
    assert node is not None
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.FOR
    assert node.target is None
    assert node.condition is None
    assert node.update is None
    assert node.body == []


def test_cpp_for_with_empty_body_and_semi():
    """for(int i=0; i<10; i++); — тело-пустышка."""
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream("for (int i = 0; i < 10; i++);", 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.FOR
    assert node.body == []


def test_cpp_for_rollback_to_foreach_on_no_semi():
    """Регрессия: C++ `for (x : xs)` — нет ';', должен сработать foreach-fallback."""
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream("for (x : xs) { break }", 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.FOREACH
    assert isinstance(node.target, VariableNode) and node.target.name == "x"
    assert isinstance(node.collection, VariableNode) and node.collection.name == "xs"


def test_for_foreach_does_not_leak_c_for_fields():
    """После отката с C-style на foreach поля condition/update должны быть None."""
    parser = WorkflowTestParser(lang="java")
    node = parser._parse_statement_stream("for (x : xs) { break }", 0)
    assert node.type == StatementType.FOREACH
    assert node.condition is None
    assert node.update is None


# =========================================================================
# 4. RETURN / BREAK / CONTINUE / PASS
# =========================================================================
@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
@pytest.mark.parametrize("scenario", ["return_value", "return_empty", "break", "continue"])
def test_isolated_simple_statements(lang: str, scenario: str):
    semi = "" if lang in ("py", "swift") else ";"

    if scenario == "return_value":
        source = f"return 1{semi}"
    elif scenario == "return_empty":
        source = f"return{semi}"
    elif scenario == "break":
        source = f"break{semi}"
    elif scenario == "continue":
        source = f"continue{semi}"
    else:
        source = ""

    if scenario == "return_empty" and lang == "swift":
        pytest.skip("Swift does not allow bare `return` without value in this layout")

    parser = WorkflowTestParser(lang=lang)
    node = parser._parse_statement_stream(source, 0)

    assert node is not None, f"{lang}/{scenario}: parser returned None"
    assert isinstance(node, StatementNode)

    if scenario == "return_value":
        assert node.type == StatementType.RETURN
        assert isinstance(node.value, LiteralNode)
        assert node.value.value == 1
    elif scenario == "return_empty":
        assert node.type == StatementType.RETURN
        assert node.value is None
    elif scenario == "break":
        assert node.type == StatementType.BREAK
    elif scenario == "continue":
        assert node.type == StatementType.CONTINUE


def test_python_pass():
    parser = WorkflowTestParser(lang="py")
    node = parser._parse_statement_stream("pass", 0)
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.PASS


def test_return_semicolon_consumed():
    """Регрессия: `return 1;` — ';' должен быть съеден, pos_after за ним."""
    parser = WorkflowTestParser(lang="cpp")
    src = "return 1;"
    node = parser._parse_statement_stream(src, 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.RETURN
    assert node.pos_after == len(src)


def test_return_empty_semicolon_consumed():
    """Регрессия: `return;` — ';' съеден, value = None."""
    parser = WorkflowTestParser(lang="cpp")
    src = "return;"
    node = parser._parse_statement_stream(src, 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.RETURN
    assert node.value is None
    assert node.pos_after == len(src)


# =========================================================================
# 5. Fallback: unsupported workflow не должен «тихо» пропадать
# =========================================================================
def test_unsupported_workflow_is_handled():
    """
    switch/try/case/do/raise пока не реализованы в _dispatch_workflow —
    они должны вернуть либо ErrorNode, либо StatementNode(EXPR),
    но НЕ None (иначе код «тихо» пропадёт).
    """
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream("switch", 0)
    assert node is not None, "Unsupported workflow was silently dropped"
    assert isinstance(node, (StatementNode, ErrorNode))


# =========================================================================
# 6. Boundary для условий (Swift `{`, Python `:`)
# =========================================================================
def test_swift_condition_boundary():
    """Swift `if x > 0 {` — условие парсится ДО `{`."""
    parser = WorkflowTestParser(lang="swift")
    node = parser._parse_statement_stream("if x > 0 { break }", 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.IF
    assert isinstance(node.condition, BinaryOpNode)
    assert node.condition.op == ">"


def test_python_condition_boundary():
    """Python `if x > 0:` — `:` НЕ съедается _parse_workflow_condition."""
    parser = WorkflowTestParser(lang="py")
    node = parser._parse_statement_stream("if x > 0:\n    pass", 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.IF
    assert isinstance(node.condition, BinaryOpNode)


# =========================================================================
# 7. _dispatch_workflow — прямой вызов
# =========================================================================
@pytest.mark.parametrize("kind,src,expected", [
    (WorkflowType.BREAK,    "break",                 StatementType.BREAK),
    (WorkflowType.CONTINUE, "continue",              StatementType.CONTINUE),
    (WorkflowType.PASS,     "pass",                  StatementType.PASS),
    (WorkflowType.IF,       "if flag:\n    pass",    StatementType.IF),
    (WorkflowType.WHILE,    "while flag:\n    pass", StatementType.WHILE),
    (WorkflowType.RETURN,   "return 1",              StatementType.RETURN),
])
def test_dispatch_workflow_supported(kind, src, expected):
    parser = WorkflowTestParser(lang="py")
    token_data = parser._peek_token(src, 0)
    node = parser._dispatch_workflow(src, 0, token_data, kind)
    assert node is not None
    assert isinstance(node, StatementNode)
    assert node.type == expected


def test_dispatch_workflow_unsupported_returns_none():
    """
    TRY/SWITCH/CASE/DO/RAISE/FINALLY — пока None (fallback вызывающего).
    Когда реализуете — поменяйте этот тест на проверку StatementNode/ErrorNode.
    """
    parser = WorkflowTestParser(lang="cpp")
    for kind in (WorkflowType.TRY, WorkflowType.SWITCH, WorkflowType.CASE,
                 WorkflowType.FINALLY):
        token_data = ("try", "workflow", 3)
        result = parser._dispatch_workflow("try {}", 0, token_data, kind)
        assert result is None, f"Expected None for {kind}, got {result}"


# =========================================================================
# 8. _parse_workflow — 3-аргументная обёртка (совместима с AstParserA)
# =========================================================================
def test_parse_workflow_three_args_wrapper():
    """AstParserA._parse_next_node зовёт _parse_workflow(source, pos, token_data)."""
    parser = WorkflowTestParser(lang="py")
    src = "break"
    token_data = parser._peek_token(src, 0)
    node = parser._parse_workflow(src, 0, token_data)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.BREAK


def test_parse_workflow_unknown_returns_none():
    parser = WorkflowTestParser(lang="py")
    token_data = ("hello", "identifier", 5)
    assert parser._parse_workflow("hello", 0, token_data) is None


# =========================================================================
# 9. Helper flags used by workflow
# =========================================================================
@pytest.mark.parametrize("lang,expected", [
    ("cpp",   True),
    ("java",  True),
    ("js",    True),
    ("py",    False),
    ("kt",    False),
    ("swift", False),
])
def test_supports_traditional_c_for(lang, expected):
    parser = WorkflowTestParser(lang=lang)
    assert parser.lang_helper.supports_traditional_c_for is expected


def test_foreach_collection_boundary_swift():
    parser = WorkflowTestParser(lang="swift")
    assert parser.lang_helper.foreach_collection_boundary == "{"


def test_allows_incomplete_block_swift():
    parser = WorkflowTestParser(lang="swift")
    assert parser.lang_helper.allows_incomplete_block is True


# =========================================================================
# 10. C-style for with comma-separated init / step
# =========================================================================
def test_cpp_for_comma_init_and_step():
    """for (i = 2, j = 30; i < 10; i++, j++) — всё распарсено."""
    src = "for (i = 2, j = 30; i < 10; i++, j++) { break }"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.FOR

    # target = первый init, inits = полный список
    assert node.target is not None
    assert len(node.inits) == 2, f"expected 2 inits, got {len(node.inits)}"
    # оба init — ASSIGN-узлы
    for n in node.inits:
        assert isinstance(n, StatementNode)
        assert n.type == StatementType.ASSIGN

    # condition
    assert isinstance(node.condition, BinaryOpNode)
    assert node.condition.op == "<"

    # update = первый step, updates = полный список
    assert node.update is not None
    assert len(node.updates) == 2, f"expected 2 updates, got {len(node.updates)}"
    # оба step — UnaryOpNode(++)
    for n in node.updates:
        assert isinstance(n, UnaryOpNode)
        assert n.op == "++"


def test_cpp_for_comma_init_typed():
    """for (int i = 0, j = 10; i < j; i++, j--) — типизированный init."""
    src = "for (int i = 0, j = 10; i < j; i++, j--) { break }"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.FOR
    assert len(node.inits) == 2
    assert len(node.updates) == 2

    # update: ++ и --
    ops = {n.op for n in node.updates}
    assert ops == {"++", "--"}


def test_cpp_for_single_init_no_inits_list():
    """for (i = 0; ...) — inits пустой (обратная совместимость)."""
    src = "for (i = 0; i < 10; i++) { break }"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(src, 0)

    assert node.type == StatementType.FOR
    assert node.target is not None
    assert node.inits == []      # одиночный init — inits пуст
    assert node.update is not None
    assert node.updates == []    # одиночный step — updates пуст


def test_cpp_for_empty_init_cond_step():
    """for (;;) — всё пусто, inits/updates пустые."""
    src = "for (;;) {}"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(src, 0)

    assert node.type == StatementType.FOR
    assert node.target is None
    assert node.condition is None
    assert node.update is None
    assert node.inits == []
    assert node.updates == []
    assert node.body == []


def test_cpp_for_partial_empty_sections():
    """for (i = 0; ; i++) — пустой condition."""
    src = "for (i = 0; ; i++) { break }"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(src, 0)

    assert node.type == StatementType.FOR
    assert node.target is not None
    assert node.condition is None
    assert node.update is not None


def test_cpp_for_rollback_clears_inits():
    """Если C-style откатился на foreach — inits/updates пустые."""
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream("for (x : xs) { break }", 0)
    assert node.type == StatementType.FOREACH
    assert node.inits == []
    assert node.updates == []




# =========================================================================
# 11. DO / WHILE  and  RAISE / THROW
# =========================================================================
@pytest.mark.parametrize("lang", ["cpp", "java", "js", "kt"])
def test_do_while_c_family(lang: str):
    """do { break } while (flag); — C-family."""
    src = "do { break } while (flag);"
    parser = WorkflowTestParser(lang=lang)
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.DO_WHILE
    assert len(node.body) == 1
    assert node.body[0].type == StatementType.BREAK
    assert isinstance(node.condition, VariableNode)
    assert node.condition.name == "flag"


def test_do_while_swift():
    """repeat { break } while flag — Swift."""
    src = "repeat { break } while flag"
    parser = WorkflowTestParser(lang="swift")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.DO_WHILE
    assert len(node.body) == 1
    assert node.body[0].type == StatementType.BREAK
    assert isinstance(node.condition, VariableNode)
    assert node.condition.name == "flag"


def test_do_while_with_compound_condition():
    src = "do { break } while (x > 0 && !flag);"
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.DO_WHILE
    assert isinstance(node.condition, BinaryOpNode)


@pytest.mark.parametrize("lang,src", [
    ("py",   "raise ValueError"),
    ("java", "throw e;"),
    ("cpp",  "throw e;"),
    ("js",   "throw e;"),
])
def test_raise_statement(lang: str, src: str):
    """raise <expr> / throw <expr>; — StatementNode(RAISE, value=expr)."""
    parser = WorkflowTestParser(lang=lang)
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.RAISE
    assert node.value is not None
    assert isinstance(node.value, VariableNode)


def test_raise_empty_cpp_rethrow():
    """C++ `throw;` — re-throw, value=None."""
    parser = WorkflowTestParser(lang="cpp")
    node = parser._parse_statement_stream("throw;", 0)
    assert node is not None and isinstance(node, StatementNode)
    assert node.type == StatementType.RAISE
    assert node.value is None
    assert node.pos_after == len("throw;")


# =========================================================================
# 12. EXTENSION (Swift)
# =========================================================================
def test_swift_extension_basic():
    """extension Foo { break } — top-level, body parsed."""
    src = "extension Foo { break }"
    parser = WorkflowTestParser(lang="swift")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.target is not None
    assert isinstance(node.target, VariableNode)
    assert node.target.name == "Foo"
    assert len(node.body) == 1


def test_swift_extension_with_bases():
    """extension Foo: Bar, Baz { break } — bases consumed."""
    src = "extension Foo: Bar, Baz { break }"
    parser = WorkflowTestParser(lang="swift")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.target.name == "Foo"
    assert len(node.body) == 1


def test_swift_extension_empty_body():
    """extension Foo {} — пустое тело."""
    src = "extension Foo {}"
    parser = WorkflowTestParser(lang="swift")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None and isinstance(node, StatementNode)
    assert node.target.name == "Foo"
    assert node.body == []


def test_extension_missing_name():
    """extension без имени — ErrorNode (не падение)."""
    src = "extension { }"
    parser = WorkflowTestParser(lang="swift")
    node = parser._parse_statement_stream(src, 0)

    assert node is not None