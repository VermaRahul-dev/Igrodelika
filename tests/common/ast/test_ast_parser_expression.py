import pytest

from common.ast.ast_parser_expression import *
from common.ast.utils import *

AVAILABLE_LANGUAGES = ["py", "js", "cpp", "kt", "swift", "java"]


@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_universal_math_expressions_custom(lang: str):
    """
    Параметризованный тест базовой математики, скобок и унарных операций
    на чистом топ-левеле для всех языков через кастомный парсер выражений.
    """
    if lang in ("py", "kt", "swift"):
        source_code = "a = 2 + 38 * (34 - 3)\nb = -x"
    elif lang in ("js", "cpp", "java"):
        source_code = "a = 2 + 38 * (34 - 3);\nb = -x;"
    else:
        source_code = ""

    # 1. Запускаем наш кастомный парсер выражений
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_{lang}.src")
    
    # 2. Индексируем результаты присваиваний напрямую из правильной структуры StatementNode
    assignments = {}
    for node, _ in walk_ast_with_depth(module):
        if isinstance(node, StatementNode) and (node.type == "assign" or node.type == StatementType.ASSIGN):
            left_operand = node.target
            if isinstance(left_operand, VariableNode):
                # Сохраняем ссылку на сам StatementNode, так как он является корнем операции
                assignments[left_operand.name] = node

    # =========================================================================
    # 3. АВТОМАТИЧЕСКИЕ ПРОВЕРКИ СТРУКТУРЫ ВЫРАЖЕНИЙ
    # =========================================================================
    
    # -------------------------------------------------------------------------
    # Проверка математического выражения переменной 'a'
    # -------------------------------------------------------------------------
    assign_a = assignments.get("a")
    assert assign_a is not None, f"Присваивание для 'a' не найдено в AST для языка {lang}."
    
    # Левая часть — строго переменная 'a'
    assert isinstance(assign_a.target, VariableNode)
    assert assign_a.target.name == "a"
    
    # Правая часть — КОРНЕМ математики обязано быть сложение (+), лежащее в поле value
    expr_root = assign_a.value
    assert isinstance(expr_root, BinaryOpNode), f"Корень выражения должен быть BinaryOpNode в {lang}"
    assert expr_root.op == "+", f"Ожидался корневой оператор '+', получен '{expr_root.op}' в {lang}"
    
    # Левая ветка сложения — числовой литерал 2
    assert isinstance(expr_root.left, LiteralNode)
    assert expr_root.left.value == 2
    
    # Правая ветка сложения — строго операция умножения (*)
    expr_mult = expr_root.right
    assert isinstance(expr_mult, BinaryOpNode)
    assert expr_mult.op == "*"
    
    # Внутри умножения: левая ветка — числовой литерал 38
    assert isinstance(expr_mult.left, LiteralNode)
    assert expr_mult.left.value == 38
    
    # Внутри умножения: правая ветка — операция вычитания (-)
    expr_sub = expr_mult.right
    assert isinstance(expr_sub, BinaryOpNode)
    assert expr_sub.op == "-"
    
    # Проверяем листья вычитания (34 и 3)
    assert isinstance(expr_sub.left, LiteralNode) and expr_sub.left.value == 34
    assert isinstance(expr_sub.right, LiteralNode) and expr_sub.right.value == 3

    # -------------------------------------------------------------------------
    # Проверка унарной операции переменной 'b'
    # -------------------------------------------------------------------------
    assign_b = assignments.get("b")
    assert assign_b is not None, f"Присваивание для 'b' не найдено в AST для языка {lang}."
    
    assert isinstance(assign_b.target, VariableNode)
    assert assign_b.target.name == "b"
    
    # Так как за минусом идет переменная 'x' (а не константа), она остается честным UnaryOpNode
    expr_b = assign_b.value
    assert isinstance(expr_b, UnaryOpNode)
    assert expr_b.op == "-"
    assert expr_b.is_postfix is False
    
    # Внутренний операнд унарного минуса — переменная 'x'
    assert isinstance(expr_b.operand, VariableNode)
    assert expr_b.operand.name == "x"


@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_variable_declarations_with_types(lang: str):
    """
    Verifies that explicit language-specific type annotations (e.g., 'int a = 34 + b' 
    or 'a: int = 34 + b') are accurately captured as TypeNodes with pristine VariableNode layouts.
    """
    if lang in ("cpp", "java"):
        source_code = "int a = 34 + b;"
    elif lang in ("kt", "swift"):
        source_code = "var a: Int = 34 + b"
    elif lang == "js":  
        source_code = "let a: number = 34 + b;"
    elif lang == "py":
        source_code = "a: int = 34 + b"
    else:
        source_code = ""

    # 1. Парсим строку через изолированный слой выражений
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_types_{lang}.src")
    
    # Гарантируем, что парсер не сгенерировал внутренних ErrorNode
    assert not module.errors, f"Парсер упал с ошибкой на декларации типов в {lang}: {module.errors}"
    assert len(module.global_body) == 1, f"Ожидался ровно один узел в global_body для {lang}"

    node = module.global_body[0]
    
    # =========================================================================
    # 2. ПРОВЕРКА СТРУКТУРЫ СТЕЙТМЕНТА И ЦЕЛИ (LHS)
    # =========================================================================
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.ASSIGN
    
    # Цель присваивания обязана быть VariableNode
    var_target = node.target
    assert isinstance(var_target, VariableNode), f"Цель должна быть VariableNode в {lang}"
    assert var_target.name == "a", f"Имя переменной должно быть очищено до 'a', получено '{var_target.name}' в {lang}"
    
    # Проверяем извлечение аннотации типа (TypeNode)
    assert var_target.type_hint is not None, f"Аннотация типа упущена для языка {lang}"
    assert isinstance(var_target.type_hint, TypeNode)
    
    # Проверяем имя типа (приводим к нижнему регистру для кросс-языковой сверки int/Int/number)
    expected_types = {"cpp": "int", "java": "int", "py": "int", "kt": "int", "swift": "int", "js": "number"}
    assert var_target.type_hint.name.lower() == expected_types[lang], f"Ожидался тип {expected_types[lang]}, но получен {var_target.type_hint.name} в {lang}"

    # =========================================================================
    # 3. ПРОВЕРКА ПРАВОЙ ЧАСТИ МАТЕМАТИКИ (RHS)
    # =========================================================================
    # Значение инициализации должно лежать строго в поле value стейтмента верхнего уровня
    expr_value = node.value
    assert expr_value is not None
    
    # Корнем выражения обязан быть бинарный оператор сложения (+)
    assert isinstance(expr_value, BinaryOpNode)
    assert expr_value.op == "+"
    
    # Проверяем листья сложения (число 34 и переменная 'b')
    assert isinstance(expr_value.left, LiteralNode)
    assert expr_value.left.value == 34
    
    assert isinstance(expr_value.right, VariableNode)
    assert expr_value.right.name == "b"


@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_deeply_nested_expressions_and_calls(lang: str):
    """
    Verifies that deeply nested mathematical brackets, cascaded unary operators,
    and multiple function calls inside arguments are parsed with correct precedence.
    """
    # Пишем сложное выражение со множественной вложенностью скобок и вызовов
    if lang in ("py", "kt", "swift"):
        source_code = "result = -((2 + 2) * calculate_bonus(10, str_stat)) + foo(bar(1))"
    elif lang in ("js", "cpp", "java"):
        source_code = "result = -((2 + 2) * calculate_bonus(10, str_stat)) + foo(bar(1));"
    else:
        source_code = ""

    # 1. Запускаем парсер
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_nested_{lang}.src")
    
    # Проверяем отсутствие критических ошибок разбора
    assert not module.errors, f"Parser failed on nested structures in {lang}: {module.errors}"
    assert len(module.global_body) == 1

    node = module.global_body[0]
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.ASSIGN
    assert isinstance(node.target, VariableNode)
    assert node.target.name == "result"

    # =========================================================================
    # ПРОВЕРКА ИЕРАРХИИ ПРИОРИТЕТОВ (RHS)
    # =========================================================================
    # Последней операцией должно быть сложение (+) между левым глубоким блоком и foo(...)
    expr_root = node.value
    assert isinstance(expr_root, BinaryOpNode)
    assert expr_root.op == "+"

    # --- ПРОВЕРКА ПРАВОЙ ЧАСТИ: foo(bar(1)) ---
    right_call = expr_root.right
    assert isinstance(right_call, CallNode)
    assert isinstance(right_call.callee, VariableNode)
    assert right_call.callee.name == "foo"
    assert len(right_call.arguments) == 1
    
    inner_call = right_call.arguments[0]
    assert isinstance(inner_call, CallNode)
    assert isinstance(inner_call.callee, VariableNode)
    assert inner_call.callee.name == "bar"
    assert len(inner_call.arguments) == 1
    assert isinstance(inner_call.arguments[0], LiteralNode)
    assert inner_call.arguments[0].value == 1

    # --- ПРОВЕРКА ЛЕВОЙ ЧАСТИ: -((2 + 2) * calculate_bonus(...)) ---
    left_unary = expr_root.left
    assert isinstance(left_unary, UnaryOpNode)
    assert left_unary.op == "-"
    
    # Внутри унарного минуса находится умножение (*), скобки сжались легитимно
    inner_mult = left_unary.operand
    assert isinstance(inner_mult, BinaryOpNode)
    assert inner_mult.op == "*"

    # Левая ветка умножения: (2 + 2)
    left_addition = inner_mult.left
    assert isinstance(left_addition, BinaryOpNode)
    assert left_addition.op == "+"
    assert isinstance(left_addition.left, LiteralNode) and left_addition.left.value == 2
    assert isinstance(left_addition.right, LiteralNode) and left_addition.right.value == 2

    # Правая ветка умножения: calculate_bonus(10, str_stat)
    bonus_call = inner_mult.right
    assert isinstance(bonus_call, CallNode)
    assert isinstance(bonus_call.callee, VariableNode)
    assert bonus_call.callee.name == "calculate_bonus"
    assert len(bonus_call.arguments) == 2
    assert isinstance(bonus_call.arguments[0], LiteralNode) and bonus_call.arguments[0].value == 10
    assert isinstance(bonus_call.arguments[1], VariableNode) and bonus_call.arguments[1].name == "str_stat"


@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_collection_literals_and_nested_structures(lang: str):
    """
    Verifies that language-specific collection syntax (native brackets or factory calls)
    is accurately parsed and normalized into unified ListNode and DictNode layouts.
    """
    # Задаем для каждого языка синтаксически верный исходный код
    if lang == "py":
        source_code = 'data = [42, foo(x), {"status": True}]'
    elif lang == "js":
        source_code = 'let data = [42, foo(x), {"status": true}];'
    elif lang == "swift":
        source_code = 'var data = [42, foo(x), ["status": true]]'
    elif lang == "kt":
        source_code = 'val data = listOf(42, foo(x), mapOf("status" to true))'
    elif lang == "java":
        source_code = 'var data = List.of(42, foo(x), Map.of("status", true));'
    elif lang == "cpp":
        # В C++ вложенные фигурные скобки передаются внутрь make_array
        source_code = 'auto data = make_array(42, foo(x), { {"status", true} });'
    else:
        source_code = ""

    # 1. Запускаем парсер выражений
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_collections_{lang}.src")
    
    assert not module.errors, f"Парсер упал с ошибкой на коллекциях в {lang}: {module.errors}"
    assert len(module.global_body) == 1

    node = module.global_body[0]
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.ASSIGN
    assert node.target.name == "data"

    # 2. УНИФИЦИРОВАННАЯ ПРОВЕРКА AST: Независимо от языка, на выходе должен быть ListNode!
    root_list = node.value
    assert isinstance(root_list, ListNode), f"Ожидался унифицированный ListNode для языка {lang}"
    assert len(root_list.elements) == 3

    # Индекс 0: Числовой литерал 42
    assert isinstance(root_list.elements[0], LiteralNode)
    assert root_list.elements[0].value == 42

    # Индекс 1: Вызов функции foo(x)
    inner_call = root_list.elements[1]
    assert isinstance(inner_call, CallNode)
    assert inner_call.callee.name == "foo"
    assert len(inner_call.arguments) == 1
    assert inner_call.arguments[0].name == "x"

    # Индекс 2: Унифицированный DictNode, свернутый фабрикой или скобками
    inner_dict = root_list.elements[2]
    assert isinstance(inner_dict, DictNode), f"Ожидался унифицированный DictNode для языка {lang}"
    
    # ИСПРАВЛЕНИЕ: Мы передаем ровно ОДНУ пару ("status": true), поэтому длина обязана быть 1
    assert len(inner_dict.keys) == 1
    assert len(inner_dict.values) == 1
    
    # Проверяем ключ и значение словаря
    assert isinstance(inner_dict.keys[0], LiteralNode)
    assert inner_dict.keys[0].value == "status"
    
    # Теперь, когда лексер возвращает роль "literal", этот ассерт сработает идеально!
    assert isinstance(inner_dict.values[0], LiteralNode)
    assert inner_dict.values[0].value is True

@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_list_literals(lang: str):
    """
    Verifies that nested collection structures (either via brackets or factory calls)
    correctly maintain their structural nesting depth across all supported languages.
    """
    # Задаем синтаксис вложенного списка [[1, 2]] или аналогичных фабрик для каждого языка
    if lang == "py":
        source_code = 'data = [[1, 2]]'
    elif lang == "js":
        source_code = 'let data = [[1, 2]];'
    elif lang == "swift":
        source_code = 'var data = [[1, 2]]'
    elif lang == "kt":
        source_code = 'val data = listOf(listOf(1, 2))'
    elif lang == "java":
        source_code = 'var data = List.of(List.of(1, 2));'
    elif lang == "cpp":
        source_code = 'auto data = make_array(make_array(1, 2));'
    else:
        source_code = ""

    # 1. Запускаем парсер выражений
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_nested_lists_{lang}.src")
    
    assert not module.errors, f"Парсер упал на вложенных коллекциях в {lang}: {module.errors}"
    assert len(module.global_body) == 1

    node = module.global_body[0]
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.ASSIGN
    assert node.target.name == "data"

    # 2. ПРОВЕРКА ВНЕШНЕГО СПИСКА
    root_list = node.value
    assert isinstance(root_list, ListNode), f"Ожидался внешний ListNode для {lang}"
    assert len(root_list.elements) == 1  # Внутри лежит ровно один элемент (другой список)

    # 3. ПРОВЕРКА ВНУТРЕННЕГО (ВЛОЖЕННОГО) СПИСКА
    inner_list = root_list.elements[0]
    assert isinstance(inner_list, ListNode), f"Ожидался вложенный ListNode для {lang}"
    assert len(inner_list.elements) == 2  # Внутри вложенного списка лежат 2 элемента

    # Проверяем содержимое самого глубокого уровня [1, 2]
    assert isinstance(inner_list.elements[0], LiteralNode)
    assert inner_list.elements[0].value == 1
    
    assert isinstance(inner_list.elements[1], LiteralNode)
    assert inner_list.elements[1].value == 2

    # Дополнительно проверяем метаданные фабрик, чтобы Java/Kotlin/C++ сохраняли свои имена
    if lang in ("kt", "java", "cpp"):
        assert root_list.type_meta is not None
        assert inner_list.type_meta is not None

@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_universal_access_operators(lang: str):
    """
    Verifies that language-specific property, namespace, and pointer navigations
    (., ::, ->) are successfully captured as unified AccessNode layouts.
    """
    # Задаем характерные цепочки доступа для каждого языка
    if lang == "cpp":
        source_code = "player->weapon.damage = 100;"
    elif lang in ("js", "java"):
        source_code = "player.weapon.damage = 100;"
    elif lang == "py":
        source_code = "player.weapon.damage = 100"
    elif lang in ("kt", "swift"):
        source_code = "Player::max_health"  # Проверяем статический доступ / reference
    else:
        source_code = ""

    # Запускаем парсер выражений
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_access_{lang}.src")
    
    assert not module.errors, f"Парсер упал с ошибкой на операторах доступа в {lang}: {module.errors}"
    assert len(module.global_body) == 1

    node = module.global_body[0]
    assert isinstance(node, StatementNode)

    # Различаем присваивание императивного значения и атомарный доступ (EXPR)
    if lang in ("cpp", "js", "java", "py"):
        assert node.type == StatementType.ASSIGN
        root_access = node.target
        
        # Проверяем правую часть математики
        assert isinstance(node.value, LiteralNode)
        assert node.value.value == 100
        
        # Проверяем вложенность цепочки player.weapon.damage или player->weapon.damage
        # Верхний узел — свойство '.damage'
        assert isinstance(root_access, AccessNode)
        assert root_access.property == "damage"
        
        # Под ним лежит узел '.weapon' или '->weapon'
        mid_access = root_access.object
        assert isinstance(mid_access, AccessNode)
        assert mid_access.property == "weapon"
        
        # В самом основании лежит переменная 'player'
        base_var = mid_access.object
        assert isinstance(base_var, VariableNode)
        assert base_var.name == "player"

    elif lang in ("kt", "swift"):
        assert node.type == StatementType.EXPR
        root_access = node.value
        
        # Проверяем статический доступ Player::max_health
        assert isinstance(root_access, AccessNode)
        assert root_access.property == "max_health"
        assert isinstance(root_access.object, VariableNode)
        assert root_access.object.name == "Player"



@pytest.mark.parametrize("lang", AVAILABLE_LANGUAGES)
def test_universal_range_expressions(lang: str):
    """
    Verifies that language-specific range syntaxes (native infix operators like '..' 
    or API factory calls like 'IntStream.range') are accurately captured and 
    normalized into a unified RangeNode structure.
    """
    # Задаем характерные конструкции диапазонов для каждого поддерживаемого языка
    if lang == "kt":
        source_code = "val bounds = 1..10;"
    elif lang == "java":
        source_code = "var bounds = IntStream.range(1, 10);"
    else:
        # Для языков, где ренджи пока не внедрены, пропускаем проверку содержательной части
        source_code = ""

    if not source_code:
        return

    # 1. Запускаем парсер выражений
    parser = AstParserExpression(lang=lang)
    module: ModuleNode = parser.parse(source_code, file_path=f"test_range_{lang}.src")
    
    assert not module.errors, f"Парсер упал с ошибкой на диапазонах в {lang}: {module.errors}"
    assert len(module.global_body) == 1

    node = module.global_body[0]
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.ASSIGN
    assert node.target.name == "bounds"

    # 2. УНИФИЦИРОВАННАЯ ПРОВЕРКА AST: На выходе обязан быть RangeNode независимо от синтаксиса!
    range_node = node.value
    assert isinstance(range_node, RangeNode), f"Ожидался унифицированный RangeNode для языка {lang}"
    assert range_node.operator == ".."

    # Проверяем левую (начальную) границу диапазона
    assert isinstance(range_node.left, LiteralNode)
    assert range_node.left.value == 1

    # Проверяем правую (конечную) границу диапазона
    assert isinstance(range_node.right, LiteralNode)
    assert range_node.right.value == 10


def test_kotlin_range_precedence():
    """
    Ensures that mathematical operations fold tighter than the range operator.
    Expression '1 + 2..5 * 2' must evaluate to RangeNode(BinaryOp(1+2), BinaryOp(5*2)).
    """
    parser = AstParserExpression(lang="kt")
    module = parser.parse("val r = 1 + 2..5 * 2", file_path="test_prec.src")
    
    assert not module.errors
    node = module.global_body[0]
    range_node = node.value
    
    assert isinstance(range_node, RangeNode)
    
    # Левая часть должна быть операцией сложения (1 + 2)
    assert isinstance(range_node.left, BinaryOpNode)
    assert range_node.left.op == "+"
    
    # Правая часть должна быть операцией умножения (5 * 2)
    assert isinstance(range_node.right, BinaryOpNode)
    assert range_node.right.op == "*"


def test_python_range_transformation():
    """
    Verifies that Python's range() function call is correctly morphed 
    into the unified AST RangeNode structure.
    """
    parser = AstParserExpression(lang="py")
    module = parser.parse("bounds = range(1, 10)", file_path="test_py_range.src")
    
    assert not module.errors
    node = module.global_body[0]
    
    assert isinstance(node, StatementNode)
    assert node.type == StatementType.ASSIGN
    
    # На выходе фабрики должен быть чистый RangeNode!
    range_node = node.value
    assert isinstance(range_node, RangeNode)
    assert range_node.left.value == 1
    assert range_node.right.value == 10


@pytest.mark.parametrize("lang", ["py", "cpp"])
def test_word_operators_or_and(lang: str):
    """or / and работают в Python и C++ (ISO alternative tokens)."""
    src = "res = a or b and c"
    parser = AstParserExpression(lang=lang)
    module = parser.parse(src, file_path=f"test_or_and_{lang}.src")

    assert not module.errors, module.errors
    node = module.global_body[0]
    assert isinstance(node, StatementNode) and node.type == StatementType.ASSIGN

    # and приоритетнее or: a or (b and c)
    root = node.value
    assert isinstance(root, BinaryOpNode) and root.op == "or"
    assert isinstance(root.right, BinaryOpNode) and root.right.op == "and"
    assert isinstance(root.right.left, VariableNode) and root.right.left.name == "b"
    assert isinstance(root.right.right, VariableNode) and root.right.right.name == "c"


@pytest.mark.parametrize("lang", ["py", "cpp"])
def test_word_operator_not_binds_below_comparison(lang: str):
    """not a == b  ->  not (a == b), а не (not a) == b."""
    parser = AstParserExpression(lang=lang)
    module = parser.parse("x = not a == b", file_path=f"test_not_cmp_{lang}.src")

    assert not module.errors, module.errors
    root = module.global_body[0].value
    assert isinstance(root, UnaryOpNode) and root.op == "not"
    # операнд — сравнение, а не переменная
    assert isinstance(root.operand, BinaryOpNode)
    assert root.operand.op == "=="


@pytest.mark.parametrize("lang", ["java", "js", "kt", "swift"])
def test_word_operators_disabled(lang: str):
    """
    В Java / JS / Kotlin / Swift 'or'/'and'/'not' — не операторы.
    Парсер не должен собирать из них BinaryOpNode.
    """
    parser = AstParserExpression(lang=lang)
    # Тут 'or' — обычный identifier; выражение должно либо упасть,
    # либо вернуть не-BinaryOp. Главное — не BinaryOpNode(op='or').
    module = parser.parse("x = a or b", file_path=f"test_or_disabled_{lang}.src")

    for node, _ in walk_ast_with_depth(module):
        if isinstance(node, BinaryOpNode):
            assert node.op != "or", f"'or' не должен быть оператором в {lang}"
            assert node.op != "and", f"'and' не должен быть оператором в {lang}"


def _parse_expr(src: str, lang: str):
    parser = AstParserExpression(lang=lang)
    module = parser.parse(src, file_path="")
    assert not module.errors, module.errors
    assert len(module.global_body) == 1
    return module.global_body[0]


def test_java_new_simple():
    src = "x = new Foo();"
    node = _parse_expr(src, "java")
    # node = StatementNode(ASSIGN, target=VariableNode("x"), value=NewNode(...))
    assert node.value is not None
    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "Foo"
    assert node.value.arguments == []


def _parse_expr(src: str, lang: str):
    parser = AstParserExpression(lang=lang)
    module = parser.parse(src, file_path="")
    assert not module.errors, module.errors
    assert len(module.global_body) == 1
    return module.global_body[0]


# --- Basic `new X()` -----------------------------------------------------
def test_java_new_simple():
    src = "x = new Foo();"
    node = _parse_expr(src, "java")
    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "Foo"
    assert node.value.arguments == []


def test_java_new_with_args():
    src = "x = new Foo(1, 2);"
    node = _parse_expr(src, "java")
    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "Foo"
    assert len(node.value.arguments) == 2
    assert isinstance(node.value.arguments[0], LiteralNode)
    assert node.value.arguments[0].value == 1


def test_js_new_expression():
    src = "x = new Foo(1);"
    node = _parse_expr(src, "js")
    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "Foo"


def test_cpp_new_expression():
    src = "x = new Foo(1);"
    node = _parse_expr(src, "cpp")
    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "Foo"


# --- Generic `new X<T>()` -----------------------------------------------
def test_java_new_single_generic():
    src = "x = new ArrayList<String>();"
    node = _parse_expr(src, "java")

    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "ArrayList"
    assert len(node.value.type_ref.arguments) == 1
    assert node.value.type_ref.arguments[0].name == "String"
    assert node.value.arguments == []


def test_java_new_multiple_generics():
    src = "x = new HashMap<String, Integer>();"
    node = _parse_expr(src, "java")

    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "HashMap"
    assert len(node.value.type_ref.arguments) == 2
    names = [a.name for a in node.value.type_ref.arguments]
    assert names == ["String", "Integer"]


def test_java_new_generic_with_args():
    src = "x = new ArrayList<String>(10);"
    node = _parse_expr(src, "java")

    assert isinstance(node.value, NewNode)
    assert node.value.type_ref.name == "ArrayList"
    assert len(node.value.type_ref.arguments) == 1
    assert node.value.type_ref.arguments[0].name == "String"
    assert len(node.value.arguments) == 1
    assert isinstance(node.value.arguments[0], LiteralNode)
    assert node.value.arguments[0].value == 10


def test_java_new_nested_generic_unsupported():
    """
    Nested generic args (`<Map<K, List<V>>>`) — not yet supported.
    The parser should not crash; either NewNode with partial args or ErrorNode.
    """
    src = "x = new Foo<Bar<Baz>>();"
    parser = AstParserExpression(lang="java")
    module = parser.parse(src, file_path="")
    # Just check it doesn't crash
    assert isinstance(module, type(module))


# --- Kotlin/Swift/Python: no `new` --------------------------------------
def test_kt_new_is_not_special():
    """Kotlin has no `new` — the identifier `new` should not produce NewNode."""
    parser = AstParserExpression(lang="kt")
    module = parser.parse("x = new Foo()", file_path="")
    # No crash; NewNode should NOT be produced
    for node in module.global_body:
        if isinstance(node, StatementNode) and node.value is not None:
            assert not isinstance(node.value, NewNode)


def test_py_new_is_not_special():
    parser = AstParserExpression(lang="py")
    module = parser.parse("x = new Foo()", file_path="")
    for node in module.global_body:
        if isinstance(node, StatementNode) and node.value is not None:
            assert not isinstance(node.value, NewNode)


def test_subscript_index_literal():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[0]", "")
    assert not m.errors
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert isinstance(node.index, LiteralNode)
    assert node.index.value == 0


def test_subscript_index_var():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[i]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert isinstance(node.index, VariableNode)
    assert node.index.name == "i"


def test_subscript_slice_full():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[1:5]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert node.slice_start.value == 1
    assert node.slice_stop.value == 5
    assert node.slice_step is None


def test_subscript_slice_start_only():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[2:]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert node.slice_start.value == 2
    assert node.slice_stop is None


def test_subscript_slice_stop_only():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[:3]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert node.slice_start is None
    assert node.slice_stop.value == 3


def test_subscript_slice_step():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[::2]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert node.slice_start is None
    assert node.slice_stop is None
    assert node.slice_step.value == 2


def test_subscript_slice_all():
    p = AstParserExpression(lang="py")
    m = p.parse("x = arr[1:10:2]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)
    assert node.slice_start.value == 1
    assert node.slice_stop.value == 10
    assert node.slice_step.value == 2


def test_subscript_nested():
    p = AstParserExpression(lang="py")
    m = p.parse("x = matrix[0][1]", "")
    node = m.global_body[0].value
    assert isinstance(node, SubscriptNode)            # outer
    assert isinstance(node.value, SubscriptNode)      # inner
    assert node.value.index.value == 0
    assert node.index.value == 1