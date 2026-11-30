import inspect
from typing import Any, Union, get_args, get_origin, get_type_hints


class SchemaGenerator:
    """
    Utility class that inspects Python classes and automatically generates
    structural schema dictionaries for Dic2Object based on Type Hints.

    Example:
        class LayoutParams:
            def __init__(self, size=None, pos=None): ...

        class UIWidget:
            def __init__(self, layout_params: LayoutParams = None, title: str = ""): ...

        schema = SchemaGenerator.generate(UIWidget)
        # -> {"layout_params": "LayoutParams"}
    """

    @staticmethod
    def _unwrap_class(annotation: Any) -> Any:
        """Extracts the raw inner class from List[X], Optional[X], Union[X, None], dict[str, X], set[X]."""
        origin = get_origin(annotation)
        args = get_args(annotation)

        if origin is Union:
            valid_args = [a for a in args if a is not type(None)]
            if valid_args:
                return SchemaGenerator._unwrap_class(valid_args[0])
            return annotation

        if origin is list and args:
            return SchemaGenerator._unwrap_class(args[0])

        if origin is dict and len(args) == 2:
            return SchemaGenerator._unwrap_class(args[1])

        if origin is set and args:
            return SchemaGenerator._unwrap_class(args[0])

        if origin is tuple and args:
            for a in args:
                if a is not Ellipsis:
                    return SchemaGenerator._unwrap_class(a)
            return annotation

        return annotation

    @classmethod
    def generate(cls, target_class: Any, visited=None) -> dict:
        """
        Recursively scans the __init__ constructor of a target class and extracts
        custom classes into a schema dict for Dic2Object.
        """
        if visited is None:
            visited = set()

        if not inspect.isclass(target_class) or target_class in visited:
            return {}
        visited.add(target_class)

        schema = {}
        try:
            type_annotations = get_type_hints(target_class.__init__)
        except Exception:
            try:
                type_annotations = get_type_hints(target_class)
            except Exception:
                return {}

        for key, annotation in type_annotations.items():
            if key == 'self':
                continue

            inner_class = cls._unwrap_class(annotation)

            # Skip builtins and typing specials
            if not inspect.isclass(inner_class):
                continue
            if inner_class.__module__ == 'builtins':
                continue
            if inner_class.__module__ == 'typing':
                continue

            schema[key] = inner_class.__name__

            # Recursion guard is handled via `visited`; nested schema merging is optional.
            # Dic2Object resolves nested schema via type hints as well, so we don't need
            # to inline it here. If you want full nested schema, uncomment:
            # nested_schema = cls.generate(inner_class, visited)
            # if nested_schema:
            #     schema[key] = {inner_class.__name__: nested_schema}

        return schema