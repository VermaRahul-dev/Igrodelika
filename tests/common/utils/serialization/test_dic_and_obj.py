from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Union

import pytest

from common.utils.serialization.dic_2_object import Dic2Object
from common.utils.serialization.object_2_dic import Object2Dic
from common.utils.serialization.schema_generator import SchemaGenerator
from common.utils.serialization.text_data_load_adapter import TextDataLoadAdapter

# =========================================================================== #
#  Module-level test classes
# =========================================================================== #

class Simple:
    def __init__(self, name: str = "", age: int = 0):
        self.name = name
        self.age = age


class Alt:
    def __init__(self, name: str = ""):
        self.name = name


class WithNested:
    def __init__(self, title: str = "", child: Simple = None):
        self.title = title
        self.child = child


class WithNestedKid:
    def __init__(self, title: str = "", kid: Simple = None):
        self.title = title
        self.kid = kid


class WithList:
    def __init__(self, items: List[Simple] = None):
        self.items = items or []


class WithOptional:
    def __init__(self, child: Optional[Simple] = None):
        self.child = child


class WithUnion:
    def __init__(self, child: Union[Simple, None] = None):
        self.child = child


class WithDict:
    def __init__(self, mapping: Dict[str, Simple] = None):
        self.mapping = mapping or {}


class WithSet:
    def __init__(self, tags: Set[Simple] = None):
        self.tags = tags or set()


class InheritedInit(Simple):
    pass


class WithSlots:
    __slots__ = ('a', 'b', '_private')

    def __init__(self, a=0, b=0):
        self.a = a
        self.b = b
        self._private = "hidden"


@dataclass
class DataCls:
    name: str = ""
    age: int = 0


class A:
    def __init__(self, b: "B" = None):
        self.b = b


class B:
    def __init__(self, a: "A" = None):
        self.a = a


# =========================================================================== #
#  Adapters (all inherit from TextDataLoadAdapter)
# =========================================================================== #

class UpperAdapter(TextDataLoadAdapter):
    """Whole-dict: uppercase all string values (only for Simple and subclasses)."""
    def __init__(self):
        super().__init__(target_classes=[Simple])

    def _process_dict(self, class_ref, data_dict):
        return {k: (v.upper() if isinstance(v, str) else v) for k, v in data_dict.items()}

class RenameAdapter(TextDataLoadAdapter):
    """Per-key: rename 'full_name' -> 'name'."""
    def handle(self, class_ref, key, value):
        if key == "full_name":
            return "name", value, True
        return key, value, False


class IntToStringAdapter(TextDataLoadAdapter):
    """Per-key: transform 'age' int -> string."""
    def handle(self, class_ref, key, value):
        if key == "age" and isinstance(value, int):
            return key, f"age={value}", True
        return key, value, False


class ChildToKidAdapter(TextDataLoadAdapter):
    """Per-key: rename 'child' -> 'kid' (for WithNestedKid)."""
    def handle(self, class_ref, key, value):
        if key == "child":
            return "kid", value, True
        return key, value, False


# =========================================================================== #
#  Dic2Object: базовые сценарии
# =========================================================================== #

def test_dic2object_simple():
    data = {"name": "Ivan", "age": 25}
    obj = Dic2Object.from_dict(data, Simple)
    assert isinstance(obj, Simple)
    assert obj.name == "Ivan"
    assert obj.age == 25


def test_dic2object_nested():
    data = {"title": "Parent", "child": {"name": "Kid", "age": 5}}
    obj = Dic2Object.from_dict(data, WithNested)
    assert isinstance(obj.child, Simple)
    assert obj.child.name == "Kid"


def test_dic2object_list_of_nested():
    data = {"items": [{"name": "A", "age": 1}, {"name": "B", "age": 2}]}
    obj = Dic2Object.from_dict(data, WithList)
    assert len(obj.items) == 2
    assert all(isinstance(i, Simple) for i in obj.items)


def test_dic2object_empty_list():
    obj = Dic2Object.from_dict({"items": []}, WithList)
    assert obj.items == []


def test_dic2object_optional_nested():
    obj = Dic2Object.from_dict({"child": {"name": "Kid"}}, WithOptional)
    assert isinstance(obj.child, Simple)


def test_dic2object_optional_none():
    obj = Dic2Object.from_dict({"child": None}, WithOptional)
    assert obj.child is None


def test_dic2object_union_nested():
    obj = Dic2Object.from_dict({"child": {"name": "Kid"}}, WithUnion)
    assert isinstance(obj.child, Simple)


def test_dic2object_dict_of_nested():
    data = {"mapping": {"a": {"name": "A"}, "b": {"name": "B"}}}
    obj = Dic2Object.from_dict(data, WithDict)
    assert isinstance(obj.mapping["a"], Simple)
    assert obj.mapping["a"].name == "A"
    assert isinstance(obj.mapping["b"], Simple)


def test_dic2object_set_of_nested():
    data = {"tags": [{"name": "t1"}, {"name": "t2"}]}
    obj = Dic2Object.from_dict(data, WithSet)
    assert isinstance(obj.tags, set)
    assert len(obj.tags) == 2
    assert all(isinstance(t, Simple) for t in obj.tags)


# =========================================================================== #
#  Dic2Object: схема
# =========================================================================== #

def test_dic2object_schema_overrides_hint():
    data = {"child": {"name": "X"}}
    schema = {"child": "Alt"}
    obj = Dic2Object.from_dict(data, WithNested, schema=schema)
    assert isinstance(obj.child, Alt)


def test_dic2object_schema_by_current_key():
    data = {"child": {"name": "X"}}
    schema = {"child": "Alt"}
    obj = Dic2Object.from_dict(
        data, WithNestedKid, schema=schema, handlers=[ChildToKidAdapter()]
    )
    assert isinstance(obj.kid, Alt)
    assert obj.kid.name == "X"


# =========================================================================== #
#  Dic2Object: адаптеры (все — подклассы TextDataLoadAdapter)
# =========================================================================== #

def test_dic2object_handle_dict_adapter():
    data = {"name": "ivan", "age": 25}
    obj = Dic2Object.from_dict(data, Simple, handlers=[UpperAdapter()])
    assert obj.name == "IVAN"


def test_dic2object_handle_adapter_renames():
    data = {"full_name": "Ivan"}
    obj = Dic2Object.from_dict(data, Simple, handlers=[RenameAdapter()])
    assert obj.name == "Ivan"


def test_dic2object_handle_adapter_transforms():
    data = {"name": "Ivan", "age": 25}
    obj = Dic2Object.from_dict(data, Simple, handlers=[IntToStringAdapter()])
    assert obj.age == "age=25"


# =========================================================================== #
#  Dic2Object: код-маркеры
# =========================================================================== #

def test_dic2object_preserves_quoted_code_markers():
    class WithCode:
        def __init__(self, on_click: str = "", on_hover: str = ""):
            self.on_click = on_click
            self.on_hover = on_hover

    data = {"on_click": "'{{ print(1) }}'", "on_hover": '"{{ highlight() }}"'}
    obj = Dic2Object.from_dict(data, WithCode)
    assert obj.on_click == "'{{ print(1) }}'"
    assert obj.on_hover == '"{{ highlight() }}"'


def test_dic2object_preserves_code_slot():
    class WithSlot:
        def __init__(self, on_down: str = ""):
            self.on_down = on_down

    obj = Dic2Object.from_dict({"on_down": "{{\n}}"}, WithSlot)
    assert obj.on_down == "{{\n}}"


# =========================================================================== #
#  Dic2Object: kwargs
# =========================================================================== #

def test_dic2object_filters_extra_keys():
    obj = Dic2Object.from_dict({"name": "Ivan", "unknown": "x"}, Simple)
    assert obj.name == "Ivan"
    assert not hasattr(obj, "unknown")


def test_dic2object_inherited_init():
    obj = Dic2Object.from_dict({"name": "Ivan", "age": 25}, InheritedInit)
    assert obj.name == "Ivan"
    assert obj.age == 25


def test_dic2object_class_with_kwargs():
    class WithKwargs:
        def __init__(self, **kwargs):
            self.data = kwargs

    obj = Dic2Object.from_dict({"a": 1, "b": 2}, WithKwargs)
    assert obj.data == {"a": 1, "b": 2}


# =========================================================================== #
#  Dic2Object: защита
# =========================================================================== #

def test_dic2object_rejects_dunder_class_name():
    obj = Dic2Object.from_dict(
        {"child": {"name": "X"}}, WithNested, schema={"child": "__class__"}
    )
    assert isinstance(obj.child, Simple)
    assert not isinstance(obj.child, type)


def test_dic2object_rejects_private_class_name():
    obj = Dic2Object.from_dict(
        {"child": {"name": "X"}}, WithNested, schema={"child": "_private"}
    )
    assert isinstance(obj.child, Simple)


def test_dic2object_unknown_class_name():
    obj = Dic2Object.from_dict(
        {"child": {"name": "X"}}, WithNested, schema={"child": "DoesNotExist"}
    )
    assert isinstance(obj.child, Simple)


def test_from_dict_rejects_string():
    with pytest.raises(TypeError):
        Dic2Object.from_dict({}, "Simple")


def test_from_dict_rejects_instance():
    with pytest.raises(TypeError):
        Dic2Object.from_dict({}, Simple())


# =========================================================================== #
#  SchemaGenerator
# =========================================================================== #

def test_schema_generator_simple():
    assert SchemaGenerator.generate(WithNested) == {"child": "Simple"}


def test_schema_generator_list():
    assert SchemaGenerator.generate(WithList) == {"items": "Simple"}


def test_schema_generator_optional():
    assert SchemaGenerator.generate(WithOptional) == {"child": "Simple"}


def test_schema_generator_union():
    assert SchemaGenerator.generate(WithUnion) == {"child": "Simple"}


def test_schema_generator_dict():
    assert SchemaGenerator.generate(WithDict) == {"mapping": "Simple"}


def test_schema_generator_set():
    assert SchemaGenerator.generate(WithSet) == {"tags": "Simple"}


def test_schema_generator_skips_builtins():
    class WithPrimitives:
        def __init__(self, a: int = 0, b: str = "", c: float = 0.0, d: bool = False):
            pass

    assert SchemaGenerator.generate(WithPrimitives) == {}


def test_schema_generator_recursion_guard():
    schema = SchemaGenerator.generate(A)
    assert "b" in schema


def test_schema_generator_inherited_init():
    assert SchemaGenerator.generate(InheritedInit) == {}


# =========================================================================== #
#  Object2Dic
# =========================================================================== #

def test_object2dic_simple():
    obj = Simple(name="Ivan", age=25)
    assert Object2Dic.to_dict(obj) == {"name": "Ivan", "age": 25}


def test_object2dic_nested():
    obj = WithNested(title="P", child=Simple(name="K", age=5))
    assert Object2Dic.to_dict(obj) == {"title": "P", "child": {"name": "K", "age": 5}}


def test_object2dic_list():
    obj = WithList(items=[Simple(name="A"), Simple(name="B")])
    data = Object2Dic.to_dict(obj)
    assert isinstance(data["items"], list)
    assert data["items"][0]["name"] == "A"


def test_object2dic_tuple_preserved():
    obj = Simple(name="Ivan")
    obj.coords = (1, 2, 3)
    data = Object2Dic.to_dict(obj)
    assert data["coords"] == (1, 2, 3)
    assert isinstance(data["coords"], tuple)


def test_object2dic_private_skipped():
    obj = WithSlots(a=1, b=2)
    data = Object2Dic.to_dict(obj)
    assert "_private" not in data
    assert data == {"a": 1, "b": 2}


def test_object2dic_dataclass():
    obj = DataCls(name="Ivan", age=25)
    assert Object2Dic.to_dict(obj) == {"name": "Ivan", "age": 25}


def test_object2dic_slots():
    obj = WithSlots(a=10, b=20)
    assert Object2Dic.to_dict(obj) == {"a": 10, "b": 20}


def test_object2dic_primitives():
    assert Object2Dic.to_dict(42) == 42
    assert Object2Dic.to_dict("hello") == "hello"
    assert Object2Dic.to_dict(None) is None
    assert Object2Dic.to_dict(True) is True


def test_object2dic_dict():
    data = {"a": Simple(name="X"), "b": [1, 2, 3]}
    assert Object2Dic.to_dict(data) == {"a": {"name": "X", "age": 0}, "b": [1, 2, 3]}


# =========================================================================== #
#  Round-trip
# =========================================================================== #

def test_roundtrip_simple():
    original = Simple(name="Ivan", age=25)
    restored = Dic2Object.from_dict(Object2Dic.to_dict(original), Simple)
    assert restored.name == original.name
    assert restored.age == original.age


def test_roundtrip_nested():
    original = WithNested(title="P", child=Simple(name="K", age=5))
    restored = Dic2Object.from_dict(Object2Dic.to_dict(original), WithNested)
    assert restored.title == "P"
    assert restored.child.name == "K"


def test_roundtrip_list():
    original = WithList(items=[Simple(name="A"), Simple(name="B")])
    restored = Dic2Object.from_dict(Object2Dic.to_dict(original), WithList)
    assert len(restored.items) == 2
    assert restored.items[0].name == "A"


def test_roundtrip_dataclass():
    original = DataCls(name="Ivan", age=25)
    restored = Dic2Object.from_dict(Object2Dic.to_dict(original), DataCls)
    assert restored.name == "Ivan"
    assert restored.age == 25


def test_roundtrip_quoted_code_preserved():
    class WithCode:
        def __init__(self, on_click: str = "", on_hover: str = ""):
            self.on_click = on_click
            self.on_hover = on_hover

    original = WithCode(on_click="'{{ x }}'", on_hover='"{{ y }}"')
    restored = Dic2Object.from_dict(Object2Dic.to_dict(original), WithCode)
    assert restored.on_click == "'{{ x }}'"
    assert restored.on_hover == '"{{ y }}"'