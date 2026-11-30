from __future__ import annotations

from common.codegen import AstTranslator, CodegenKotlin, get_codegen, list_codegens


def _translate(src: str, source: str = "py") -> str:
    t = AstTranslator(source_lang=source, target_lang="kt")
    return t.translate(src)


# =========================================================================
# 1. Python → Kotlin (simple class)
# =========================================================================
def test_py_class_to_kt_expression_body():
    """Python class with single-return method → Kotlin expression body `= expr`."""
    src = (
        "class Point:\n"
        "    x: int = 0\n"
        "    y: int = 0\n"
        "    def dist(self):\n"
        "        return (self.x * self.x + self.y * self.y) ** 0.5\n"
    )
    out = _translate(src)

    assert "class Point {" in out
    assert "val x: int = 0" in out
    assert "val y: int = 0" in out

    # Kotlin: implicit `this`, so no `self` in signature
    assert "fun dist()" in out
    assert "fun dist(self)" not in out

    # Kotlin: expression body preferred for single-return body
    assert "fun dist() =" in out
    assert "return" not in out

    # `self.x` / `self.y` collapsed to `x` / `y`
    assert "self." not in out


def test_py_class_to_kt_block_body():
    """Python class with multi-statement method → Kotlin block body with `return`."""
    src = (
        "class Point:\n"
        "    x: int = 0\n"
        "    y: int = 0\n"
        "    def dist(self):\n"
        "        a = self.x * self.x\n"
        "        b = self.y * self.y\n"
        "        return (a + b) ** 0.5\n"
    )
    out = _translate(src)

    assert "class Point {" in out
    assert "val x: int = 0" in out
    assert "val y: int = 0" in out

    # Kotlin: implicit `this`, so no `self` in signature
    assert "fun dist()" in out
    assert "fun dist(self)" not in out

    # Kotlin: multi-statement method → block body with `return`
    assert "fun dist() {" in out
    assert "return" in out

    # `self.x` / `self.y` collapsed to `x` / `y`
    assert "self." not in out


def test_py_top_level_function_to_kt():
    src = (
        "def add(a, b):\n"
        "    return a + b\n"
    )
    out = _translate(src)

    assert "fun add(a, b)" in out
    assert "return" in out or "=" in out   # expression body allowed


def test_py_mutable_property_to_kt():
    src = (
        "class Foo:\n"
        "    x: int = 0\n"
    )
    # In Python parser: `x: int = 0` — is_mutable=True by default
    out = _translate(src)
    assert "var x: int = 0" in out or "val x: int = 0" in out


def test_py_staticmethod_to_kt():
    src = (
        "class Foo:\n"
        "    @staticmethod\n"
        "    def helper():\n"
        "        pass\n"
    )
    out = _translate(src)
    assert "// @staticmethod" in out
    assert "fun helper()" in out


# =========================================================================
# 2. Python → Kotlin statements
# =========================================================================
def test_py_if_else_to_kt():
    src = (
        "def check(x):\n"
        "    if x > 0:\n"
        "        return 1\n"
        "    else:\n"
        "        return 0\n"
    )
    out = _translate(src)

    assert "if (" in out
    assert "else {" in out
    assert "return" in out


def test_py_while_to_kt():
    src = (
        "def countdown(n):\n"
        "    while n > 0:\n"
        "        n = n - 1\n"
        "    return n\n"
    )
    out = _translate(src)
    assert "while (" in out
    assert "}" in out


def test_py_foreach_to_kt():
    src = (
        "def total(items):\n"
        "    result = 0\n"
        "    for x in items:\n"
        "        result = result + x\n"
        "    return result\n"
    )
    out = _translate(src)
    assert "for (x in items) {" in out


def test_py_expression_body_collapse():
    src = (
        "def double(x):\n"
        "    return x * 2\n"
    )
    out = _translate(src)
    # Kotlin allows `fun double(x) = x * 2`
    assert "fun double(x)" in out
    assert "=" in out or "return" in out


# =========================================================================
# 3. Python → Kotlin expressions
# =========================================================================
def test_py_call_to_kt():
    src = (
        "def test():\n"
        "    print('hello')\n"
    )
    out = _translate(src)
    assert 'print("hello")' in out


def test_py_literal_bool_none_to_kt():
    src = (
        "x = True\n"
        "y = False\n"
        "z = None\n"
    )
    out = _translate(src)
    assert "true" in out
    assert "false" in out
    assert "null" in out


# =========================================================================
# 4. Registry
# =========================================================================
def test_list_codegens_contains_kt():
    assert "kt" in list_codegens()


def test_get_codegen_kt():
    assert get_codegen("kt") is CodegenKotlin


def test_cpp_access_blocks_to_kt():
    """C++ `public:` / `private:` blocks → Kotlin access on members."""
    src_cpp = """
class Point {
public:
    int x = 0;
    int y = 0;
private:
    int secret = 42;
};
"""
    t = AstTranslator("cpp", "kt")
    out = t.translate(src_cpp)

    assert "class Point {" in out
    assert "val x: int = 0" in out        # public — no prefix
    assert "val y: int = 0" in out
    assert "private val secret: int = 42" in out


def test_cpp_access_blocks_no_errors():
    """`public:` / `private:` must NOT produce ErrorNode in ClassNode.body."""
    from common.ast.ast_parser import AstParser
    from common.ast.types import ErrorNode

    src_cpp = """
class Point {
public:
    int x = 0;
private:
    int secret = 42;
};
"""
    m = AstParser(lang="cpp").parse(src_cpp)
    cls = m.global_body[0]
    errors = [n for n in cls.body if isinstance(n, ErrorNode)]
    assert errors == []


def test_cpp_private_method_to_kt():
    """C++ `private:` method → Kotlin `private fun`."""
    src_cpp = """
class Foo {
private:
    int hidden() { return 0; }
};
"""
    t = AstTranslator("cpp", "kt")
    out = t.translate(src_cpp)

    assert "class Foo {" in out
    assert "private fun hidden()" in out