# common/ast

Universal AST parser for 6 languages: Python, Kotlin, JavaScript, C++, Java, Swift.

Part of **Igrodelika AST Parser**.

The parser builds a **normalized AST** (`types.py`) from source code and
delegates all language-specific behavior to **helpers**
(`common/ast/helpers/`). This lets the same parser support multiple
languages without `if lang == "..."` branches scattered through the code.

---

## Public API

```python
from common.ast.ast_parser import AstParser

parser = AstParser(lang="py")
module = parser.parse("class Foo:\n    def bar(self):\n        pass\n")

print(module.global_body)   # [ClassNode(name="Foo", body=[MethodNode(...)])]
print(module.errors)        # [] or [ErrorNode(...)]
```

**With file path** (for error messages / source maps):

```python
module = parser.parse(source_code, file_path="example.py")
```

**Supported languages**: `"py"`, `"kt"`, `"js"`, `"cpp"`, `"java"`, `"swift"`.
Any other value raises `ValueError` in `AstParserA._bootstrap_helper`.

---

## Class hierarchy (MRO)

```
AstParserA                       # base: parse(), _parse_next_node, scanners
  └── AstParserExpression        # Pratt, literals, collections, subscript, new
        └── AstParserWorkflow    # if/while/for/do-while/extension
              └── AstParserFunc  # _parse_method*
                    └── AstParserGenerics     # _parse_generic_declaration
                          └── AstParserClass  # _parse_class, _parse_enum, annotations
                                └── AstParser # entry point
```

`AstParser(lang=...)` is the public entry point.

---

## What is supported

### `AstParserExpression`

- **Pratt parser** (`_parse_pratt`, `_parse_prefix`, `_parse_infix`);
- **literals**: numbers (int, float, sci-notation), strings, `True/False/None`;
- **collections**: `ListNode`, `DictNode`, `TupleNode`, `RangeNode`;
- **calls** `f(a, b)`, **access** `a.b`, `a->b`, `a::b`;
- **subscript** `a[0]`, **slices** `a[1:5]`, `a[:5]`, `a[2:]`, `a[::2]`,
  `a[1:10:2]`, **nested** `a[0][1]` — via `SubscriptNode`
  (uses direct char scan for `:`/`]`, not `_peek_token`,
  so that C++ `a[::2]` is not merged into a `::` accessor);
- **`new X(...)`** (Java/C++/JS/C#) — via `NewNode(type_ref, arguments)`;
  generic args scanned with `_parse_generic_args_simple`;
- **operators**:
  - unary `-`, `+`, `!`, `~`, `not` (helper-controlled);
  - binary arithmetic, comparison, logical, bitwise;
  - word operators `and`/`or`/`not` — enabled in Base (generic C-like)
    and Python; disabled in Java/JS/Kt/Swift via `disable_word_operators()`;
  - postfix `++`/`--`;
  - right-associative operators from helper (`=`, `:=`, `**`, `??`);
- **assignments** `=`/`:=` → `StatementNode(ASSIGN)`;
- **`stop_at`** — hard expression boundary without slicing `source_code`;
- **tuple** `(a, b, c)` and empty `()`;
- **type-constructor** `std::map<...>{...}` / `Point(...)` — partially
  (C++ initializer list — TODO).

### `AstParserWorkflow`

- `if`/`else`/`else if`, `while`, `do-while`, `for` (C-style + foreach),
  `break`, `continue`, `pass`, `return`, `raise`/`throw`, `extension` (Swift);
- **C-style `for (init; cond; step)`** including comma-separated init/step
  (`for (i = 0, j = 10; ...)`), **auto-fallback** to foreach if no `;`
  (C++ `for (x : xs)`);
- **body**: `{}` (C-family) or **indentation** (Python, by comparing
  `measure_indent` — no `INDENT`/`DEDENT` tokens);
- **inline body** (without braces), **empty body** `;`.

### `AstParserFunc`

- **prefix**: keyword (`def`/`fun`/`func`/`function`) or
  **C-style** (`public static int foo`);
- **params**:
  - C-style `int x`, postfix `x: Int`;
  - defaults `x = 5`, `x: Int = 5`, `int x = 5`;
  - vararg `*args` / `vararg x: T` / `T... x`;
  - kwarg `**kwargs`;
- **suffix**: `-> T` (py/swift), `: T` (kt);
- **body**: `{}` / indentation / **expression body** `fun f() = expr` (Kt),
  auto-infer return type from literal;
- **flags**: `is_global`, `is_static`, `is_class_level`/`is_instance_level`
  (via `_parse_method_prefix` + `transform_method_node`).

### `AstParserGenerics`

- `_parse_generic_declaration` — C++ `template<...>`, Java `<T extends ...>`,
  Kt `<T : ...>`, Swift `<T: ...>`, postfix `<T>`;
- nested generic bounds (`Comparable<T>`);
- non-type template params (`int N`).

### `AstParserClass`

- `_parse_class` — C++/Java/Kt/Swift/JS/Python;
- **specifiers** (`data`, `public`, `abstract`, `open`, `final`, ...) —
  collected into `ClassNode.specifiers`;
- **inheritance**:
  - Java: `extends A implements B, C`;
  - C++/Kt/Swift: `: A, B`;
  - Python: `(A, B)`;
  - JS: `extends A`;
- **body**: single list `body: List[ASTNode]` (methods, properties,
  nested classes, comments — like `ModuleNode.global_body`);
- **annotations** `@A @B(args)` — on classes/methods/properties/enums,
  via `_parse_annotations_sequence`;
- **`is_value_type`** — C++ `struct` / Kt `data class` / Python `@dataclass`;
- **`is_frozen`** — Python `@dataclass(frozen=True)`;
- **`@property`/`@x.setter`** (Python) — linked into
  `PropertyNode.getter_method`/`setter_method` via
  `PYHelper.postprocess_class_body`;
- **`enum`** — `EnumNode(name, members, base_types)`:
  C++ `enum [class]`, Java, Kt `enum class`,
  Swift `enum { case ... }`, TS `enum`;
- **`@classmethod`/`@staticmethod`** (Python) — set
  `is_class_level`/`is_static` via `PYHelper.transform_method_node`.

---

## Helpers (`common/ast/helpers/`)

- `BaseHelper` — generic C-like baseline (flags + methods);
- `PYHelper`, `KTHelper`, `JSHelper`, `CPPHelper`, `JAVAHelper`, `SwiftHelper`.

`AstParserA._bootstrap_helper(lang)` selects the helper by language string.

### Flags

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
- `match_token` — recognizes `@`, comments, operators, literals, keywords;
  `enum_keywords` checked before `class_keywords`.

---

## Post-processing hooks

`BaseHelper` provides no-op hooks (override per language):

- `transform_method_node(method) -> method` — e.g. Python
  `@classmethod`/`@staticmethod` flags;
- `transform_class_node(cls) -> cls` — e.g. `@dataclass` → `is_value_type`,
  Kt `data class` → `is_value_type`;
- `transform_property_node(prop) -> prop`;
- `postprocess_class_body(body) -> body` — e.g. Python
  `@property`/`@x.setter` linking.

Called from `AstParserClass._parse_class`, `_parse_class_body_*`,
`_parse_declaration_with_annotations`, `AstParserFunc._parse_method`.

---

## Tests

```bash
pytest tests/common/ast/ -v
```

Expected: all green, several `skip` for TODO features.

Files:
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

## Related packages

- `common/codegen/` — AST → source code generation (`CodegenPython`,
  `AstTranslator`);
- `common/gui/` — GUI-tree abstraction (TODO);
- `common/semantic/` — semantic analysis (TODO).

---

## TODO

- `try`/`except`/`finally` — parser doesn't support yet;
- `class` in `AstScript` — instance creation;
- `register_helper(name, cls)` — extensibility registry;
- C++ `template<...>` before `class`/`function`;
- C++ `std::map<...>{...}` — proper `_parse_type_constructor`;
- `@dataclass` auto `__init__` (Python);
- `switch`/`case`/`default`;
- `lambda`/`async`/`yield`;
- `indent`/`dedent` as tokens (now via `measure_indent`).