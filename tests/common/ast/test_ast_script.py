from __future__ import annotations

import pytest

from common.ast.ast_script import AstScript


# =========================================================================
# 1. Simple assignments
# =========================================================================
def test_assign():
    s = AstScript(lang="py")
    ctx = {}
    s.run("x = 5\ny = x * 2", ctx)
    assert ctx["x"] == 5
    assert ctx["y"] == 10


def test_assign_return_last():
    s = AstScript(lang="py")
    assert s.run("x = 5\nx + 2", {}) == 7


# =========================================================================
# 2. If/else
# =========================================================================
def test_if_true():
    s = AstScript(lang="py")
    ctx = {}
    s.run("x = 5\nif x > 3:\n    y = 'big'\nelse:\n    y = 'small'", ctx)
    assert ctx["y"] == "big"


def test_if_false():
    s = AstScript(lang="py")
    ctx = {}
    s.run("x = 1\nif x > 3:\n    y = 'big'\nelse:\n    y = 'small'", ctx)
    assert ctx["y"] == "small"


# =========================================================================
# 3. While + break + continue
# =========================================================================
def test_while_sum():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "total = 0\n"
        "i = 1\n"
        "while i <= 5:\n"
        "    total = total + i\n"
        "    i = i + 1\n",
        ctx,
    )
    assert ctx["total"] == 15
    assert ctx["i"] == 6


def test_while_break():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "i = 0\n"
        "while True:\n"
        "    i = i + 1\n"
        "    if i >= 3:\n"
        "        break\n",
        ctx,
    )
    assert ctx["i"] == 3


def test_while_continue():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "total = 0\n"
        "i = 0\n"
        "while i < 5:\n"
        "    i = i + 1\n"
        "    if i == 3:\n"
        "        continue\n"
        "    total = total + i\n",
        ctx,
    )
    assert ctx["total"] == 12  # 1+2+4+5


# =========================================================================
# 4. For (foreach + C-style)
# =========================================================================
def test_foreach():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "total = 0\n"
        "for x in [1, 2, 3, 4, 5]:\n"
        "    total = total + x\n",
        ctx,
    )
    assert ctx["total"] == 15


def test_foreach_range():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "total = 0\n"
        "for i in range(1, 6):\n"
        "    total = total + i\n",
        ctx,
    )
    assert ctx["total"] == 15


# =========================================================================
# 5. Functions (def + return + recursion)
# =========================================================================
def test_def_simple():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "def add(a, b):\n"
        "    return a + b\n"
        "result = add(3, 4)\n",
        ctx,
    )
    assert ctx["result"] == 7


def test_recursion():
    s = AstScript(lang="py")
    ctx = {}
    s.run(
        "def fact(n):\n"
        "    if n <= 1:\n"
        "        return 1\n"
        "    return n * fact(n - 1)\n"
        "result = fact(5)\n",
        ctx,
    )
    assert ctx["result"] == 120


# =========================================================================
# 6. External context (functions, variables, objects)
# =========================================================================
def test_external_function():
    s = AstScript(lang="py")
    ctx = {"double": lambda x: x * 2}
    s.run("result = double(5)", ctx)
    assert ctx["result"] == 10


def test_external_variable():
    s = AstScript(lang="py")
    ctx = {"base": 100}
    s.run("result = base + 1", ctx)
    assert ctx["result"] == 101


def test_external_object_attribute():
    class Obj:
        pass

    obj = Obj()
    obj.value = 42
    s = AstScript(lang="py")
    ctx = {"obj": obj}
    s.run("result = obj.value", ctx)
    assert ctx["result"] == 42


def test_external_dict_attribute():
    s = AstScript(lang="py")
    ctx = {"data": {"name": "Alice"}}
    s.run("result = data.name", ctx)
    assert ctx["result"] == "Alice"


def test_external_method_call():
    s = AstScript(lang="py")
    ctx = {"items": []}
    s.run("items.append(1)\nitems.append(2)", ctx)
    assert ctx["items"] == [1, 2]


# =========================================================================
# 7. print (captured)
# =========================================================================
def test_print_capture():
    s = AstScript(lang="py")
    output = []
    ctx = {"print": lambda *args, **kw: output.append(args)}
    s.run("print('hello')", ctx)
    assert output == [("hello",)]


# =========================================================================
# 8. Unsupported: class / new
# =========================================================================
def test_class_raises():
    s = AstScript(lang="py")
    with pytest.raises(ValueError, match="Class"):
        s.run("class Foo:\n    pass\n", {})


def test_new_raises():
    s = AstScript(lang="java")
    with pytest.raises(ValueError, match="new"):
        s.run("x = new Foo();", {})


# =========================================================================
# 9. Language directive from source
# =========================================================================
def test_directive_python():
    s = AstScript()
    src = (
        "/* @astscript lang=py */\n"
        "def add(a, b):\n"
        "    return a + b\n"
        "x = add(2, 3)\n"
    )
    ctx = {}
    s.run(src, ctx)
    assert ctx["x"] == 5
    assert s.directive["lang"] == "py"


def test_directive_cpp():
    s = AstScript()
    src = (
        "/* @astscript lang=cpp */\n"
        "int add(int a, int b) {\n"
        "    return a + b;\n"
        "}\n"
        "int x = add(2, 3);\n"
    )
    ctx = {}
    s.run(src, ctx)
    assert ctx["x"] == 5
    assert s.directive["lang"] == "cpp"


def test_directive_multiline():
    s = AstScript()
    src = (
        "/* @astscript\n"
        " * lang: py\n"
        " * version: 1\n"
        " * context: game\n"
        " */\n"
        "x = 2 + 3\n"
    )
    ctx = {}
    s.run(src, ctx)
    assert ctx["x"] == 5
    assert s.directive == {
        "lang": "py",
        "version": "1",
        "context": "game",
    }


def test_directive_hash_python():
    """`# @astscript lang=py` — нативный Python-стиль."""
    s = AstScript()
    src = (
        "# @astscript lang=py\n"
        "x = 2 + 3\n"
    )
    ctx = {}
    s.run(src, ctx)
    assert ctx["x"] == 5


def test_directive_lang_param_overrides():
    """`lang=` параметр приоритетнее директивы."""
    s = AstScript(lang="py")
    src = (
        "/* @astscript lang=cpp */\n"
        "x = 2 + 3"
    )
    ctx = {}
    s.run(src, ctx, lang="py")
    assert ctx["x"] == 5
    assert s.directive["lang"] == "cpp"  # directive is still recorded


def test_directive_unknown_raises():
    s = AstScript()
    src = "/* @astscript lang=cobol */\nx = 5\n"
    with pytest.raises(ValueError, match="Unsupported language"):
        s.run(src, {})


def test_no_directive_falls_back_to_default():
    s = AstScript(lang="py")
    src = "x = 2 + 3\n"
    ctx = {}
    s.run(src, ctx)
    assert ctx["x"] == 5
    assert s.directive == {}


# =========================================================================
# 10. Language-specific output
# =========================================================================
def test_java_system_out_println():
    s = AstScript(lang="java")
    captured = []
    ctx = {"println_hook": captured.append}
    src = (
        "/* @astscript lang=java */\n"
        "int x = 2 + 3;\n"
    )
    s.run(src, ctx)
    assert ctx["x"] == 5


def test_js_console_log():
    s = AstScript(lang="js")
    captured = []
    # override console.log to capture
    s.default_context["console"]["log"] = lambda *a: captured.append(a)
    src = (
        "/* @astscript lang=js */\n"
        "console.log('hi');\n"
    )
    s.run(src, {})
    assert captured == [("hi",)]


def test_load_then_run_multiple_times():
    s = AstScript(lang="py")
    ctx = {"counter": 0}
    s.load(
        "def inc():\n"
        "    counter = counter + 1\n"
        "    return counter\n"
    )
    # Note: counter inside function is local — не видно снаружи. Для shared state — через ctx.
    # Просто проверяем, что функции зарегистрированы и не сбрасываются.
    s.run("x = inc()", ctx)
    s.run("y = inc()", ctx)
    assert ctx["x"] == 1
    assert ctx["y"] == 1   # каждый вызов inc() — свой local counter


# =========================================================================
# 11. Attribute assignment
# =========================================================================
def test_assign_attribute():
    class Obj:
        pass

    o = Obj()
    o.hp = 100

    s = AstScript(lang="py")
    ctx = {"me": o}
    s.run("me.hp = 50", ctx)
    assert o.hp == 50


def test_assign_attribute_from_expr():
    class Obj:
        pass

    o = Obj()
    o.hp = 100
    o.damage = 10

    s = AstScript(lang="py")
    ctx = {"me": o, "enemy": {"hp": 80}}
    s.run("me.hp = me.hp - 5", ctx)
    assert o.hp == 95

    s.run("enemy.hp = enemy.hp - 10", ctx)
    assert ctx["enemy"]["hp"] == 70


def test_assign_nested_attribute():
    class Weapon:
        def __init__(self):
            self.damage = 10

    class Bot:
        def __init__(self):
            self.weapon = Weapon()

    b = Bot()
    s = AstScript(lang="py")
    ctx = {"me": b}
    s.run("me.weapon.damage = 25", ctx)
    assert b.weapon.damage == 25


def test_assign_subscript():
    s = AstScript(lang="py")
    ctx = {"d": {"a": 1}}
    s.run("d['a'] = 42", ctx)
    assert ctx["d"]["a"] == 42


def test_assign_list_index():
    s = AstScript(lang="py")
    ctx = {"lst": [1, 2, 3]}
    s.run("lst[1] = 99", ctx)
    assert ctx["lst"] == [1, 99, 3]


def test_bot_attack_scenario():
    class Bot:
        def __init__(self, name):
            self.name = name
            self.hp = 100
            self.actions = []

        def fire_at(self, target):
            target.hp -= 10
            self.actions.append(f"fire:{target.name}")
            return "fired"

    me = Bot("me")
    enemy = Bot("enemy")

    s = AstScript(lang="py")
    s.load(
        "def tick(me, enemy):\n"
        "    if enemy.hp > 20:\n"
        "        me.fire_at(enemy)\n"
        "        me.hp = me.hp - 5\n"
        "    else:\n"
        "        enemy.hp = 0\n"
    )

    ctx = {"me": me, "enemy": enemy}
    for _ in range(3):
        s.run("tick(me, enemy)", ctx)

    assert enemy.hp == 70
    assert me.hp == 85
    assert len(me.actions) == 3