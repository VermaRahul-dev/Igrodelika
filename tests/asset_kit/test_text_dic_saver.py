import pytest

from asset_kit.io.text_dic_loader import TextDicLoader
from asset_kit.io.text_dic_saver import TextDicSaver


def _roundtrip(tmp_path, data, strip_quotes=True):
    """Save -> Load -> return loaded data."""
    f = tmp_path / "roundtrip.txt"
    TextDicSaver.save(data, f)
    return TextDicLoader.load(f, strip_quotes=strip_quotes)


# --------------------------------------------------------------------------- #
#  Базовый round-trip
# --------------------------------------------------------------------------- #

def test_save_and_load_consistency(tmp_path):
    """Round-trip: сохранение сложного словаря и загрузка обратно."""
    test_file = tmp_path / "saved_config.txt"

    original_data = {
        "app": {
            "settings": {
                "theme": "dark",
                "enabled": True,
                "coordinates": [55.75, 37.61],
            },
            "description": "Hello World\n    Indented text line\nEnd",
            "custom_logic": "{{\nif x > 0:\n    print(\"Ok\")\n}}",
            "map_grid": [
                [0, 0, 0],
                [0, 0, 0],
                [1, 1, 1],
            ],
        }
    }

    TextDicSaver.save(original_data, test_file)
    loaded_data = TextDicLoader.load(test_file)

    assert loaded_data["app"]["settings"]["theme"] == "dark"
    assert loaded_data["app"]["settings"]["enabled"] is True
    assert loaded_data["app"]["settings"]["coordinates"] == [55.75, 37.61]
    # БЕЗ strip('\n') — сейвер пишет встык, лоадер возвращает встык
    assert loaded_data["app"]["description"] == original_data["app"]["description"]
    assert loaded_data["app"]["custom_logic"] == original_data["app"]["custom_logic"]
    assert loaded_data["app"]["map_grid"] == original_data["app"]["map_grid"]


# --------------------------------------------------------------------------- #
#  Скаляры
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("value", [
    0, 42, -7, 3.14, -0.5, 1e-05,
    True, False, None,
    "hello", "hello world", "",
])
def test_roundtrip_scalars(tmp_path, value):
    """Простые скаляры."""
    data = {"k": value}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["k"] == value


# --------------------------------------------------------------------------- #
#  Строки
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("value", [
    "simple",
    "with spaces",
    "with # hash",
    "#fff",                 # строка, начинающаяся с # (не цвет)
    "#ff0000",              # строка, выглядящая как hex (не цвет)
    'with "double" quotes',
    "with 'single' quotes",
    'both \'single\' and "double"',
    "line1\nline2\nline3",
    "trailing newline\n",
    "\nleading newline",
    "a" * 100,              # длинная строка
    "  padded  ",
])
def test_roundtrip_strings(tmp_path, value):
    """Строки разных видов."""
    data = {"k": value}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["k"] == value


def test_roundtrip_string_starting_with_hash_is_string(tmp_path):
    """'#fff' — строка, а не hex-цвет (сейвер пишет через ''' ''')."""
    data = {"color_name": "#fff"}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["color_name"] == "#fff"
    assert isinstance(loaded["color_name"], str)


# --------------------------------------------------------------------------- #
#  Код-слоты
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("value", [
    "{{}}",
    "{{ x }}",
    "{{\nif x > 0:\n    print(\"Ok\")\n}}",
    "{{ {'a': {'b': 1}} }}",
    "{{ # comment inside\nx = 1\n}}",
])
def test_roundtrip_code_slots(tmp_path, value):
    """{{ ... }} — слот кода."""
    data = {"k": value}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["k"] == value


@pytest.mark.parametrize("value", [
    "'{{ x }}'",
    '"{{ y }}"',
    "'{{ if x: pass }}'",
])
def test_roundtrip_quoted_code(tmp_path, value):
    """'{{ }}' / "{{ }}" — текст-кода с кавычками-маркерами."""
    data = {"k": value}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["k"] == value


# --------------------------------------------------------------------------- #
#  Цвета (tuple float 0.0-1.0)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("color", [
    (1.0, 0.0, 0.0, 1.0),          # red
    (0.0, 1.0, 0.0, 1.0),          # green
    (0.0, 0.0, 1.0, 1.0),          # blue
    (0.0, 0.0, 0.0, 0.0),          # transparent
    (1.0, 1.0, 1.0, 1.0),          # white
    (0.5, 0.5, 0.5, 1.0),          # gray
    (1.0, 0.5, 0.25, 0.75),        # arbitrary
])
def test_roundtrip_colors(tmp_path, color):
    """Кортеж (r, g, b, a) float 0.0-1.0 -> "#rrggbbaa" -> кортеж."""
    data = {"color": color}
    loaded = _roundtrip(tmp_path, data)
    assert isinstance(loaded["color"], tuple)
    assert loaded["color"] == pytest.approx(color, abs=1/255)


# --------------------------------------------------------------------------- #
#  Размерности (number, unit)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("dim", [
    (100, 'dp'),
    (50, '%'),
    (2, 'em'),
    (2.5, 'rem'),
    (-10, 'dp'),
    (0, 'px'),
    (1.5, 'vh'),
])
def test_roundtrip_dimensions(tmp_path, dim):
    """(number, unit) -> "100dp" -> (number, unit)."""
    data = {"size": dim}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["size"] == dim


# --------------------------------------------------------------------------- #
#  Списки и матрицы
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("lst", [
    [],
    [1],
    [1, 2, 3],
    [1.5, 2.5, 3.5],
    ["a", "b", "c"],
    [1, "two", 3.0, True, None],
    [[1, 2], [3, 4]],
    [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
    [[[1, 2], [3, 4]], [[5, 6], [7, 8]]],   # 3D
])
def test_roundtrip_lists(tmp_path, lst):
    """Списки разной вложенности."""
    data = {"k": lst}
    loaded = _roundtrip(tmp_path, data)
    assert loaded["k"] == lst


# --------------------------------------------------------------------------- #
#  Вложенность / структура
# --------------------------------------------------------------------------- #

def test_roundtrip_nested(tmp_path):
    """Глубокая вложенность."""
    data = {
        "app": {
            "window": {
                "size": (800, 'px'),
                "title": "Main",
                "bg": (0.1, 0.2, 0.3, 1.0),
            },
            "widgets": [
                {"name": "btn1", "color": (1.0, 0.0, 0.0, 1.0)},
                {"name": "btn2", "color": (0.0, 1.0, 0.0, 1.0)},
            ],
        }
    }
    loaded = _roundtrip(tmp_path, data)

    assert loaded["app"]["window"]["size"] == (800, 'px')
    assert loaded["app"]["window"]["title"] == "Main"
    assert loaded["app"]["window"]["bg"] == pytest.approx((0.1, 0.2, 0.3, 1.0), abs=1/255)
    assert len(loaded["app"]["widgets"]) == 2
    assert loaded["app"]["widgets"][0]["name"] == "btn1"


def test_roundtrip_empty_dict(tmp_path):
    """Пустой словарь."""
    data = {}
    loaded = _roundtrip(tmp_path, data)
    assert loaded == {}


def test_roundtrip_empty_section(tmp_path):
    """Пустая секция (dict без ключей)."""
    data = {"empty": {}}
    loaded = _roundtrip(tmp_path, data)
    assert loaded == {"empty": {}}


# --------------------------------------------------------------------------- #
#  strip_quotes=False
# --------------------------------------------------------------------------- #

def test_roundtrip_preserved_quotes_strings(tmp_path):
    """strip_quotes=False — кавычки сохраняются (кроме {{ }} и цветов)."""
    data = {"k": "hello"}
    loaded = _roundtrip(tmp_path, data, strip_quotes=False)
    assert loaded["k"] == '"hello"'


def test_roundtrip_preserved_quotes_code_slot(tmp_path):
    """strip_quotes=False не влияет на {{ }}."""
    data = {"k": "{{ x }}"}
    loaded = _roundtrip(tmp_path, data, strip_quotes=False)
    assert loaded["k"] == "{{ x }}"