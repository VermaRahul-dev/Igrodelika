Скорее всего, дело не в «одном символе», а в **комбинации**:

1. **Тройные обратные кавычки** (```` ``` ````) внутри **markdown-кода**, которые сами находятся **внутри** блока ` ```markdown ... ``` ` — браузер/редактор **закрывает внешний блок** на первой же тройной кавычке внутри. Отсюда «разрыв».
2. **Двойные обратные кавычки** для inline-кода — реже, но тоже путают.
3. **`#` в начале строки** внутри кода — трактуется как заголовок, если внешний блок уже «сломался».

**Решение** — **убрать внешний обёртывающий ` ```markdown ... ``` `**. **Просто** **текст** **markdown**, **без** **обёртки** — **копируйте** **и** **сохраняйте** **как** `.md`. **Внутренние** **блоки** **кода** **с** **одинарными** **тройными** **кавычками** **будут** **работать** **как** **надо**.

---

Ниже — **без** **внешней** **обёртки**. **Копируйте** **от** **первой** **строки** **до** **последней** **и** **сохраняйте** **как** `docs/CODEGEN_STATE.md`.

---

# Igrodelika AST Parser — Codegen State

> Снимок состояния после интеграции `CodegenKotlin` + `AccessLevel` + `first_param_is_this`.
> Парсер (`common/ast`) и генератор (`common/codegen`) — рабочие, тесты зелёные.

---

## 1. Архитектура (MRO)

### Парсер — `common/ast/`

```
AstParserA                          # parse(), _parse_next_node, сканеры, _resolve_callee_name,
  │                                 # _unwrap_expr, _find_*, _parse_generic_args_simple
  └── AstParserExpression           # Pratt, литералы, коллекции, subscript/slices, new,
        │                           # _parse_variable, _parse_comment, _parse_new_expression,
        │                           # _parse_subscript_expression, _parse_parenthesis_or_tuple
        └── AstParserWorkflow       # if/while/for/do-while/extension, блоки {} и indentation,
              │                     # _parse_workflow_body, _parse_return_statement,
              │                     # _parse_raise_statement, _parse_do_while,
              │                     # _parse_extension_decl, _parse_statement_stream,
              │                     # _parse_fallback_variable_or_expr
              └── AstParserFunc     # _parse_method*, _parse_vararg_modifier
                    └── AstParserGenerics    # _parse_generic_declaration, _parse_extensions
                          └── AstParserClass # _parse_class, _parse_enum,
                                │            # _parse_class_body_braced/_python,
                                │            # _parse_declaration_with_annotations,
                                │            # _parse_class_inheritance, _variable_to_property
                                └── AstParser  # точка входа (pass-through)
```

### Codegen — `common/codegen/`

```
CodegenBase                          # диспетчеры _gen_top_level / _gen_statement / _gen_expr,
  │                                  # hooks _gen_assign / _gen_return / _gen_if / ...,
  │                                  # helpers _gen_params, _gen_binary_expr, _gen_literal,
  │                                  # _gen_block, _map_import, _resolve_callee_name,
  │                                  # флаги: class_keyword, method_keyword, has_semicolons,
  │                                  # has_braces, uses_indentation, bool_true, bool_false,
  │                                  # none_keyword, string_style
  ├── CodegenPython                  # Python (MVP)
  └── CodegenKotlin                  # Kotlin (MVP)
```

### Registry / Translator

- `common/codegen/registry.py` — `register_codegen`, `get_codegen`, `list_codegens`.
- `common/codegen/translator.py` — `AstTranslator(source_lang, target_lang, import_mapping)`.
  - `.translate(source)` — string → string.
  - `.translate_file(path)` — file → string.

---

## 2. Парсер (`common/ast`) — что готово

### Языки
`py`, `kt`, `js`, `cpp`, `java`, `swift` (через `BaseHelper` + наследники).

### Классы (`_parse_class`)
- имя;
- generics (`<T>`, `<T : Bound>`, `T extends Bound`);
- inheritance: `extends A implements B, C` (Java), `: A, B` (C++/Kt/Swift), `(A, B)` (Py), `extends A` (JS);
- body (`ClassNode.body: List[ASTNode]`) — методы, свойства, nested classes, enum, комментарии;
- specifiers (`data`, `public`, `abstract`, `open`, `final`, …);
- access (см. ниже).

### Методы (`_parse_method*`)
- prefix: keyword (`def`/`fun`/`func`/`function`) или C-style (`public static int foo`);
- params:
  - C-style `int x`, postfix `x: Int`;
  - defaults `x = 5`, `x: Int = 5`, `int x = 5`;
  - vararg `*args`, `vararg x: T`, `T... x`;
  - kwarg `**kwargs`;
- suffix: `-> T`, `: T`;
- body: `{}` / indentation / expression body `fun f() = expr`;
- `first_param_is_this: bool` — выставляется парсером:
  - Python (`has_indentation`): `self`/`cls` первый параметр, метод не static/classmethod → `True`;
  - Kt/Java/C++/Swift: instance-метод (не static, не class-level, не global) → `True`;
- `access: Optional[AccessLevel]` — явный модификатор с члена.

### Workflow (`_parse_workflow*`)
- `if/else/else if`, `while`, `do-while`, `for` (C-style + foreach), `break/continue/pass`, `return`, `raise/throw`;
- `extension` (Swift) — `WorkflowType.EXTENSION` → `_parse_extension_decl`;
- C-style `for (init; cond; step)`, comma-separated init/step;
- fallback C-style → foreach, если нет `;`;
- тело: `{}` или indentation (через `measure_indent`, без `INDENT`/`DEDENT`);
- inline body, empty body `;`.

### Выражения (`_parse_pratt`)
- литералы: `int`, `float`, sci-нотация, `str`, `True/False/None`;
- коллекции: `ListNode`, `DictNode`, `TupleNode`, `RangeNode`;
- `f(a, b)`, `a.b`, `a->b`, `a::b`;
- subscript `a[0]`, slices `a[1:5]`, `a[:5]`, `a[2:]`, `a[::2]`, `a[1:10:2]`, `a[0][1]`;
- `new X(...)` → `NewNode`, generic args через `_parse_generic_args_simple`;
- unary/binary/ternary, word operators `and/or/not` (для py/cpp; отключены в java/js/kt/swift);
- postfix `++/--`;
- присваивания `=`/`:=` → `StatementNode(ASSIGN)` (плюс `_transform_infix_node`);
- `stop_at` для жёсткой границы выражения.

### Enum (`_parse_enum`)
- C++ `enum [class] Color { ... }`, Java, Kt `enum class`, Swift `enum { case ... }`, TS;
- `EnumNode(name, members, base_types)`;
- Swift `case` — через `enum_case_keyword = "case"` в `SwiftHelper`.

### Аннотации
- `@A`, `@A(args)`, `@A.b.c`;
- `@property` / `@x.setter` (Py) → `PropertyNode.getter_method` / `setter_method`;
- `@classmethod` / `@staticmethod` (Py) → `is_class_level` / `is_static`;
- `@dataclass` (Py) → `is_value_type`, `@dataclass(frozen=True)` → `is_frozen`.

### Value-type
- C++ `struct`, Kt `data class`, Py `@dataclass` → `ClassNode.is_value_type = True`;
- Py `@dataclass(frozen=True)` → `is_frozen = True`.

### Access modifiers (`AccessLevel`)
- Значения: `PUBLIC`, `PROTECTED`, `PRIVATE`, `PACKAGE`, `INTERNAL`, `FILE`, `OPEN`.
- `AccessSpecifierNode(access: AccessLevel)` — C++ блоки `public:`, `private:`, `protected:` в `ClassNode.body`.
- `PropertyNode.access`, `MethodNode.access` — явный модификатор на члене (Java/Kt/Swift/JS) или унаследованный из `current_access` (C++).
- `_parse_method_prefix` выставляет `access` из `modifiers` (`public/private/protected/internal/open/fileprivate`).
- `_parse_class_body_braced` создаёт `AccessSpecifierNode`, отслеживает `current_access`, применяет к членам, у которых `access is None`.

### Хелперы (`common/ast/helpers/`)
- `BaseHelper` — generic C-like baseline.
- `PYHelper`, `KTHelper`, `JSHelper`, `CPPHelper`, `JAVAHelper`, `SwiftHelper`.

Ключевые флаги:
- `has_indentation`, `has_code_block_braces`, `requires_parenthesized_condition`;
- `supports_traditional_c_for`, `supports_type_constructors`, `supports_expression_body`,
  `supports_new_operator`, `supports_python_class_body`;
- `brackets_are_dicts`, `dict_uses_pair_braces`, `type_first_params`,
  `return_type_separators`, `foreach_collection_boundary`,
  `allows_incomplete_block`, `condition_boundary_char`;
- `enum_keywords`, `enum_case_keyword`;
- `uses_implicit_self_as_first_param`, `implicit_self_names`;
- `access_operators`, `precedence_table`, `infix_operators`,
  `word_infix_operators`, `word_prefix_operators`, `right_associative_operators`,
  `two_char_operators`, `three_char_operators`.

Post-processing hooks:
- `transform_method_node(method) -> method`;
- `transform_class_node(cls) -> cls`;
- `transform_property_node(prop) -> prop`;
- `postprocess_class_body(body) -> body` — например, `@property` linking в Python.

---

## 3. Codegen — что готово

### `CodegenBase` — общий каркас
- `_gen_top_level(node)` — диспетчер (class/method/enum/comment/statement);
- `_gen_statement(node)` — диспетчер statement;
- `_gen_expr(node)` — диспетчер выражений;
- hooks: `_gen_assign`, `_gen_return`, `_gen_break`, `_gen_continue`, `_gen_pass`, `_gen_raise`,
  `_gen_if`, `_gen_while`, `_gen_for_c_style`, `_gen_foreach`, `_gen_do_while`,
  `_gen_call`, `_gen_subscript`, `_gen_range`,
  `_gen_class`, `_gen_method`, `_gen_property`, `_gen_enum`, `_gen_comment`;
- helpers: `_gen_literal`, `_gen_params`, `_gen_param` (abstract), `_gen_binary_expr`,
  `_gen_annotation`, `_gen_block`, `_map_import`, `_resolve_callee_name`;
- флаги класса: `language`, `class_keyword`, `method_keyword`, `has_semicolons`, `has_braces`,
  `uses_indentation`, `bool_true`, `bool_false`, `none_keyword`, `string_style`.

### `CodegenPython` (MVP)
- класс (без generic — комментарий, base_types через `(A, B)`);
- методы (params, return type, `@staticmethod`/`@classmethod`, body);
- свойства (`x: int = 10`);
- enum → `from enum import Enum` + `class X(Enum)`;
- аннотации `@A(args)`;
- statements: ASSIGN, EXPR, RETURN, BREAK, CONTINUE, PASS, RAISE, IF/ELSE,
  WHILE, FOREACH, DO_WHILE (через `while True`), FOR (C-style — комментарий);
- expressions: литералы, variables, binary/unary/ternary, calls, access,
  subscript, list/tuple/dict/range, new → конструктор;
- `_gen_call` — kwargs `name=value` без пробелов;
- `first_param_is_this` — добавляет `self` первым параметром для instance-методов
  из не-Python источника (TODO — сейчас не активно).

### `CodegenKotlin` (MVP)
- класс (`class`, braces, inheritance через `: Base()`), `enum class`;
- методы (`fun`, postfix params `x: Int`, return `: Int`, body `{}` или `= expr`);
- `val`/`var` эвристика:
  - `is_mutable=False` → `val`;
  - top-level → `var` (conservative);
  - `self.<name> = ...` только в `__init__` → `val`;
  - `self.<name> = ...` в других методах → `var`;
- `first_param_is_this` → убрать `self`/`cls`/`this` из параметров;
- `_gen_expr` — `self.x` / `this.x` → `x`;
- `_gen_call` — `self.method()` / `this.method()` → `method()`, kwargs как `name = value`;
- access (`public` — default, не выводится; `private`/`protected`/`internal` — выводятся);
- comments `// ...`;
- enum members через `,\n` + `;`.

---

## 4. Что НЕ поддерживается (TODO)

### Парсер (`common/ast`)
- `try`/`except`/`finally` (`_dispatch_workflow` возвращает `None` для `TRY`/`CATCH`/`FINALLY`);
- `switch`/`case`/`default`;
- C++ `template<...>` перед `class`/`function`;
- C++ `std::map<...>{...}` как type-constructor (сейчас приблизительно);
- `lambda`/`async`/`yield`/декораторы;
- `global`/`nonlocal`;
- C++ `friend`;
- JS `#private`;
- C++ multiple inheritance → Kotlin (TODO — невалидно);
- `@dataclass` авто-`__init__` (не генерируется);
- Python `_x`/`__x` (не как access, а как соглашение).

### Codegen (`common/codegen`)
- type mapping (`int` → `Int`, `str` → `String`, `bool` → `Boolean`, `void` → `Unit`);
- `CodegenCpp`, `CodegenJava`, `CodegenJS`, `CodegenSwift`;
- `switch`/`when`, `try`/`catch`, `lambda`, `async`;
- imports (только через `import_mapping`, без генерации `import`-строк);
- `@staticmethod`/`@classmethod` → `companion object` (Kotlin);
- `@property`/`@x.setter` → `get()`/`set()` (Kotlin);
- `@dataclass` → `data class` (Kotlin);
- C-style `for` → Kotlin `while` (или for-range);
- `val` + `initial_value` + `self.x = ...` в `__init__` — конфликт (TODO);
- JS `#private` → Kotlin `private`.

### `common/gui/` — задел
- `GUIWidgetNode`, `GUILayoutNode`, `GUIEventBinding`;
- parsers: Kivy / Tkinter / Android-XML → GUI-tree;
- adapters: GUI-tree → Kivy / Tkinter / Android / REST.

---

## 5. Как легко добавить type mapping

Шаги (~30 минут):

1. В `CodegenKotlin` добавить словарь:

```python
TYPE_MAP = {
    "int": "Int", "float": "Float", "double": "Double",
    "str": "String", "String": "String", "std::string": "String",
    "bool": "Boolean", "boolean": "Boolean",
    "void": "Unit", "None": "Unit",
    "list": "List", "dict": "Map", "set": "Set", "tuple": "Pair", "any": "Any",
}

def _map_type(self, name: str) -> str:
    return self.TYPE_MAP.get(name, name)
```

2. Применить в:
   - `_gen_property`: `prop.type_hint.name` → `self._map_type(prop.type_hint.name)`;
   - `_gen_param`: `param.type_hint.name` → `self._map_type(...)`;
   - `_gen_method` (return type): `method.return_type.name` → `self._map_type(...)`.

3. Аналогично в `CodegenPython` — обратное отображение
   (`Int` → `int`, `String` → `str`, `Boolean` → `bool`, `Unit` → `None`).

4. Опционально: `import_mapping` уже работает для вызовов (`_map_import`).
   Для типов — расширить `_map_type`:

```python
def _map_type(self, name: str) -> str:
    mapped = self._map_import(name)
    if mapped:
        return mapped
    return self.TYPE_MAP.get(name, name)
```

Библиотеки уже работают через `import_mapping` в
`AstTranslator(..., import_mapping={...})` — `_map_import` поддерживает
точное совпадение и longest-prefix (`kivy.uix → android.widget`).

---

## 6. Реестр Codegen

`common/codegen/__init__.py`:

```python
from .codegen_python import CodegenPython
register_codegen("py", CodegenPython)

from .codegen_kotlin import CodegenKotlin
register_codegen("kt", CodegenKotlin)

# TODO: cpp / java / js / swift
```

API:

```python
from common.codegen import AstTranslator, list_codegens, get_codegen

list_codegens()                      # ['kt', 'py']
get_codegen("py")                    # CodegenPython
get_codegen("kt")                    # CodegenKotlin

translator = AstTranslator("py", "kt")
kt_code = translator.translate(py_code)
```

---

## 7. Тесты

Файлы:
- `tests/common/ast/test_ast_parser_expression.py` — выражения;
- `tests/common/ast/test_ast_parser_workflow.py` — workflow;
- `tests/common/ast/test_ast_parser_func.py` — методы;
- `tests/common/ast/test_ast_parser_class.py` — классы;
- `tests/common/ast/test_ast_parser_generics.py` — generics;
- `tests/common/ast/test_ast_parser_python.py` — Python-специфика;
- `tests/common/ast/test_ast_parser_enum.py` — enum;
- `tests/common/ast/test_ast_expression_calculator.py` — калькулятор;
- `tests/common/ast/test_ast_script.py` — AstScript;
- `tests/common/codegen/test_codegen_python.py` — Python codegen (~24);
- `tests/common/codegen/test_codegen_kotlin.py` — Kotlin codegen (~16).

Запуск:

```bash
pytest tests/common/ast/ -v
pytest tests/common/codegen/ -v
```

Ожидается: всё зелёное, есть `skip` для TODO.

---

## 8. Приоритеты следующего этапа

| # | Задача | Время |
|---|---|---|
| 1 | Type mapping (`int` → `Int`) в `CodegenKotlin` + `CodegenPython` | ~30 мин |
| 2 | Java `package-private` default + Swift `internal` default | ~25 мин |
| 3 | `CodegenJava`, `CodegenCpp` через `CodegenCFamily` | ~2 ч каждый |
| 4 | C-style `for` → Kotlin `while` (или for-range) | ~30 мин |
| 5 | `switch`/`case` (парсер + codegen) | ~1 ч |
| 6 | `try`/`except` (парсер + AstScript + codegen) | ~1 ч |
| 7 | `class` в `AstScript` (создание экземпляров) | ~2 ч |
| 8 | GUI-tree (`common/gui/`) | ~2+ ч |
| 9 | `@dataclass` авто-`__init__` | ~1 ч |
| 10 | C++ `template<...>` | ~30 мин |
| 11 | JS `#private` | ~30 мин |

Начать с (1) — самый быстрый визуальный результат (Kotlin-код станет валидным).
Потом (3) — расширение translator на C++/Java. (7) и (8) — отдельные крупные итерации.

---

## 9. Быстрый smoke

```python
from common.codegen import AstTranslator

src_py = """
class Point:
    x: int = 0
    y: int = 0
    def dist(self):
        return (self.x * self.x + self.y * self.y) ** 0.5
"""

t = AstTranslator("py", "kt")
print(t.translate(src_py))
```

Ожидается (примерно):

```kotlin
class Point {
    val x: int = 0
    val y: int = 0
    fun dist() = (((x * x) + (y * y)) ** 0.5)
}
```

`int` — TODO → `Int` в type mapping.

---

## 10. Замечание про рендеринг

Если при копировании из чата файл «рвётся» — дело **не в одном символе**, а в том, что **внешний** блок ` ```markdown ... ``` ` закрывается на **первой же** внутренней ` ``` ` (тройной обратной кавычке). **Копируйте** **этот** **текст** **без** **внешней** **обёртки** — **как** **есть**, **начиная** **с** **`# Igrodelika`**. **Внутренние** **блоки** **кода** **отриснутся** **корректно**.**.