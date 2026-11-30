from __future__ import annotations

import pytest

from common.ast.ast_expression_calculator import AstExpressionCalculator


# =========================================================================
# 1. Literals & arithmetic
# =========================================================================
@pytest.mark.parametrize("src,expected", [
    ("x = 2 + 3", 5),
    ("x = 2 + 3 * 4", 14),
    ("x = (2 + 3) * 4", 20),
    ("x = 2 ** 3", 8),
    ("x = 10 % 3", 1),
    ("x = 10 / 4", 2.5),
    ("x = -5", -5),
    ("x = 2 ** 3 ** 2", 512),  # right-assoc
])
def test_arithmetic(src, expected):
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc(src, {}) == expected


# =========================================================================
# 2. Variables & assignment
# =========================================================================
def test_variable_assignment_and_read():
    calc = AstExpressionCalculator(lang="py")
    ctx = {}
    calc.calc("x = 5", ctx)
    assert ctx["x"] == 5
    assert calc.calc("y = x * 2", ctx) == 10
    assert ctx["y"] == 10


def test_external_context_variable():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"a": 7}
    assert calc.calc("b = a + 1", ctx) == 8
    assert ctx["b"] == 8


# =========================================================================
# 3. Comparisons & logic
# =========================================================================
def test_comparisons():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = 5 > 3", {}) is True
    assert calc.calc("x = 5 == 3", {}) is False


def test_logic():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = 5 > 3 and 2 < 4", {}) is True
    assert calc.calc("x = not (1 == 2)", {}) is True


# =========================================================================
# 4. Functions (builtin + external)
# =========================================================================
def test_builtin_function():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = max(1, 5, 3)", {}) == 5
    assert calc.calc("x = abs(-7)", {}) == 7


def test_external_function():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"mul": lambda a, b: a * b}
    assert calc.calc("x = mul(3, 4)", ctx) == 12


def test_method_call_on_list():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"lst": [1, 2]}
    result = calc.calc("x = lst.count(2)", ctx)
    assert result == 1


# =========================================================================
# 5. Collections
# =========================================================================
def test_list_literal():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = [1, 2, 3]", {}) == [1, 2, 3]


def test_dict_literal():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = {'a': 1, 'b': 2}", {}) == {"a": 1, "b": 2}


def test_tuple_literal():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = (1, 2, 3)", {}) == (1, 2, 3)


def test_nested_list():
    calc = AstExpressionCalculator(lang="py")
    assert calc.calc("x = [[1, 2], [3, 4]]", {}) == [[1, 2], [3, 4]]


# =========================================================================
# 6. Attribute access (a.b)
# =========================================================================
def test_attribute_access_on_dict():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"foo": {"bar": 42}}
    assert calc.calc("x = foo.bar", ctx) == 42


def test_attribute_access_on_object():
    class Obj:
        pass

    obj = Obj()
    obj.value = 99
    calc = AstExpressionCalculator(lang="py")
    ctx = {"foo": obj}
    assert calc.calc("x = foo.value", ctx) == 99


# =========================================================================
# 7. Error handling
# =========================================================================
def test_new_expression_raises():
    calc = AstExpressionCalculator(lang="java")
    with pytest.raises(ValueError, match="new"):
        calc.calc("x = new Foo()", {})


def test_unsupported_function_raises():
    calc = AstExpressionCalculator(lang="py")
    with pytest.raises(ValueError, match="not defined"):
        calc.calc("x = unknown_func(1)", {})


def test_parse_error_raises():
    calc = AstExpressionCalculator(lang="py")
    with pytest.raises(RuntimeError, match="AST parse error"):
        calc.calc("x = (1 + ", {})


def test_calc_index():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"arr": [10, 20, 30, 40, 50]}
    assert calc.calc("x = arr[0]", ctx) == 10
    assert calc.calc("x = arr[2]", ctx) == 30


def test_calc_index_var():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"arr": [10, 20, 30], "i": 1}
    assert calc.calc("x = arr[i]", ctx) == 20


def test_calc_slice():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"arr": [0, 1, 2, 3, 4, 5]}
    assert calc.calc("x = arr[1:4]", ctx) == [1, 2, 3]
    assert calc.calc("x = arr[:3]", ctx) == [0, 1, 2]
    assert calc.calc("x = arr[2:]", ctx) == [2, 3, 4, 5]
    assert calc.calc("x = arr[::2]", ctx) == [0, 2, 4]
    assert calc.calc("x = arr[1:6:2]", ctx) == [1, 3, 5]


def test_calc_dict_index():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"data": {"a": 1, "b": 2}}
    assert calc.calc("x = data['a']", ctx) == 1
    assert calc.calc("x = data['b']", ctx) == 2


def test_calc_string_slice():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"s": "hello"}
    assert calc.calc("x = s[0]", ctx) == "h"
    assert calc.calc("x = s[1:4]", ctx) == "ell"


def test_calc_nested():
    calc = AstExpressionCalculator(lang="py")
    ctx = {"matrix": [[1, 2], [3, 4]]}
    assert calc.calc("x = matrix[0][1]", ctx) == 2
    assert calc.calc("x = matrix[1][0]", ctx) == 3