from __future__ import annotations


from common.ast.ast_parser_func import AstParserFunc
from common.ast.types import (
    MethodNode,
    StatementNode,
    StatementType,
)


def test_python_method_does_not_swallow_next_top_level():
    parser = AstParserFunc(lang="py")
    src = "def foo():\n    return 1\nx = 5\n"
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2

    m = module.global_body[0]
    assert isinstance(m, MethodNode)
    assert m.name == "foo"
    assert len(m.body) == 1
    assert m.body[0].type == StatementType.RETURN

    s = module.global_body[1]
    assert isinstance(s, StatementNode)
    assert s.type == StatementType.ASSIGN


def test_python_nested_if_in_method():
    parser = AstParserFunc(lang="py")
    src = (
        "def foo():\n"
        "    if x:\n"
        "        return 1\n"
        "    return 2\n"
        "y = 10\n"
    )
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2

    m = module.global_body[0]
    assert isinstance(m, MethodNode)
    assert len(m.body) == 2
    assert m.body[0].type == StatementType.IF
    assert m.body[1].type == StatementType.RETURN

    assert isinstance(module.global_body[1], StatementNode)


def test_python_method_with_blank_lines():
    parser = AstParserFunc(lang="py")
    src = "def foo():\n    return 1\n\nx = 5\n"
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2


def test_python_method_with_comment_body():
    parser = AstParserFunc(lang="py")
    src = "def foo():\n    # note\n    return 1\nx = 5\n"
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2
    assert isinstance(module.global_body[0], MethodNode)