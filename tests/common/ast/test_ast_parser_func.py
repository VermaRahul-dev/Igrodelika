from __future__ import annotations

import pytest

from common.ast.ast_parser_func import AstParserFunc
from common.ast.types import (
    LiteralNode,
    MethodNode,
    StatementType,
)

AVAILABLE_LANGUAGES = ["py", "js", "cpp", "kt", "swift", "java"]


# =========================================================================
# 1. PREFIX — keyword, modifiers, return type, name
# =========================================================================
@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
@pytest.mark.parametrize("with_specifiers", [False, True])
def test_method_prefix_and_name_extraction(lang: str, with_specifiers: bool):
    if lang == "py":
        source = "def calculate_weight"
    elif lang == "kt":
        source = "fun calculate_weight"
    elif lang == "swift":
        source = "func calculate_weight"
    elif lang == "js":
        source = "function calculate_weight"
    elif lang in ("cpp", "java"):
        if with_specifiers:
            source = "public static int calculate_weight" if lang == "java" else \
                     "private virtual int calculate_weight"
        else:
            source = "int calculate_weight"
    else:
        source = ""

    if lang in ("py", "js", "kt", "swift") and with_specifiers:
        pytest.skip("Specifier chains are specific to C-family static types")

    parser = AstParserFunc(lang=lang)
    node = MethodNode(name="", parameters=[], body=[], pos=0, pos_after=0)
    token_data = parser._peek_token(source, 0)

    parser._parse_method_prefix(source, node, token_data)

    assert node.name == "calculate_weight"

    if lang in ("cpp", "java"):
        assert node.return_type is not None
        assert node.return_type.name == "int"
        if with_specifiers and lang == "java":
            assert node.is_static is True
            assert node.is_class_level is True
            assert node.is_instance_level is False


# =========================================================================
# 2. PARAMETERS — empty / list / defaults / vararg
# =========================================================================
@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
@pytest.mark.parametrize("scenario", ["empty", "list", "defaults", "vararg"])
def test_method_parameters_extraction(lang: str, scenario: str):
    if scenario == "empty":
        source = "()"
    elif scenario == "list":
        if lang in ("cpp", "java"): source = "(int speed, String name)"
        elif lang in ("kt", "swift"): source = "(speed: Int, name: String)"
        elif lang == "py": source = "(speed: int, name)"
        else: source = "(speed, name)"
    elif scenario == "defaults":
        if lang in ("cpp", "java"): source = "(int timeout = 5)"
        elif lang in ("kt", "swift"): source = "(timeout: Int = 5)"
        else: source = "(timeout = 5)"
    elif scenario == "vararg":
        if lang == "py": source = "(*messages)"
        elif lang == "kt": source = "(vararg messages: String)"
        elif lang == "cpp": source = "(String... messages)"
        elif lang in ("java", "swift", "js"): pytest.skip("Skipping explicit vararg variant")
    else:
        source = "()"

    parser = AstParserFunc(lang=lang)
    node = MethodNode(name="test", parameters=[], body=[], pos=0, pos_after=0)
    node.pos_after = 0

    parser._parse_method_params(source, node)

    if scenario == "empty":
        assert len(node.parameters) == 0
    elif scenario == "list":
        assert len(node.parameters) == 2
        assert node.parameters[0].name == "speed"
        assert node.parameters[1].name == "name"
    elif scenario == "defaults":
        assert len(node.parameters) == 1
        assert node.parameters[0].name == "timeout"
        assert isinstance(node.parameters[0].initial_value, LiteralNode)
        assert node.parameters[0].initial_value.value == 5
    elif scenario == "vararg":
        assert len(node.parameters) == 1
        assert node.parameters[0].name == "messages"
        assert node.parameters[0].is_vararg is True


def test_python_kwargs():
    """`**kwargs` — is_vararg=True, is_kwarg=True."""
    parser = AstParserFunc(lang="py")
    node = MethodNode(name="test", parameters=[], body=[], pos=0, pos_after=0)
    parser._parse_method_params("(**options)", node)

    assert len(node.parameters) == 1
    p = node.parameters[0]
    assert p.name == "options"
    assert p.is_vararg is True
    assert p.is_kwarg is True


def test_many_parameters():
    """Бесконечное число аргументов — цикл до ')'."""
    parser = AstParserFunc(lang="py")
    node = MethodNode(name="test", parameters=[], body=[], pos=0, pos_after=0)
    parser._parse_method_params("(a, b, c, d, e, f, g, h, i, j)", node)
    assert len(node.parameters) == 10
    assert [p.name for p in node.parameters] == list("abcdefghij")


# =========================================================================
# 3. SUFFIX — return type
# =========================================================================
@pytest.mark.parametrize("lang", ["py", "kt", "swift", "js"])
def test_method_suffix_return_type(lang: str):
    if lang == "py": source = " -> int:"
    elif lang == "kt": source = " : Int {"
    elif lang == "swift": source = " -> Int {"
    else: source = " {"

    parser = AstParserFunc(lang=lang)
    node = MethodNode(name="test", parameters=[], body=[], pos=0, pos_after=0)
    node.pos_after = 0

    parser._parse_method_suffix(source, node)

    if lang in ("py", "kt", "swift"):
        assert node.return_type is not None
        assert node.return_type.name.lower() == "int"
    else:
        assert node.return_type is None


# =========================================================================
# 4. KOTLIN EXPRESSION BODY
# =========================================================================
def test_kotlin_expression_body_assignment():
    source = "= 42"
    parser = AstParserFunc(lang="kt")
    node = MethodNode(name="get_code", parameters=[], body=[], pos=0, pos_after=0)
    node.pos_after = 0

    parser._parse_method_body(source, node)

    assert len(node.body) == 1
    method_node = node.body[0]
    assert method_node.type == StatementType.RETURN
    assert isinstance(method_node.value, LiteralNode)
    assert method_node.value.value == 42
    assert node.return_type is not None
    assert node.return_type.name == "Int"


def test_python_expression_body_not_supported():
    """В Python `= 42` после сигнатуры — не expression body."""
    parser = AstParserFunc(lang="py")
    assert parser.lang_helper.supports_expression_body is False



