from __future__ import annotations


from common.ast.ast_parser import AstParser
from common.ast.types import EnumNode


def _parse_enum(src, lang):
    p = AstParser(lang=lang)
    m = p.parse(src, "")
    assert not m.errors, m.errors
    assert len(m.global_body) == 1
    node = m.global_body[0]
    assert isinstance(node, EnumNode)
    return node


# --- Java ---
def test_java_enum_simple():
    node = _parse_enum("enum Color { RED, GREEN, BLUE }", "java")
    assert node.name == "Color"
    assert [m.name for m in node.members] == ["RED", "GREEN", "BLUE"]


# --- C++ ---
def test_cpp_enum():
    node = _parse_enum("enum Color { RED, GREEN, BLUE };", "cpp")
    assert node.name == "Color"
    assert [m.name for m in node.members] == ["RED", "GREEN", "BLUE"]


def test_cpp_enum_class():
    node = _parse_enum("enum class Color { RED, GREEN };", "cpp")
    assert node.name == "Color"
    assert [m.name for m in node.members] == ["RED", "GREEN"]


def test_cpp_enum_with_values():
    node = _parse_enum("enum Color { RED = 1, GREEN = 2, BLUE = 3 };", "cpp")
    assert len(node.members) == 3
    assert node.members[0].initial_value.value == 1


# --- Kotlin ---
def test_kt_enum_class():
    node = _parse_enum("enum class Color { RED, GREEN, BLUE }", "kt")
    assert node.name == "Color"
    assert [m.name for m in node.members] == ["RED", "GREEN", "BLUE"]


# --- Swift (`case`) ---
def test_swift_enum():
    node = _parse_enum("enum Color { case red, green, blue }", "swift")
    assert node.name == "Color"
    assert [m.name for m in node.members] == ["red", "green", "blue"]