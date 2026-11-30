from __future__ import annotations

import pytest

from common.ast.ast_parser_class import AstParserClass
from common.ast.types import (
    ClassNode,
    CommentNode,
    MethodNode,
    PropertyNode,
    StatementNode,
)


class ClassTestParser(AstParserClass):
    pass


# =========================================================================
# Helpers
# =========================================================================
def _parse_top(src: str, lang: str):
    """Parse a single top-level declaration via parse() and return it."""
    parser = ClassTestParser(lang=lang)
    module = parser.parse(src, file_path="")
    assert not module.errors, f"parse() errors: {module.errors}"
    assert len(module.global_body) == 1, \
        f"expected 1 top-level node, got {len(module.global_body)}: {module.global_body}"
    return module.global_body[0]


def _methods(node: ClassNode):
    return [n for n in node.body if isinstance(n, MethodNode)]


def _properties(node: ClassNode):
    return [n for n in node.body if isinstance(n, PropertyNode)]


def _nested(node: ClassNode):
    return [n for n in node.body if isinstance(n, ClassNode)]


# =========================================================================
# 1. Class name + body (basic)
# =========================================================================
def test_class_cpp_basic():
    src = "class Foo { int x = 10; int get() { return x; } };"
    node = _parse_top(src, "cpp")

    assert isinstance(node, ClassNode)
    assert node.name == "Foo"

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "x"
    assert props[0].initial_value.value == 10

    methods = _methods(node)
    assert len(methods) == 1
    assert methods[0].name == "get"


def test_class_java_basic():
    src = "class Foo { int x = 10; }"
    node = _parse_top(src, "java")

    assert isinstance(node, ClassNode)
    assert node.name == "Foo"
    assert len(_properties(node)) == 1


def test_class_kt_basic():
    src = "open class Foo<T> : Bar<T>(), I { }"
    node = _parse_top(src, "kt")

    assert isinstance(node, ClassNode)
    assert node.name == "Foo"
    assert len(node.generics) == 1


def test_class_swift_basic():
    src = "class Foo: Bar, I { }"
    node = _parse_top(src, "swift")

    assert isinstance(node, ClassNode)
    assert node.name == "Foo"
    assert len(node.base_types) == 2


def test_class_js_basic():
    src = "class Foo extends Bar { }"
    node = _parse_top(src, "js")

    assert isinstance(node, ClassNode)
    assert node.name == "Foo"
    assert len(node.base_types) == 1
    assert node.base_types[0].name == "Bar"


def test_class_with_method():
    src = "class Foo { int get() { return 1; } }"
    node = _parse_top(src, "cpp")

    assert isinstance(node, ClassNode)
    methods = _methods(node)
    assert len(methods) == 1
    assert methods[0].name == "get"
    assert len(methods[0].body) == 1


# =========================================================================
# 2. Nested classes
# =========================================================================
def test_class_with_nested_class():
    src = "class Outer { class Inner { int x = 1; } int y = 2; }"
    node = _parse_top(src, "cpp")

    assert isinstance(node, ClassNode)
    assert node.name == "Outer"

    nested = _nested(node)
    assert len(nested) == 1
    assert nested[0].name == "Inner"
    assert len(_properties(nested[0])) == 1
    assert _properties(nested[0])[0].name == "x"

    assert len(node.body) == 2
    assert isinstance(node.body[0], ClassNode)
    assert node.body[0].name == "Inner"
    assert isinstance(node.body[1], PropertyNode)
    assert node.body[1].name == "y"


def test_deeply_nested_classes():
    src = "class A { class B { class C { int x = 1; } } }"
    node = _parse_top(src, "cpp")

    assert node.name == "A"
    b = _nested(node)[0]
    assert b.name == "B"
    c = _nested(b)[0]
    assert c.name == "C"
    assert len(_properties(c)) == 1


# =========================================================================
# 3. Annotations
# =========================================================================
def test_annotation_on_class():
    src = "@Override class Foo { }"
    node = _parse_top(src, "java")

    assert isinstance(node, ClassNode)
    assert len(node.annotations) == 1
    assert node.annotations[0].name == "Override"


def test_annotation_on_method():
    src = "class Foo { @Override int get() { return 1; } }"
    node = _parse_top(src, "java")

    methods = _methods(node)
    assert len(methods) == 1
    assert methods[0].name == "get"
    assert len(methods[0].annotations) == 1
    assert methods[0].annotations[0].name == "Override"


def test_multiple_annotations():
    src = "@A @B class Foo { }"
    node = _parse_top(src, "java")

    assert isinstance(node, ClassNode)
    assert len(node.annotations) == 2
    assert {a.name for a in node.annotations} == {"A", "B"}


def test_annotation_with_args():
    src = "@SuppressWarnings(\"unchecked\") class Foo { }"
    node = _parse_top(src, "java")

    assert isinstance(node, ClassNode)
    assert len(node.annotations) == 1
    assert node.annotations[0].name == "SuppressWarnings"
    assert len(node.annotations[0].arguments) == 1


def test_annotation_dotted():
    src = "@com.example.A class Foo { }"
    node = _parse_top(src, "java")

    assert len(node.annotations) == 1
    assert node.annotations[0].name == "com.example.A"


def test_annotation_on_nested_class():
    src = "class Outer { @A class Inner { } }"
    node = _parse_top(src, "java")

    nested = _nested(node)
    assert len(nested) == 1
    assert len(nested[0].annotations) == 1
    assert nested[0].annotations[0].name == "A"


# =========================================================================
# 4. Specifiers
# =========================================================================
def test_class_public_java():
    src = "public class Foo { }"
    node = _parse_top(src, "java")
    assert node.specifiers == ["public"]


def test_class_multiple_specifiers_java():
    src = "public final class Foo { }"
    node = _parse_top(src, "java")
    assert set(node.specifiers) == {"public", "final"}


def test_class_open_kt():
    src = "open class Foo { }"
    node = _parse_top(src, "kt")
    assert "open" in node.specifiers


def test_class_data_kt():
    src = "data class Foo { }"
    node = _parse_top(src, "kt")
    assert "data" in node.specifiers


def test_class_abstract_kt():
    src = "abstract class Foo { }"
    node = _parse_top(src, "kt")
    assert "abstract" in node.specifiers


def test_class_no_specifiers():
    src = "class Foo { }"
    node = _parse_top(src, "cpp")
    assert node.specifiers == []


# =========================================================================
# 5. Value-type semantics
# =========================================================================
def test_cpp_struct_value_type():
    src = "struct Point { int x; };"
    node = _parse_top(src, "cpp")
    assert node.is_value_type is True
    assert node.is_interface is False


def test_cpp_class_not_value_type():
    src = "class Point { int x; };"
    node = _parse_top(src, "cpp")
    assert node.is_value_type is False


def test_kt_data_class_value_type():
    src = "data class Point { }"
    node = _parse_top(src, "kt")
    assert node.is_value_type is True
    assert "data" in node.specifiers


def test_kt_regular_class_not_value_type():
    src = "class Point { }"
    node = _parse_top(src, "kt")
    assert node.is_value_type is False


def test_java_class_not_value_type():
    src = "class Point { int x; }"
    node = _parse_top(src, "java")
    assert node.is_value_type is False


def test_py_dataclass_value_type():
    src = "@dataclass\nclass Point:\n    x: int = 0\n    y: int = 0\n"
    node = _parse_top(src, "py")
    assert node.is_value_type is True
    assert node.is_frozen is False


def test_py_dataclass_frozen():
    src = "@dataclass(frozen=True)\nclass Point:\n    x: int = 0\n"
    node = _parse_top(src, "py")
    assert node.is_value_type is True
    assert node.is_frozen is True


def test_py_regular_class_not_value_type():
    src = "class Point:\n    x = 0\n"
    node = _parse_top(src, "py")
    assert node.is_value_type is False


# =========================================================================
# 6. Inheritance
# =========================================================================
def test_class_java_extends_implements():
    src = "class Foo extends Bar implements I1, I2 { }"
    node = _parse_top(src, "java")

    names = [t.name for t in node.base_types]
    assert "Bar" in names
    assert "I1" in names
    assert "I2" in names


def test_class_java_extends_generic():
    src = "class Foo extends Bar<T> implements I<T> { }"
    node = _parse_top(src, "java")

    bar = [t for t in node.base_types if t.name == "Bar"]
    assert len(bar) == 1
    assert len(bar[0].arguments) == 1
    assert bar[0].arguments[0].name == "T"


def test_class_kt_constructor_call():
    src = "class Foo : Bar<T>(), I { }"
    node = _parse_top(src, "kt")

    names = [t.name for t in node.base_types]
    assert "Bar" in names
    assert "I" in names
    bar = [t for t in node.base_types if t.name == "Bar"][0]
    assert len(bar.arguments) == 1


def test_class_cpp_access_modifiers():
    src = "class Foo : public Bar, private Baz { };"
    node = _parse_top(src, "cpp")

    names = [t.name for t in node.base_types]
    assert "Bar" in names
    assert "Baz" in names


def test_class_python_bases():
    src = "class Foo(Base1, Base2):\n    pass\n"
    node = _parse_top(src, "py")

    names = [t.name for t in node.base_types]
    assert names == ["Base1", "Base2"]


def test_class_no_inheritance():
    src = "class Foo { }"
    node = _parse_top(src, "cpp")
    assert node.base_types == []


# =========================================================================
# 7. Generics (declarations)
# =========================================================================
def test_class_java_with_generics():
    src = "class Box<T> { }"
    node = _parse_top(src, "java")

    assert len(node.generics) == 1
    assert node.generics[0].name == "T"


def test_class_multiple_generics():
    src = "class Pair<K, V> { }"
    node = _parse_top(src, "java")

    assert [g.name for g in node.generics] == ["K", "V"]


def test_class_java_generic_extends():
    src = "class Box<T extends Number> { }"
    node = _parse_top(src, "java")

    assert len(node.generics) == 1
    assert node.generics[0].bound is not None
    assert node.generics[0].bound.name == "Number"


def test_class_kt_generic_bound():
    src = "class Box<T : Comparable<T>> { }"
    node = _parse_top(src, "kt")

    assert len(node.generics) == 1
    g = node.generics[0]
    assert g.bound is not None
    assert g.bound.name == "Comparable"
    assert len(g.bound.arguments) == 1


def test_class_swift_generic_bound():
    src = "class Box<T: Codable> { }"
    node = _parse_top(src, "swift")

    assert len(node.generics) == 1
    assert node.generics[0].bound is not None
    assert node.generics[0].bound.name == "Codable"


# =========================================================================
# 8. Python classes
# =========================================================================
def test_class_python_basic():
    src = "class Foo:\n    x: int = 10\n    def get(self):\n        return 1\n"
    node = _parse_top(src, "py")

    assert isinstance(node, ClassNode)
    assert node.name == "Foo"

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "x"

    methods = _methods(node)
    assert len(methods) == 1
    assert methods[0].name == "get"
    assert len(methods[0].body) == 1


def test_class_python_nested_class():
    src = (
        "class Outer:\n"
        "    class Inner:\n"
        "        pass\n"
        "    x = 1\n"
    )
    node = _parse_top(src, "py")

    assert node.name == "Outer"
    nested = _nested(node)
    assert len(nested) == 1
    assert nested[0].name == "Inner"
    assert len(_properties(node)) == 1
    assert _properties(node)[0].name == "x"


def test_class_python_does_not_swallow_next_top_level():
    """Smoke: Python class body must not swallow the next top-level code."""
    src = "class Foo:\n    x = 10\ny = 5\n"
    parser = ClassTestParser(lang="py")
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2
    assert isinstance(module.global_body[0], ClassNode)
    assert isinstance(module.global_body[1], StatementNode)


def test_python_classmethod():
    src = (
        "class Foo:\n"
        "    @classmethod\n"
        "    def make(cls):\n"
        "        pass\n"
    )
    node = _parse_top(src, "py")

    methods = _methods(node)
    assert len(methods) == 1
    m = methods[0]
    assert m.name == "make"
    assert m.is_class_level is True
    assert m.is_instance_level is False
    assert len(m.annotations) == 1
    assert m.annotations[0].name == "classmethod"


def test_python_staticmethod():
    src = (
        "class Foo:\n"
        "    @staticmethod\n"
        "    def helper():\n"
        "        pass\n"
    )
    node = _parse_top(src, "py")

    methods = _methods(node)
    assert len(methods) == 1
    m = methods[0]
    assert m.name == "helper"
    assert m.is_static is True
    assert m.is_instance_level is False


def test_python_regular_method_is_instance_level():
    src = (
        "class Foo:\n"
        "    def get(self):\n"
        "        pass\n"
    )
    node = _parse_top(src, "py")

    methods = _methods(node)
    assert len(methods) == 1
    m = methods[0]
    assert m.is_static is False
    assert m.is_class_level is False
    assert m.is_instance_level is True


# =========================================================================
# 9. Body structure
# =========================================================================
def test_class_body_only_properties():
    src = "class Foo { int x = 1; int y = 2; };"
    node = _parse_top(src, "cpp")

    assert len(_properties(node)) == 2
    assert _methods(node) == []


def test_class_body_only_methods():
    src = "class Foo { int a() { return 1; } int b() { return 2; } };"
    node = _parse_top(src, "cpp")

    assert len(_methods(node)) == 2
    assert _properties(node) == []


def test_class_body_mixed_order():
    src = "class Foo { int x = 1; int get() { return 1; } int y = 2; };"
    node = _parse_top(src, "cpp")

    assert len(node.body) == 3
    assert isinstance(node.body[0], PropertyNode)
    assert node.body[0].name == "x"
    assert isinstance(node.body[1], MethodNode)
    assert node.body[1].name == "get"
    assert isinstance(node.body[2], PropertyNode)
    assert node.body[2].name == "y"


def test_class_body_empty_braced():
    src = "class Foo { }"
    node = _parse_top(src, "cpp")
    assert node.body == []


def test_class_body_empty_python():
    src = "class Foo:\n    pass\n"
    node = _parse_top(src, "py")
    # Python class must have at least `pass`
    assert len(node.body) >= 1


def test_class_body_comment():
    src = "class Foo {\n    // note\n    int x = 1;\n};"
    node = _parse_top(src, "cpp")

    comments = [n for n in node.body if isinstance(n, CommentNode)]
    assert len(comments) == 1
    assert len(_properties(node)) == 1


# =========================================================================
# 9.5. Fields (properties) — different languages
# =========================================================================
def test_class_field_no_initializer_cpp():
    src = "class Foo { int x; };"
    node = _parse_top(src, "cpp")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "x"
    assert props[0].initial_value is None
    assert props[0].type_hint is not None
    assert props[0].type_hint.name == "int"


def test_class_field_with_type_cpp():
    src = "class Foo { string name; };"
    node = _parse_top(src, "cpp")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "name"
    assert props[0].type_hint is not None
    assert props[0].type_hint.name == "string"


def test_class_field_kt_val():
    src = "class Foo { val x: Int = 10 }"
    node = _parse_top(src, "kt")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "x"
    assert props[0].type_hint is not None
    assert props[0].type_hint.name == "Int"
    assert props[0].initial_value is not None
    assert props[0].initial_value.value == 10


def test_class_field_kt_var():
    src = "class Foo { var x: Int = 10 }"
    node = _parse_top(src, "kt")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "x"


def test_class_field_py_typed():
    src = "class Foo:\n    name: str = \"\"\n"
    node = _parse_top(src, "py")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "name"
    assert props[0].type_hint is not None
    assert props[0].type_hint.name == "str"


def test_class_field_py_no_default():
    src = "class Foo:\n    name: str\n"
    node = _parse_top(src, "py")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "name"
    assert props[0].initial_value is None


def test_class_field_js_no_initializer():
    src = "class Foo { x; }"
    node = _parse_top(src, "js")

    props = _properties(node)
    assert len(props) == 1
    assert props[0].name == "x"


# =========================================================================
# 10. Body boundaries (smoke)
# =========================================================================
@pytest.mark.parametrize("lang,src", [
    ("cpp",  "class Foo { int x = 1; }; int y = 2;"),
    ("java", "class Foo { int x = 1; } int y = 2;"),
    ("kt",   "class Foo { } val y = 2"),
    ("js",   "class Foo { } let y = 2;"),
])
def test_class_does_not_swallow_next_top_level(lang, src):
    parser = ClassTestParser(lang=lang)
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2
    assert isinstance(module.global_body[0], ClassNode)
    assert isinstance(module.global_body[1], StatementNode)


def test_python_two_classes_in_row():
    src = "class A:\n    pass\nclass B:\n    pass\n"
    parser = ClassTestParser(lang="py")
    module = parser.parse(src, file_path="")

    assert not module.errors, module.errors
    assert len(module.global_body) == 2
    assert module.global_body[0].name == "A"
    assert module.global_body[1].name == "B"


# =========================================================================
# 11. Interfaces / structs
# =========================================================================
def test_class_interface_java():
    src = "interface Foo { int get(); }"
    node = _parse_top(src, "java")

    assert isinstance(node, ClassNode)
    assert node.is_interface is True


def test_class_interface_kt():
    src = "interface Foo { }"
    node = _parse_top(src, "kt")

    assert isinstance(node, ClassNode)
    assert node.is_interface is True


# =========================================================================
# 12. Error handling (do not crash)
# =========================================================================
def test_class_missing_name():
    src = "class { }"
    parser = ClassTestParser(lang="cpp")
    module = parser.parse(src, file_path="")
    assert isinstance(module, type(module))


def test_class_missing_body_cpp():
    src = "class Foo;"
    parser = ClassTestParser(lang="cpp")
    module = parser.parse(src, file_path="")
    assert isinstance(module, type(module))


# =========================================================================
# 13. Python @property / @x.setter
# =========================================================================
def test_python_property_getter():
    """@property -> PropertyNode with getter_method."""
    src = (
        "class Foo:\n"
        "    @property\n"
        "    def x(self):\n"
        "        return self._x\n"
    )
    node = _parse_top(src, "py")

    assert isinstance(node, ClassNode)
    props = _properties(node)
    assert len(props) == 1
    p = props[0]
    assert p.name == "x"
    assert p.getter_method is not None
    assert isinstance(p.getter_method, MethodNode)
    assert p.getter_method.name == "x"
    assert p.setter_method is None
    assert _methods(node) == []


def test_python_property_getter_and_setter():
    """@property + @x.setter -> PropertyNode with both."""
    src = (
        "class Foo:\n"
        "    @property\n"
        "    def x(self):\n"
        "        return self._x\n"
        "    @x.setter\n"
        "    def x(self, v):\n"
        "        self._x = v\n"
    )
    node = _parse_top(src, "py")

    props = _properties(node)
    assert len(props) == 1
    p = props[0]
    assert p.name == "x"
    assert p.getter_method is not None
    assert p.setter_method is not None
    assert p.getter_method.name == "x"
    assert p.setter_method.name == "x"
    assert _methods(node) == []


def test_python_property_setter_only():
    """@x.setter without @property — empty PropertyNode with setter."""
    src = (
        "class Foo:\n"
        "    @x.setter\n"
        "    def x(self, v):\n"
        "        self._x = v\n"
    )
    node = _parse_top(src, "py")

    props = _properties(node)
    assert len(props) == 1
    p = props[0]
    assert p.name == "x"
    assert p.getter_method is None
    assert p.setter_method is not None


def test_python_property_mixed_with_regular_method():
    """Property + regular method in same class."""
    src = (
        "class Foo:\n"
        "    @property\n"
        "    def x(self):\n"
        "        return self._x\n"
        "    def get(self):\n"
        "        pass\n"
    )
    node = _parse_top(src, "py")

    props = _properties(node)
    methods = _methods(node)

    assert len(props) == 1
    assert props[0].name == "x"
    assert len(methods) == 1
    assert methods[0].name == "get"


# =========================================================================
# 14. Pending features — NOT YET SUPPORTED (skipped with TODO)
# =========================================================================
@pytest.mark.skip(reason="C++ `template<typename T> class Foo` not yet supported")
def test_cpp_template_class():
    src = "template<typename T> class Box { };"
    node = _parse_top(src, "cpp")
    assert len(node.generics) == 1
    assert node.generics[0].name == "T"


@pytest.mark.skip(reason="C++ `std::vector<int>` in expressions not yet supported")
def test_cpp_std_vector_usage():
    pass


@pytest.mark.skip(reason="Java `new X()` not yet supported")
def test_java_new_expression():
    pass


@pytest.mark.skip(reason="Kotlin primary constructor `class Point(val x: Int)` not yet supported")
def test_kt_primary_constructor():
    pass


@pytest.mark.skip(reason="Kotlin `companion object` not yet supported")
def test_kt_companion_object():
    pass


@pytest.mark.skip(reason="@dataclass __init__ auto-generation not yet supported")
def test_python_dataclass_auto_init():
    pass


@pytest.mark.skip(reason="@dataclass field(default=...) parsing not yet supported")
def test_python_dataclass_field_default():
    pass


@pytest.mark.skip(reason="Python `self.x = ...` inside __init__ not lifted to PropertyNode")
def test_python_instance_property_from_init():
    pass


@pytest.mark.skip(reason="enum constants not yet parsed (enum -> ClassNode without members)")
def test_java_enum_constants():
    pass