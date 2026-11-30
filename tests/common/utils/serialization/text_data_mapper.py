import json

import pytest

from common.utils.serialization import TextDataMapper


class Simple:
    def __init__(self, name: str = "", age: int = 0):
        self.name = name
        self.age = age


class Container:
    def __init__(self, child: Simple = None):
        self.child = child


class Alt:
    def __init__(self, name: str = ""):
        self.name = name


# --------------------------------------------------------------------------- #
#  flatten / unflatten
# --------------------------------------------------------------------------- #

def test_flatten_dict():
    d = {"a": {"b": "x", "c": {"d": "y"}}, "e": "z"}
    flat = TextDataMapper.flatten_dict(d)
    assert flat == {"a.b": "x", "a.c.d": "y", "e": "z"}


def test_flatten_empty():
    assert TextDataMapper.flatten_dict({}) == {}


def test_unflatten_dict():
    flat = {"a.b": "x", "a.c.d": "y", "e": "z"}
    d = TextDataMapper.unflatten_dict(flat)
    assert d == {"a": {"b": "x", "c": {"d": "y"}}, "e": "z"}


def test_roundtrip_flatten_unflatten():
    original = {"a": {"b": "x", "c": {"d": "y"}}, "e": "z"}
    assert TextDataMapper.unflatten_dict(TextDataMapper.flatten_dict(original)) == original


# --------------------------------------------------------------------------- #
#  txt <-> dict
# --------------------------------------------------------------------------- #

def test_txt_to_dict():
    txt = 'title: "Hello"\ncount: 5\n'
    d = TextDataMapper.txt_to_dict(txt)
    assert d == {"title": "Hello", "count": 5}


def test_dict_to_txt():
    d = {"title": "Hello"}
    txt = TextDataMapper.dict_to_txt(d)
    assert 'title: "Hello"' in txt


def test_roundtrip_txt_dict():
    txt = 'title: "Hello"\ncount: 5\n'
    d = TextDataMapper.txt_to_dict(txt)
    txt2 = TextDataMapper.dict_to_txt(d)
    d2 = TextDataMapper.txt_to_dict(txt2)
    assert d == d2


# --------------------------------------------------------------------------- #
#  load_dict / save_dict
# --------------------------------------------------------------------------- #

def test_load_save_dict(tmp_path):
    f = tmp_path / "test.txt"
    data = {"title": "X", "count": 5}
    TextDataMapper.save_dict(data, f)
    assert f.exists()
    loaded = TextDataMapper.load_dict(f)
    assert loaded == data


def test_load_dict_nonexistent():
    with pytest.raises(FileNotFoundError):
        TextDataMapper.load_dict("/nonexistent/path.txt")


def test_load_dict_strip_quotes_false(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text('title: "Hello"\n', encoding="utf-8")
    d = TextDataMapper.load_dict(f, strip_quotes=False)
    assert d["title"] == '"Hello"'


def test_save_dict_with_indent(tmp_path):
    f = tmp_path / "test.txt"
    data = {"root": {"a": 1, "b": 2}}
    TextDataMapper.save_dict(data, f, indent_level=0, indent_size=2)
    content = f.read_text(encoding="utf-8")
    # with indent_size=2, nested lines have 2 spaces
    assert "  a: 1" in content
    assert "  b: 2" in content


# --------------------------------------------------------------------------- #
#  dict <-> object
# --------------------------------------------------------------------------- #

def test_dict_to_object():
    data = {"name": "Ivan", "age": 25}
    obj = TextDataMapper.dict_to_object(data, Simple)
    assert isinstance(obj, Simple)
    assert obj.name == "Ivan"
    assert obj.age == 25


def test_object_to_dict():
    obj = Simple(name="Ivan", age=25)
    data = TextDataMapper.object_to_dict(obj)
    assert data == {"name": "Ivan", "age": 25}


def test_generate_schema():
    schema = TextDataMapper.generate_schema(Container)
    assert schema == {"child": "Simple"}


# --------------------------------------------------------------------------- #
#  Combo: load_to_object / save_from_object
# --------------------------------------------------------------------------- #

def test_load_to_object(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text('name: "Ivan"\nage: 25\n', encoding="utf-8")
    obj = TextDataMapper.load_to_object(f, Simple)
    assert isinstance(obj, Simple)
    assert obj.name == "Ivan"
    assert obj.age == 25


def test_load_to_object_with_schema(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text('child:\n    name: "X"\n', encoding="utf-8")
    obj = TextDataMapper.load_to_object(f, Container, schema={"child": "Alt"})
    assert isinstance(obj.child, Alt)
    assert obj.child.name == "X"


def test_load_to_object_nested(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text(
        'child:\n'
        '    name: "Kid"\n'
        '    age: 5\n',
        encoding="utf-8"
    )
    obj = TextDataMapper.load_to_object(f, Container)
    assert isinstance(obj.child, Simple)
    assert obj.child.name == "Kid"
    assert obj.child.age == 5


def test_save_from_object(tmp_path):
    obj = Simple(name="Ivan", age=25)
    f = tmp_path / "test.txt"
    TextDataMapper.save_from_object(obj, f)
    assert f.exists()
    loaded = TextDataMapper.load_dict(f)
    assert loaded == {"name": "Ivan", "age": 25}


def test_load_to_object_roundtrip(tmp_path):
    original = Simple(name="Ivan", age=25)
    f = tmp_path / "test.txt"
    TextDataMapper.save_from_object(original, f)
    restored = TextDataMapper.load_to_object(f, Simple)
    assert restored.name == original.name
    assert restored.age == original.age


# --------------------------------------------------------------------------- #
#  File converters: json <-> txt
# --------------------------------------------------------------------------- #

def test_json_to_txt(tmp_path):
    src = tmp_path / "src.json"
    src.write_text(json.dumps({"title": "Hello", "count": 5}), encoding="utf-8")
    dst = tmp_path / "dst.txt"
    TextDataMapper.json_to_txt(src, dst)
    assert dst.exists()
    loaded = TextDataMapper.load_dict(dst)
    assert loaded == {"title": "Hello", "count": 5}


def test_json_to_txt_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        TextDataMapper.json_to_txt("/nonexistent.json", tmp_path / "out.txt")


def test_txt_to_json(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text('title: "Hello"\ncount: 5\n', encoding="utf-8")
    dst = tmp_path / "dst.json"
    TextDataMapper.txt_to_json(src, dst)
    assert dst.exists()
    with open(dst, encoding="utf-8") as f:
        data = json.load(f)
    assert data == {"title": "Hello", "count": 5}


def test_txt_to_json_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        TextDataMapper.txt_to_json("/nonexistent.txt", tmp_path / "out.json")