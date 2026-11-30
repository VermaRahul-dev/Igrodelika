from __future__ import annotations

import pytest

from common.ast.ast_parser_generics import AstParserGenerics


class GenericsTestParser(AstParserGenerics):
    pass


AVAILABLE_LANGUAGES = ["py", "js", "cpp", "kt", "swift", "java"]


@pytest.mark.parametrize("lang,src,expected_names", [
    ("cpp",   "<T>",                            ["T"]),
    ("cpp",   "<T, U>",                         ["T", "U"]),
    ("cpp",   "<typename T, int N>",            ["T", "N"]),
    ("java",  "<T>",                            ["T"]),
    ("java",  "<T, U>",                         ["T", "U"]),
    ("java",  "<T extends Comparable<T>>",      ["T"]),
    ("kt",    "<T>",                            ["T"]),
    ("kt",    "<T : Comparable<T>>",            ["T"]),
    ("kt",    "<K, V>",                         ["K", "V"]),
    ("swift", "<T>",                            ["T"]),
    ("swift", "<T: Codable>",                   ["T"]),
    ("js",    "<T>",                            ["T"]),
])
def test_generic_declaration_names(lang: str, src: str, expected_names):
    parser = GenericsTestParser(lang=lang)
    params, pos_after = parser._parse_generic_declaration(src, 0)

    assert [p.name for p in params] == expected_names
    assert pos_after == len(src)


def test_generic_bound_kt():
    parser = GenericsTestParser(lang="kt")
    params, _ = parser._parse_generic_declaration("<T : Comparable<T>>", 0)
    assert len(params) == 1
    assert params[0].name == "T"
    assert params[0].bound is not None
    assert params[0].bound.name == "Comparable"
    assert len(params[0].bound.arguments) == 1
    assert params[0].bound.arguments[0].name == "T"


def test_generic_bound_java_extends():
    parser = GenericsTestParser(lang="java")
    params, _ = parser._parse_generic_declaration("<T extends Number>", 0)
    assert len(params) == 1
    assert params[0].bound is not None
    assert params[0].bound.name == "Number"


def test_generic_cpp_template():
    parser = GenericsTestParser(lang="cpp")
    params, _ = parser._parse_generic_declaration("template<typename T, int N>", 0)
    assert [p.name for p in params] == ["T", "N"]


def test_no_generic_list():
    parser = GenericsTestParser(lang="cpp")
    params, pos_after = parser._parse_generic_declaration("foo", 0)
    assert params == []
    assert pos_after == 0   # nothing consumed


def test_nested_generic_args():
    parser = GenericsTestParser(lang="kt")
    params, _ = parser._parse_generic_declaration("<T : Comparable<T>>", 0)
    bound = params[0].bound
    assert bound is not None
    assert bound.name == "Comparable"
    assert bound.arguments[0].name == "T"