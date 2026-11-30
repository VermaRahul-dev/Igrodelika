import inspect
import sys
from typing import Any, List, Union, get_args, get_origin, get_type_hints

from .text_data_load_adapter import TextDataLoadAdapter


class Dic2Object:
    """
    Converts a nested dict (from TextDicLoader) into Python objects,
    using type hints and optional schema/adapters.
    """

    @staticmethod
    def _get_class_by_name(class_name: str, context_class: Any) -> Any:
        """Looks up a class by name in the same module where context_class is defined."""
        if not class_name or not isinstance(class_name, str):
            return None
        # Reject dunder / private / non-identifier names — defense against __class__, __dict__, etc.
        if not class_name.isidentifier() or class_name.startswith('_'):
            return None
        try:
            target_module = sys.modules[context_class.__module__]
        except (KeyError, AttributeError):
            return None
        return getattr(target_module, class_name, None)

    @staticmethod
    def _unwrap_type(annotation: Any) -> Any:
        """Extracts inner class from List[X], Optional[X], Union[X, None], dict[str, X], set[X]."""
        origin = get_origin(annotation)
        args = get_args(annotation)

        if origin is Union:
            valid_args = [a for a in args if a is not type(None)]
            if valid_args:
                return Dic2Object._unwrap_type(valid_args[0])
            return annotation

        if origin is list and args:
            return Dic2Object._unwrap_type(args[0])

        if origin is dict and len(args) == 2:
            # dict[str, X] -> X (value type; key is usually str)
            return Dic2Object._unwrap_type(args[1])

        if origin is set and args:
            return Dic2Object._unwrap_type(args[0])

        if origin is tuple and args:
            # tuple[X, ...] or tuple[X, Y] -> first non-None
            for a in args:
                if a is not Ellipsis:
                    return Dic2Object._unwrap_type(a)
            return annotation

        if isinstance(annotation, tuple) and annotation:
            return Dic2Object._unwrap_type(annotation[0])

        return annotation

    @classmethod
    def _create_object(cls, class_ref: Any, data_dict: dict, schema: dict,
                   adapters: List[TextDataLoadAdapter]) -> Any:
        """Recursively creates a class instance using schema, type hints, and adapters."""
        if not isinstance(data_dict, dict):
            return data_dict

        # 1. Dict-level adapters (e.g. LayoutSizeHandler) — may modify data_dict
        for adapter in adapters:
            data_dict = adapter.handle_dict(class_ref, data_dict)
            
        try:
            type_annotations = get_type_hints(class_ref.__init__)
        except Exception:
            try:
                type_annotations = get_type_hints(class_ref)
            except Exception:
                type_annotations = {}

        init_args = {}

        # 2. Per-key adapters, then nested object creation
        for raw_key, raw_value in data_dict.items():
            current_key = raw_key
            current_value = raw_value

            for adapter in adapters:
                
                processed_key, processed_value, is_handled = adapter.handle(
                        class_ref, current_key, current_value
                    )
                if is_handled:
                    current_key = processed_key
                    current_value = processed_value
                    break

            is_container = (
                isinstance(current_value, dict)
                or (isinstance(current_value, list)
                    and current_value
                    and all(isinstance(i, dict) for i in current_value))
            )

            if not is_container:
                init_args[current_key] = current_value
                continue

            # Resolve target class
            target_class = None
            ann = type_annotations.get(current_key, type_annotations.get(raw_key))
            origin = get_origin(ann) if ann is not None else None

            # Strategy A: schema (by raw_key, then by current_key)
            schema_value = schema.get(raw_key, schema.get(current_key))
            if isinstance(schema_value, str):
                target_class = cls._get_class_by_name(schema_value, class_ref)

            # Strategy B: type hints
            if not target_class and ann is not None:
                target_class = cls._unwrap_type(ann)

            if not target_class or not inspect.isclass(target_class):
                init_args[current_key] = current_value
                continue

            # Resolve nested schema
            nested_schema = schema.get(raw_key)
            if not isinstance(nested_schema, dict):
                nested_schema = schema.get(current_key)
            if not isinstance(nested_schema, dict):
                nested_schema = {}

            # Build nested objects depending on container type
            if origin is dict and isinstance(current_value, dict):
                # Dict[K, V] — objects for values
                init_args[current_key] = {
                    k: cls._create_object(target_class, v, nested_schema, adapters)
                    for k, v in current_value.items()
                }
            elif origin is set and isinstance(current_value, list):
                # Set[V] — objects, then set
                init_args[current_key] = {
                    cls._create_object(target_class, item, nested_schema, adapters)
                    for item in current_value
                }
            elif isinstance(current_value, list):
                # List[V]
                init_args[current_key] = [
                    cls._create_object(target_class, item, nested_schema, adapters)
                    for item in current_value
                ]
            else:
                # single nested dict
                init_args[current_key] = cls._create_object(
                    target_class, current_value, nested_schema, adapters
                )

        # 3. Filter unknown kwargs (use signature of the class, not __init__)
        try:
            sig = inspect.signature(class_ref)
            valid_params = sig.parameters
            has_kwargs = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in valid_params.values()
            )
            if not has_kwargs:
                init_args = {k: v for k, v in init_args.items() if k in valid_params}
        except (ValueError, TypeError):
            pass

        # Quoted code markers ("'{{...}}'" / '"{{...}}"') are semantic and must be preserved.

        return class_ref(**init_args)

    @classmethod
    def from_dict(cls, raw_dict: dict, root_class: Any, schema: dict = None,
                  handlers: List[TextDataLoadAdapter] = None) -> Any:
        """Main entry point. Converts a dictionary into Python objects."""
        if schema is None:
            schema = {}
        if handlers is None:
            handlers = []

        if not inspect.isclass(root_class):
            raise TypeError(
                f"root_class must be an actual Class object, got {type(root_class).__name__}"
            )

        return cls._create_object(root_class, raw_dict, schema, handlers)