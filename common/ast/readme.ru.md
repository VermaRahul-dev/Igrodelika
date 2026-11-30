# common/ast

Универсальный AST-парсер для 6 языков: Python, Kotlin, JavaScript, C++, Java, Swift.

Часть проекта **Igrodelika AST Parser**.

Парсер строит **нормализованное AST** (см. `types.py`) из исходного кода и
делегирует всю языковую специфику **хелперам** (`common/ast/helpers/`).
Это позволяет одному парсеру поддерживать несколько языков без ветвлений
`if lang == "..."` по всему коду.

---

## Публичный API

```python
from common.ast.ast_parser import AstParser

parser = AstParser(lang="py")
module = parser.parse("class Foo:\n    def bar(self):\n        pass\n")

print(module.global_body)   # [ClassNode(name="Foo", body=[MethodNode(...)])]
print(module.errors)        # [] или [ErrorNode(...)]
```

**С указанием пути** (для сообщений об ошибках / source maps):

```python
module = parser.parse(source_code, file_path="example.py")
```

**Поддерживаемые языки**: `"py"`, `"kt"`, `"js"`, `"cpp"`, `"java"`, `"swift"`.
Любое другое значение вызывает `ValueError` в `AstParserA._bootstrap_helper`.

---

## Иерархия (MRO)

```
AstParserA                       # база: parse(), _parse_next_node, сканеры
  └── AstParserExpression        # Pratt, литералы, коллекции, subscript, new
        └── AstParserWorkflow    # if/while/for/do-while/extension
              └── AstParserFunc  # _parse_method*
                    └── AstParserGenerics     # _parse_generic_declaration
                          └── AstParserClass  # _parse_class, _parse_enum, аннотации
                                └── AstParser # точка входа
```

`AstParser(lang=...)` — публичная точка входа.

---

## Что поддерживается

### `AstParserExpression`

- **Pratt-парсер** (`_parse_pratt`, `_parse_prefix`, `_parse_infix`);
- **литералы**: числа (int, float, sci-нотация), строки, `True/False/None`;
- **коллекции**: `ListNode`, `DictNode`, `TupleNode`, `RangeNode`;
- **вызовы** `f(a, b)`, **доступ** `a.b`, `a->b`, `a::b`;
- **subscript** `a[0]`, **срезы** `a[1:5]`, `a[:5]`, `a[2:]`, `a[::2]`,
  `a[1:10:2]`, **вложенные** `a[0][1]` — через `SubscriptNode`
  (используется прямая проверка символов `:`/`]`, а не `_peek_token`,
  чтобы C++ `a[::2]` не склеивался в accessor `::`);
- **`new X(...)`** (Java/C++/JS/C#) — через `NewNode(type_ref, arguments)`;
  generic args — через `_parse_generic_args_simple`;
- **операторы**:
  - унарные `-`, `+`, `!`, `~`, `not` (управляются хелпером);
  - бинарные арифметика/сравнения/логика/битовые;
  - словесные `and`/`or`/`not` — включены в Base (generic C-like)
    и Python; отключены в Java/JS/Kt/Swift через `disable_word_operators()`;
  - постфиксные `++`/`--`;
  - право-ассоциативные из хелпера (`=`, `:=`, `**`, `??`);
- **присваивания** `=`/`:=` → `StatementNode(ASSIGN)`;
- **`stop_at`** — жёсткая граница выражения без вырезания `source_code`;
- **tuple** `(a, b, c)` и пустой `()`;
- **type-constructor** `std::map<...>{...}` / `Point(...)` — частично
  (C++ initializer list — TODO).

### `AstParserWorkflow`

- `if`/`else`/`else if`, `while`, `do-while`, `for` (C-style + foreach),
  `break`, `continue`, `pass`, `return`, `raise`/`throw`, `extension` (Swift);
- **C-style `for (init; cond; step)`**, включая comma-separated init/step
  (`for (i = 0, j = 10; ...)`), **авто-откат** на foreach, если нет `;`
  (C++ `for (x : xs)`);
- **тело**: `{}` (C-family) или **indentation** (Python, через сравнение
  `measure_indent` — без токенов `INDENT`/`DEDENT`);
- **inline body** (без скобок), **пустой body** `;`.

### `AstParserFunc`

- **prefix**: keyword (`def`/`fun`/`func`/`function`) или
  **C-style** (`public static int foo`);
- **params**:
  - C-style `int x`, postfix `x: Int`;
  - defaults `x = 5`, `x: Int = 5`, `int x = 5`;
  - vararg `*args` / `vararg x: T` / `T... x`;
  - kwarg `**kwargs`;
- **suffix**: `-> T` (py/swift), `: T` (kt);
- **body**: `{}` / indentation / **expression body** `fun f() = expr` (Kt),
  авто-вывод типа возврата из литерала;
- **флаги**: `is_global`, `is_static`, `is_class_level`/`is_instance_level`
  (через `_parse_method_prefix` + `transform_method_node`).

### `AstParserGenerics`

- `_parse_generic_declaration` — C++ `template<...>`, Java `<T extends ...>`,
  Kt `<T : ...>`, Swift `<T: ...>`, postfix `<T>`;
- вложенные generic bounds (`Comparable<T>`);
- non-type template params (`int N`).

### `AstParserClass`

- `_parse_class` — C++/Java/Kt/Swift/JS/Python;
- **specifiers** (`data`, `public`, `abstract`, `open`, `final`, ...) —
  собираются в `ClassNode.specifiers`;
- **inheritance**:
  - Java: `extends A implements B, C`;
  - C++/Kt/Swift: `: A, B`;
  - Python: `(A, B)`;
  - JS: `extends A`;
- **тело**: единый список `body: List[ASTNode]` (методы, свойства,
  nested classes, комментарии — как `ModuleNode.global_body`);
- **аннотации** `@A @B(args)` — на классах/методах/свойствах/enum,
  через `_parse_annotations_sequence`;
- **`is_value_type`** — C++ `struct` / Kt `data class` / Python `@dataclass`;
- **`is_frozen`** — Python `@dataclass(frozen=True)`;
- **`@property`/`@x.setter`** (Python) — связываются в
  `PropertyNode.getter_method`/`setter_method` через
  `PYHelper.postprocess_class_body`;
- **`enum`** — `EnumNode(name, members, base_types)`:
  C++ `enum [class]`, Java, Kt `enum class`,
  Swift `enum { case ... }`, TS `enum`;
- **`@classmethod`/`@staticmethod`** (Python) — выставляют
  `is_class_level`/`is_static` через `PYHelper.transform_method_node`.

---

## Хелперы (`common/ast/helpers/`)

- `BaseHelper` — generic C-like база (флаги + методы);
- `PYHelper`, `KTHelper`, `JSHelper`, `CPPHelper`, `JAVAHelper`, `SwiftHelper`.

`AstParserA._bootstrap_helper(lang)` выбирает хелпер по строке языка.

### Флаги

- `has_indentation` / `has_code_block_braces` / `requires_parenthesized_condition`;
- `supports_traditional_c_for` / `supports_type_constructors` /
  `supports_expression_body` / `supports_new_operator` / `supports_python_class_body`;
- `brackets_are_dicts` / `dict_uses_pair_braces` / `type_first_params` /
  `return_type_separators` / `foreach_collection_boundary` /
  `allows_incomplete_block` / `condition_boundary_char`;
- `enum_keywords` / `enum_case_keyword` (Swift — `"case"`);
- `access_operators`, `precedence_table`, `infix_operators`,
  `word_infix_operators`, `word_prefix_operators`,
  `right_associative_operators`, `two_char_operators`,
  `three_char_operators`;
- `match_token` — распознаёт `@`, комментарии, операторы, литералы,
  ключевые слова; `enum_keywords` проверяются до `class_keywords`.

---

## Пост-обработка (hooks)

`BaseHelper` предоставляет no-op хуки (переопределяются по языку):

- `transform_method_node(method) -> method` — например, Python
  `@classmethod`/`@staticmethod` флаги;
- `transform_class_node(cls) -> cls` — например, `@dataclass` → `is_value_type`,
  Kt `data class` → `is_value_type`;
- `transform_property_node(prop) -> prop`;
- `postprocess_class_body(body) -> body` — например, Python
  `@property`/`@x.setter` связывание.

Вызываются из `AstParserClass._parse_class`, `_parse_class_body_*`,
`_parse_declaration_with_annotations`, `AstParserFunc._parse_method`.

---

## Тесты

```bash
pytest tests/common/ast/ -v
```

Ожидается: все зелёные, несколько `skip` для TODO.

Файлы:
- `test_ast_parser_expression.py`;
- `test_ast_parser_workflow.py`;
- `test_ast_parser_func.py`;
- `test_ast_parser_class.py`;
- `test_ast_parser_generics.py`;
- `test_ast_parser_python.py`;
- `test_ast_parser_enum.py`;
- `test_ast_expression_calculator.py`;
- `test_ast_script.py`.

---

## Связанные пакеты

- `common/codegen/` — генерация исходного кода из AST (`CodegenPython`,
  `AstTranslator`);
- `common/gui/` — GUI-tree абстракция (TODO);
- `common/semantic/` — семантический анализ (TODO).

---

## TODO

- `try`/`except`/`finally` — парсер пока не поддерживает;
- `class` в `AstScript` — создание экземпляров;
- `register_helper(name, cls)` — реестр расширяемости;
- C++ `template<...>` перед `class`/`function`;
- C++ `std::map<...>{...}` — корректный `_parse_type_constructor`;
- `@dataclass` авто `__init__` (Python);
- `switch`/`case`/`default`;
- `lambda`/`async`/`yield`;
- `indent`/`dedent` как токены (сейчас через `measure_indent`).