import textwrap

import pytest
from syntax.ast.value_section_nodes import SectionDict, ValueDict
from asset_kit.io.text_dic_loader import TextDicLoader

# --------------------------------------------------------------------------- #
#  Базовые значения
# --------------------------------------------------------------------------- #

def test_simple_key_value(tmp_path):
    """Простые значения: число, строка, список, кортеж."""
    test_file = tmp_path / "test_config.txt"
    test_file.write_text("""
    age: 25
    name: Ivan
    coordinates: 55.75, 37.61
    items: []
    color: (0.2, 0.3, 0.8, 1)
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["age"] == 25
    assert result["name"] == "Ivan"
    assert result["coordinates"] == [55.75, 37.61]
    assert result["items"] == []
    assert result["color"] == (0.2, 0.3, 0.8, 1)


def test_multiline_string(tmp_path):
    """Многострочный текст в тройных кавычках."""
    test_file = tmp_path / "test_str.txt"
    test_file.write_text("""
    description: '''
    Hello World
        Indented line
    End
'''
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file)

    expected_text = "\n    Hello World\n        Indented line\n    End\n"
    assert result["description"] == expected_text


def test_triple_quotes_always_string(tmp_path):
    """''' ''' — всегда строка, даже если внутри литерал."""
    test_file = tmp_path / "test_triple_str.txt"
    test_file.write_text(textwrap.dedent("""
    text: '''
    [1, 2, 3]
    '''
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert isinstance(result["text"], str)
    assert "[1, 2, 3]" in result["text"]


# --------------------------------------------------------------------------- #
#  Ошибки синтаксиса
# --------------------------------------------------------------------------- #

def test_syntax_error_missing_colon(tmp_path):
    """Отсутствие ':' → SyntaxError."""
    test_file = tmp_path / "test_error.txt"
    test_file.write_text("invalid_line_without_colon", encoding="utf-8")

    with pytest.raises(SyntaxError):
        TextDicLoader.load(test_file)


def test_malformed_garbage_after_multiline_blocks(tmp_path):
    """Мусор (без #) после закрытия блока → SyntaxError."""
    test_file = tmp_path / "test_garbage.txt"

    test_file.write_text("""
    widget:
        description: '''
        Hello
        ''' какой-то случайный текст без решётки
    """, encoding="utf-8")

    with pytest.raises(SyntaxError) as exc_info:
        TextDicLoader.load(test_file)
    assert "Unexpected data or malformed comment after closing token" in str(exc_info.value)

    test_file.write_text("""
    widget:
        logic: {{
        print("OK")
        }} x = 500
    """, encoding="utf-8")

    with pytest.raises(SyntaxError) as exc_info:
        TextDicLoader.load(test_file)
    assert "Unexpected data or malformed comment after closing token" in str(exc_info.value)


# --------------------------------------------------------------------------- #
#  {{ }} — слот для кода (всегда строка с маркерами)
# --------------------------------------------------------------------------- #

def test_code_block(tmp_path):
    test_file = tmp_path / "test_code.txt"
    test_file.write_text(textwrap.dedent("""
    logic: {{
    if x > 0:
        print("Ok")
    }}
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["logic"] == "{{\nif x > 0:\n    print(\"Ok\")\n}}"

def test_code_slot_no_quotes(tmp_path):
    """{{ }} — строка с маркерами, без внешних кавычек."""
    test_file = tmp_path / "test_slot.txt"
    test_file.write_text(textwrap.dedent("""
    on_down: {{
    }}
    on_up: {{ print("up") }}
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["on_down"].startswith("{{")
    assert result["on_down"].endswith("}}")
    assert not result["on_down"].startswith("'{{")
    assert not result["on_down"].startswith('"{{')
    assert result["on_up"].startswith("{{")
    assert result["on_up"].endswith("}}")
    assert 'print("up")' in result["on_up"]


def test_nested_braces_in_code_slot(tmp_path):
    """Вложенные {} в коде не ломают балансный сбор {{ }}."""
    test_file = tmp_path / "test_nested.txt"
    test_file.write_text(textwrap.dedent("""
    logic: {{
    data = {'a': {'b': 1}}
    }}
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["logic"].startswith("{{")
    assert result["logic"].endswith("}}")
    assert "{'a': {'b': 1}}" in result["logic"]


def test_unclosed_code_slot_raises(tmp_path):
    """Незакрытый {{ }} → SyntaxError."""
    test_file = tmp_path / "test_unclosed_code.txt"
    test_file.write_text(textwrap.dedent("""
    logic: {{
    print("OK")
    """).lstrip(), encoding="utf-8")

    with pytest.raises(SyntaxError) as exc_info:
        TextDicLoader.load(test_file)
    assert "Unclosed" in str(exc_info.value)


# --------------------------------------------------------------------------- #
#  '{{ }}' / "{{ }}" — текст-кода (кавычки сохраняются как маркер)
# --------------------------------------------------------------------------- #

def test_quoted_code_preserves_quotes(tmp_path):
    """'{{ }}' и "{{ }}" — кавычки сохраняются как маркер для виджета."""
    test_file = tmp_path / "test_quoted_code.txt"
    test_file.write_text(textwrap.dedent("""
    on_click: '{{ print("clicked") }}'
    on_hover: "{{ highlight() }}"
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["on_click"] == "'{{ print(\"clicked\") }}'"
    assert result["on_hover"] == '"{{ highlight() }}"'

    assert result["on_click"].startswith("'{{")
    assert result["on_hover"].startswith('"{{')


def test_quoted_code_ignores_strip_quotes(tmp_path):
    """strip_quotes не влияет на '{{ }}' / "{{ }}" — маркеры сохраняются всегда."""
    test_file = tmp_path / "test_quoted_strip.txt"
    test_file.write_text(textwrap.dedent("""
    on_click: '{{ x }}'
    on_hover: "{{ y }}"
    """).lstrip(), encoding="utf-8")

    r_true = TextDicLoader.load(test_file, strip_quotes=True)
    r_false = TextDicLoader.load(test_file, strip_quotes=False)

    assert r_true["on_click"] == r_false["on_click"] == "'{{ x }}'"
    assert r_true["on_hover"] == r_false["on_hover"] == '"{{ y }}"'


def test_nested_braces_in_quoted_code(tmp_path):
    """Вложенные {} внутри '{{ }}' не ломают сбор."""
    test_file = tmp_path / "test_nested_quoted.txt"
    test_file.write_text(textwrap.dedent("""
    logic: '{{ {'a': 1} }}'
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["logic"] == "'{{ {'a': 1} }}'"


# --------------------------------------------------------------------------- #
#  Списки и матрицы [ ... ]
# --------------------------------------------------------------------------- #

def test_single_line_list(tmp_path):
    """Однострочный список."""
    test_file = tmp_path / "test_list_single.txt"
    test_file.write_text("items: [1, 2, 3]", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["items"] == [1, 2, 3]


def test_multiline_list(tmp_path):
    """Многострочный список — одна [ и одна ]."""
    test_file = tmp_path / "test_list_multi.txt"
    test_file.write_text(textwrap.dedent("""
    items: [
        1,
        2,
        3
    ]
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["items"] == [1, 2, 3]


def test_single_line_matrix(tmp_path):
    """Однострочная матрица [[...]] — list of lists."""
    test_file = tmp_path / "test_matrix_single.txt"
    test_file.write_text("transform: [[1, 0, 0], [0, 1, 0], [0, 0, 1]]", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["transform"] == [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    assert isinstance(result["transform"], list)
    assert isinstance(result["transform"][0], list)


def test_multiline_matrix_parsing(tmp_path):
    """Многострочная матрица — [ ... ] с вложенными списками."""
    test_file = tmp_path / "test_matrix.txt"

    content = textwrap.dedent("""
        map_grid: [
            [0, 0, 0],
            [0, 0, 0],
            [1, 1, 1]
        ]
    """).strip()

    test_file.write_text(content, encoding="utf-8")
    result = TextDicLoader.load(test_file)

    assert isinstance(result["map_grid"], list)
    assert result["map_grid"][0] == [0, 0, 0]
    assert result["map_grid"][1] == [0, 0, 0]
    assert result["map_grid"][2] == [1, 1, 1]
    assert result["map_grid"][1][1] == 0


def test_multiline_matrix_with_strings(tmp_path):
    """Матрица может содержать строки, в т.ч. со скобками внутри."""
    test_file = tmp_path / "test_matrix_str.txt"

    content = textwrap.dedent("""
        grid: [
            ['[', ']'],
            [1, 2]
        ]
    """).strip()

    test_file.write_text(content, encoding="utf-8")
    result = TextDicLoader.load(test_file)

    assert result["grid"] == [['[', ']'], [1, 2]]


def test_unclosed_matrix_raises(tmp_path):
    """Незакрытый [ ... ] → SyntaxError."""
    test_file = tmp_path / "test_unclosed_matrix.txt"
    test_file.write_text(textwrap.dedent("""
    map: [
        [1, 2],
        [3, 4]
    next: 5
    """).lstrip(), encoding="utf-8")

    with pytest.raises(SyntaxError) as exc_info:
        TextDicLoader.load(test_file)
    assert "Unclosed [ block" in str(exc_info.value)


def test_unbalanced_matrix_raises(tmp_path):
    """Лишние ] в [ ... ] → SyntaxError."""
    test_file = tmp_path / "test_unbalanced_matrix.txt"
    test_file.write_text(textwrap.dedent("""
    map: [
        [1, 2]
    ]]]
    """).lstrip(), encoding="utf-8")

    with pytest.raises(SyntaxError) as exc_info:
        TextDicLoader.load(test_file)
    assert "Unbalanced brackets" in str(exc_info.value)


def test_matrix_and_list_of_lists_equivalent(tmp_path):
    """[[...]] и [ [...], [...] ] дают одинаковый результат."""
    f1 = tmp_path / "a.txt"
    f1.write_text("m: [[1,2],[3,4]]", encoding="utf-8")
    f2 = tmp_path / "b.txt"
    f2.write_text("m: [ [1,2], [3,4] ]", encoding="utf-8")

    assert TextDicLoader.load(f1)["m"] == TextDicLoader.load(f2)["m"] == [[1, 2], [3, 4]]


# --------------------------------------------------------------------------- #
#  Hex-цвета "#rgb" / "#rgba" / "#rrggbb" / "#rrggbbaa"
# --------------------------------------------------------------------------- #

def test_hex_color_rgb(tmp_path):
    """#rgb → кортеж float 0.0-1.0."""
    test_file = tmp_path / "test_color_rgb.txt"
    test_file.write_text('color: "#f00"', encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["color"] == (1.0, 0.0, 0.0, 1.0)


def test_hex_color_rrggbb(tmp_path):
    """#rrggbb → кортеж float 0.0-1.0."""
    test_file = tmp_path / "test_color_rrggbb.txt"
    test_file.write_text('color: "#ff8000"', encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["color"] == (1.0, 128/255, 0.0, 1.0)


def test_hex_color_rgba(tmp_path):
    """#rgba → кортеж float 0.0-1.0 с альфой."""
    test_file = tmp_path / "test_color_rgba.txt"
    test_file.write_text('color: "#f008"', encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["color"] == (1.0, 0.0, 0.0, 136/255)


def test_hex_color_rrggbbaa(tmp_path):
    """#rrggbbaa → кортеж float 0.0-1.0 с альфой."""
    test_file = tmp_path / "test_color_rrggbbaa.txt"
    test_file.write_text('color: "#ff000080"', encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["color"] == (1.0, 0.0, 0.0, 128/255)


def test_hex_color_single_quotes(tmp_path):
    """'#...' (одинарные кавычки) тоже работает."""
    test_file = tmp_path / "test_color_single.txt"
    test_file.write_text("color: '#0f0'", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["color"] == (0.0, 1.0, 0.0, 1.0)


def test_hex_color_ignores_strip_quotes(tmp_path):
    """strip_quotes не влияет на hex-цвет — всегда кортеж."""
    test_file = tmp_path / "test_color_strip.txt"
    test_file.write_text('color: "#ff0000"', encoding="utf-8")

    r_true = TextDicLoader.load(test_file, strip_quotes=True)
    r_false = TextDicLoader.load(test_file, strip_quotes=False)

    assert r_true["color"] == r_false["color"] == (1.0, 0.0, 0.0, 1.0)


def test_invalid_hex_color_is_string(tmp_path):
    """Невалидный hex → строка (не кортеж)."""
    test_file = tmp_path / "test_color_invalid.txt"
    test_file.write_text('color: "#zzz"', encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["color"] == "#zzz"


def test_color_name_is_string(tmp_path):
    """Имя цвета (red, unknown) → строка, GUI сам решает."""
    test_file = tmp_path / "test_color_name.txt"
    test_file.write_text(textwrap.dedent("""
    a: red
    b: "blue"
    c: unknown_theme_color
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["a"] == "red"
    assert result["b"] == "blue"
    assert result["c"] == "unknown_theme_color"


def test_hash_without_quotes_is_comment(tmp_path):
    """# без кавычек — комментарий, значение пустое → пустая секция."""
    test_file = tmp_path / "test_hash_comment.txt"
    test_file.write_text("color: #ff0000", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    # пустое значение → секция {} (или пустая строка, в зависимости от логики)
    assert result.get("color") == {} or result.get("color") == ""


# --------------------------------------------------------------------------- #
#  Размерности: 100dp / 50% / 2em → (number, unit)
# --------------------------------------------------------------------------- #

def test_dimension_dp(tmp_path):
    """100dp → (100, 'dp')."""
    test_file = tmp_path / "test_dim_dp.txt"
    test_file.write_text("width: 100dp", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["width"] == (100, 'dp')


def test_dimension_percent(tmp_path):
    """50% → (50, '%')."""
    test_file = tmp_path / "test_dim_pct.txt"
    test_file.write_text("opacity: 50%", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["opacity"] == (50, '%')


def test_dimension_em_float(tmp_path):
    """2.5em → (2.5, 'em')."""
    test_file = tmp_path / "test_dim_em.txt"
    test_file.write_text("font_size: 2.5em", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["font_size"] == (2.5, 'em')


def test_dimension_negative(tmp_path):
    """-10dp → (-10, 'dp')."""
    test_file = tmp_path / "test_dim_neg.txt"
    test_file.write_text("offset: -10dp", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["offset"] == (-10, 'dp')


def test_unknown_unit_is_string(tmp_path):
    """Неизвестная единица → строка."""
    test_file = tmp_path / "test_dim_unknown.txt"
    test_file.write_text("size: 10xyz", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["size"] == "10xyz"


def test_plain_number_not_dimension(tmp_path):
    """Просто число — не размерность."""
    test_file = tmp_path / "test_dim_plain.txt"
    test_file.write_text("age: 25", encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["age"] == 25
    assert not isinstance(result["age"], tuple)


# --------------------------------------------------------------------------- #
#  Дубликаты, вложенность, пустые строки, комментарии
# --------------------------------------------------------------------------- #

def test_duplicate_keys_merge_into_list(tmp_path):
    """Элементы с одинаковым ключом объединяются в массив."""
    test_file = tmp_path / "test_duplicates.txt"

    content = textwrap.dedent("""
        User:
            name: Ivan
            role: admin
        User:
            name: Anna
            role: user
        User:
            name: Petr
            role: guest
    """).strip()

    test_file.write_text(content, encoding="utf-8")
    result = TextDicLoader.load(test_file)

    assert isinstance(result["User"], list)
    assert len(result["User"]) == 3
    assert result["User"][0]["name"] == "Ivan"
    assert result["User"][1]["name"] == "Anna"
    assert result["User"][2]["name"] == "Petr"


def test_nested_tree_structure(tmp_path):
    """Сложная древовидная структура с глубокой вложенностью."""
    test_file = tmp_path / "test_tree.txt"

    content = textwrap.dedent("""
        app:
            settings:
                theme: dark
                notifications:
                    email: true
                    sms: false
            database:
                host: localhost
                port: 5432
    """).strip()

    test_file.write_text(content, encoding="utf-8")
    result = TextDicLoader.load(test_file)

    assert "app" in result
    assert result["app"]["settings"]["theme"] == "dark"
    assert result["app"]["settings"]["notifications"]["email"] is True
    assert result["app"]["settings"]["notifications"]["sms"] is False
    assert result["app"]["database"]["host"] == "localhost"
    assert result["app"]["database"]["port"] == 5432


def test_breaking_section_parsing(tmp_path):
    """Пустая подсекция, за которой идут вложенные данные."""
    test_file = tmp_path / "test_break.txt"

    content = textwrap.dedent("""
        app:
            database_config:   
                host: localhost
    """).strip()

    test_file.write_text(content, encoding="utf-8")
    result = TextDicLoader.load(test_file)

    assert "app" in result
    assert "database_config" in result["app"]
    assert result["app"]["database_config"]["host"] == "localhost"


def test_empty_and_blank_lines(tmp_path):
    """Пустые строки и строки только с пробелами игнорируются."""
    test_file = tmp_path / "test_empty.txt"
    test_file.write_text("""
    widget:
        title: "Button"
        
           
        size: 10, 20
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert "widget" in result
    assert result["widget"]["title"] == "Button"
    assert result["widget"]["size"] == [10, 20]


def test_pure_comment_lines(tmp_path):
    """Строки только с комментарием (даже со сдвигом) пропускаются."""
    test_file = tmp_path / "test_comments.txt"
    test_file.write_text("""
    # Комментарий в самом начале строки
    widget:
        title: "Window"
        #   Внутренний комментарий с отступом из пробелов
        size: 100, 200
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["widget"]["title"] == "Window"
    assert result["widget"]["size"] == [100, 200]


def test_inline_comment_after_simple_value(tmp_path):
    """Комментарий на той же строке после простого значения."""
    test_file = tmp_path / "test_inline_comments.txt"
    test_file.write_text("""
    widget:
        title: "Hero #1" # Это имя персонажа с решёткой внутри
        width: 120 # Ширина в пикселях
        visible: true   #  Флаг видимости на экране
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["widget"]["title"] == "Hero #1"
    assert result["widget"]["width"] == 120
    assert result["widget"]["visible"] is True


def test_comment_after_multiline_blocks(tmp_path):
    """Легальный комментарий на той же строке сразу после закрывающего токена."""
    test_file = tmp_path / "test_block_comments.txt"
    test_file.write_text("""
    widget:
        description: '''
        Hello World
        ''' # Это описание виджета
        
        logic: {{
        print("OK")
        }}   #   Это скрипт кнопки
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert "Hello World" in result["widget"]["description"]
    assert 'print("OK")' in result["widget"]["logic"]


def test_tab_characters_conversion(tmp_path):
    """Знаки табуляции \\t превращаются в 4 пробела."""
    test_file = tmp_path / "test_tabs.txt"

    test_file.write_text(
        "app:\n"
        "\tsettings:\n"
        "\t\ttheme: dark\n"
        "\t\tenabled: true\n"
        "window:\n"
        "\ttitle: Main",
        encoding="utf-8"
    )

    result = TextDicLoader.load(test_file)

    assert result["app"]["settings"]["theme"] == "dark"
    assert result["app"]["settings"]["enabled"] is True
    assert result["window"]["title"] == "Main"


# --------------------------------------------------------------------------- #
#  strip_quotes
# --------------------------------------------------------------------------- #

def test_load_with_preserved_quotes(tmp_path):
    """strip_quotes=False сохраняет кавычки у текстовых строк, но не у {{ }} и матриц."""
    test_file = tmp_path / "test_preserved.txt"
    test_file.write_text("""
    variable: red
    literal: "red"
    text_block: '''
    hello
    '''
    map_grid: [
        [1, 0, 1],
        [0, 1, 0],
        [1, 1, 1]
    ]
    """, encoding="utf-8")

    result = TextDicLoader.load(test_file, strip_quotes=False)

    assert result["variable"] == "red"
    assert result["literal"] == '"red"'
    assert result["text_block"].startswith("'''")
    assert result["map_grid"] == [
        [1, 0, 1],
        [0, 1, 0],
        [1, 1, 1]
    ]


def test_strip_quotes_true_default(tmp_path):
    """По умолчанию strip_quotes=True — кавычки у строк снимаются."""
    test_file = tmp_path / "test_strip_true.txt"
    test_file.write_text(textwrap.dedent("""
    a: "hello"
    b: 'world'
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["a"] == "hello"
    assert result["b"] == "world"



# --------------------------------------------------------------------------- #
#  Некавыченные списки и смешанные последовательности
# --------------------------------------------------------------------------- #

def test_unquoted_comma_separated_list(tmp_path):
    """Некавыченные значения через запятую -> list с типизацией элементов."""
    test_file = tmp_path / "test_unquoted_comma.txt"
    test_file.write_text(textwrap.dedent("""
    frames: explosion00, explosion01, explosion02
    offsets: 23dp , 45dp
    mixed: my1.png, 100dp, true, none, "#ff0000"
    trailing: single_item,
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["frames"] == ["explosion00", "explosion01", "explosion02"]
    assert result["offsets"] == [(23, "dp"), (45, "dp")]
    assert result["mixed"] == ["my1.png", (100, "dp"), True, None, (1.0, 0.0, 0.0, 1.0)]
    assert result["trailing"] == ["single_item"]


def test_unquoted_bracket_list_single_and_multiline(tmp_path):
    """Некавыченные элементы внутри [ ... ] (в одну строку и многострочно)."""
    test_file = tmp_path / "test_unquoted_brackets.txt"
    test_file.write_text(textwrap.dedent("""
    inline: [my1.png, my2.png, 50%]
    multiline: [
        my1.png,
        my2.png,
        my_n.png
    ]
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["inline"] == ["my1.png", "my2.png", (50, "%")]
    assert result["multiline"] == ["my1.png", "my2.png", "my_n.png"]


def test_comma_separated_sublists_without_outer_brackets(tmp_path):
    """[1, 2], [3, 4] без внешних скобок -> список из двух списков."""
    test_file = tmp_path / "test_sublists.txt"
    test_file.write_text("pairs: [1, 2], [3, 4]", encoding="utf-8")
    result = TextDicLoader.load(test_file)

    assert result["pairs"] == [[1, 2], [3, 4]]


def test_quoted_string_with_comma_not_split(tmp_path):
    """Строка в кавычках с запятой внутри остаётся целой строкой."""
    test_file = tmp_path / "test_quoted_comma.txt"
    test_file.write_text(textwrap.dedent("""
    greeting: "Привет, мир!"
    mixed_quotes: "Привет, мир!", "Пока, мир!"
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert result["greeting"] == "Привет, мир!"
    assert result["mixed_quotes"] == ["Привет, мир!", "Пока, мир!"]


# --------------------------------------------------------------------------- #
#  ValueDict ({}) vs SectionDict и интеграция с Resolver
# --------------------------------------------------------------------------- #

def test_value_dict_vs_section_dict(tmp_path):
    """Явный {} парсится как ValueDict, пустая секция — как SectionDict."""
    test_file = tmp_path / "test_dicts.txt"
    test_file.write_text(textwrap.dedent("""
    empty_mapping: {}
    empty_section:
    """).lstrip(), encoding="utf-8")

    result = TextDicLoader.load(test_file)

    assert isinstance(result["empty_mapping"], ValueDict)
    assert result["empty_mapping"] == {}
    assert isinstance(result["empty_section"], SectionDict)
    assert result["empty_section"] == {}


def test_file_not_found_raises(tmp_path):
    """Несуществующий файл -> FileNotFoundError."""
    missing = tmp_path / "does_not_exist.dic"

    with pytest.raises(FileNotFoundError):
        TextDicLoader.load(missing)


def test_resolver_receives_parent_base_dir(tmp_path):
    """TextDicLoader.load передаёт в resolver директорию родительского файла."""
    sub_dir = tmp_path / "assets" / "ui"
    sub_dir.mkdir(parents=True)
    test_file = sub_dir / "hud.dic"
    test_file.write_text("ref: some_value", encoding="utf-8")

    captured: dict = {}

    class DummyResolver:
        def resolve(self, data, base_dir=None, visited=None):
            captured["base_dir"] = base_dir
            data["resolved"] = True
            return data

    result = TextDicLoader.load(test_file, resolver=DummyResolver())

    assert captured["base_dir"] == sub_dir
    assert result["resolved"] is True