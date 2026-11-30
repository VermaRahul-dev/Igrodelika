from __future__ import annotations

import pytest

from common.codegen import (
    AstTranslator,
    CodegenBase,
    CodegenPython,
    get_codegen,
    list_codegens,
    register_codegen,
)


# =========================================================================
# Helpers
# =========================================================================
def _translate_py(src: str, target: str = "py", mapping=None) -> str:
    translator = AstTranslator(source_lang="py", target_lang=target, import_mapping=mapping)
    return translator.translate(src)


# =========================================================================
# 1. Python → Python round-trip (basic)
# =========================================================================
def test_roundtrip_simple_class():
    src = (
        "class Point:\n"
        "    def __init__(self, x, y):\n"
        "        self.x = x\n"
        "        self.y = y\n"
        "\n"
        "    def dist(self):\n"
        "        return (self.x * self.x + self.y * self.y) ** 0.5\n"
    )
    out = _translate_py(src)

    assert "class Point:" in out
    assert "def __init__(self, x, y):" in out
    assert "self.x = x" in out
    assert "self.y = y" in out
    assert "def dist(self):" in out
    assert "return" in out


def test_roundtrip_top_level_function():
    src = (
        "def add(a, b):\n"
        "    return a + b\n"
    )
    out = _translate_py(src)

    assert "def add(a, b):" in out
    assert "return" in out
    assert "+" in out


def test_roundtrip_property():
    src = (
        "class Foo:\n"
        "    x: int = 10\n"
    )
    out = _translate_py(src)

    assert "class Foo:" in out
    assert "x" in out
    assert "10" in out


# =========================================================================
# 2. Kotlin → Python (simple class, no generics)
# =========================================================================
def test_kt_to_py_simple_class():
    src_kt = (
        "class Point {\n"
        "    val x: Int = 0\n"
        "    val y: Int = 0\n"
        "    fun dist(): Double {\n"
        "        return (x * x + y * y) ** 0.5\n"
        "    }\n"
        "}\n"
    )
    translator = AstTranslator(source_lang="kt", target_lang="py")
    out = translator.translate(src_kt)

    assert "class Point:" in out
    assert "def dist" in out
    assert "return" in out


# =========================================================================
# 3. Enum → Python Enum
# =========================================================================
def test_enum_to_py():
    src_cpp = "enum Color { RED, GREEN, BLUE };"
    translator = AstTranslator(source_lang="cpp", target_lang="py")
    out = translator.translate(src_cpp)

    assert "from enum import Enum" in out
    assert "class Color(Enum):" in out
    assert "RED = 0" in out
    assert "GREEN = 1" in out
    assert "BLUE = 2" in out


def test_enum_with_values_to_py():
    src_cpp = "enum State { IDLE = 10, RUNNING = 20 };"
    translator = AstTranslator(source_lang="cpp", target_lang="py")
    out = translator.translate(src_cpp)

    assert "from enum import Enum" in out
    assert "class State(Enum):" in out
    assert "IDLE = 10" in out
    assert "RUNNING = 20" in out


# =========================================================================
# 4. Statements → Python
# =========================================================================
def test_if_else_to_py():
    src = (
        "def check(x):\n"
        "    if x > 0:\n"
        "        return 'positive'\n"
        "    else:\n"
        "        return 'non-positive'\n"
    )
    out = _translate_py(src)

    assert "if" in out
    assert "else:" in out
    assert "return" in out


def test_while_to_py():
    src = (
        "def countdown(n):\n"
        "    while n > 0:\n"
        "        n = n - 1\n"
        "    return n\n"
    )
    out = _translate_py(src)

    assert "while" in out
    assert "n" in out


def test_for_foreach_to_py():
    src = (
        "def total(items):\n"
        "    result = 0\n"
        "    for x in items:\n"
        "        result = result + x\n"
        "    return result\n"
    )
    out = _translate_py(src)

    assert "for x in items:" in out
    assert "return" in out


def test_break_continue_pass_to_py():
    src = (
        "def loop(n):\n"
        "    while n > 0:\n"
        "        if n == 5:\n"
        "            break\n"
        "        if n == 3:\n"
        "            continue\n"
        "        n = n - 1\n"
    )
    out = _translate_py(src)

    assert "break" in out
    assert "continue" in out


# =========================================================================
# 5. Expressions → Python
# =========================================================================
def test_literals_to_py():
    src = (
        "x = 42\n"
        "y = 3.14\n"
        "z = 'hello'\n"
        "flag = True\n"
        "nothing = None\n"
    )
    out = _translate_py(src)

    assert "42" in out
    assert "3.14" in out
    assert "hello" in out
    assert "True" in out
    assert "None" in out


def test_binary_to_py():
    src = "x = 1 + 2 * 3 - 4"
    out = _translate_py(src)

    for op in ("+", "*", "-"):
        assert op in out


def test_call_and_access_to_py():
    src = (
        "def test():\n"
        "    obj.method(1, 2)\n"
        "    return obj.field\n"
    )
    out = _translate_py(src)

    assert "obj.method(1, 2)" in out
    assert "obj.field" in out


def test_subscript_to_py():
    src = (
        "def test(arr):\n"
        "    a = arr[0]\n"
        "    b = arr[1:3]\n"
        "    return a + b[0]\n"
    )
    out = _translate_py(src)

    assert "arr[0]" in out
    assert "arr[1:3]" in out


def test_list_dict_to_py():
    src = (
        "xs = [1, 2, 3]\n"
        "d = {'a': 1, 'b': 2}\n"
    )
    out = _translate_py(src)

    assert "[1, 2, 3]" in out
    assert "'a': 1" in out or '"a": 1' in out


# =========================================================================
# 6. import_mapping
# =========================================================================
def test_import_mapping_replaces_call():
    src = (
        "def test():\n"
        "    Button(text='OK')\n"
    )
    mapping = {"Button": "android.widget.Button"}
    out = _translate_py(src, mapping=mapping)

    assert "android.widget.Button(text='OK')" in out
    assert "# <unmapped:" not in out


def test_import_mapping_prefix():
    src = (
        "def test():\n"
        "    kivy.uix.button.Button(text='OK')\n"
    )
    mapping = {"kivy.uix": "android.widget"}
    out = _translate_py(src, mapping=mapping)

    assert "android.widget.button.Button(text='OK')" in out


def test_import_mapping_unmapped_commented():
    src = (
        "def test():\n"
        "    Unknown(text='x')\n"
    )
    mapping = {"Button": "android.widget.Button"}
    out = _translate_py(src, mapping=mapping)

    assert "# <unmapped: Unknown>" in out


# =========================================================================
# 7. AstTranslator integration
# =========================================================================
def test_translator_py_to_py():
    src = "class Foo:\n    x = 10\n"
    out = _translate_py(src)
    assert "class Foo:" in out
    assert "x" in out


def test_translator_translate_file(tmp_path):
    src_file = tmp_path / "example.py"
    src_file.write_text("class Foo:\n    x = 10\n", encoding="utf-8")

    translator = AstTranslator(source_lang="py", target_lang="py")
    out = translator.translate_file(str(src_file))

    assert "class Foo:" in out


# =========================================================================
# 8. Registry
# =========================================================================
def test_list_codegens_contains_py():
    langs = list_codegens()
    assert "py" in langs


def test_get_codegen_py():
    cls = get_codegen("py")
    assert cls is CodegenPython


def test_get_codegen_unknown_raises():
    with pytest.raises(ValueError, match="No codegen registered"):
        get_codegen("cobol")


def test_register_custom_codegen():
    class CodegenDummy(CodegenBase):
        language = "dummy"

        def generate(self) -> str:
            return "// dummy\n"

    register_codegen("dummy", CodegenDummy)
    assert get_codegen("dummy") is CodegenDummy