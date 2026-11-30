from dataclasses import fields as dataclass_fields
from dataclasses import is_dataclass
from typing import Any


class Object2Dic:
    """
    Recursively converts Python class instances, lists, tuples and dicts
    into a clean nested dict, preserving sequence types.
    """

    @classmethod
    def to_dict(cls, obj: Any) -> Any:
        # Primitives
        if obj is None or isinstance(obj, (int, float, str, bool)):
            return obj

        # Preserve list / tuple
        if isinstance(obj, (list, tuple)):
            converted = [cls.to_dict(item) for item in obj]
            return type(obj)(converted)

        # dict
        if isinstance(obj, dict):
            return {k: cls.to_dict(v) for k, v in obj.items()}

        # dataclass (preferred path — respects declared fields only)
        if is_dataclass(obj) and not isinstance(obj, type):
            result = {}
            for f in dataclass_fields(obj):
                if f.name.startswith('_'):
                    continue
                result[f.name] = cls.to_dict(getattr(obj, f.name))
            return result

        # __slots__ (no __dict__)
        if hasattr(obj, '__slots__'):
            result = {}
            # Walk MRO to collect all slots
            for klass in type(obj).__mro__:
                slots = getattr(klass, '__slots__', ())
                if isinstance(slots, str):
                    slots = (slots,)
                for slot in slots:
                    if slot.startswith('_'):
                        continue
                    if hasattr(obj, slot):
                        result[slot] = cls.to_dict(getattr(obj, slot))
            if result:
                return result

        # Regular class with __dict__
        if hasattr(obj, '__dict__'):
            result = {}
            for key, value in vars(obj).items():
                if key.startswith('_'):
                    continue
                result[key] = cls.to_dict(value)
            return result

        # Fallback
        return str(obj)