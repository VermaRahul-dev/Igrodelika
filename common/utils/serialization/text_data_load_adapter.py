from typing import Any, List


class TextDataLoadAdapter:
    """
    Base class for interceptor filters used during dict -> object conversion
    (see Dic2Object). Subclasses can override:

      - handle_dict(class_ref, data_dict) -> dict
            Whole-dict transformation before per-key processing.
            Called once per class instance (including nested).
            Use for: renaming groups of fields, injecting defaults,
            normalizing layout/size structures, etc.

      - handle(class_ref, key, value) -> (key, value, is_handled)
            Per-key transformation. Called for every key in data_dict.
            Return is_handled=True to stop further adapters for that key.
            Use for: field name mapping (aliases), value coercion,
            unit/color parsing, skipping or injecting specific keys.

    IMPORTANT — quote semantics after TextDicLoader:
        With strip_quotes=True (default), ordinary strings are already
        unquoted. Code markers are preserved as semantic prefixes:
            "{{ ... }}"    -> code slot
            "'{{ ... }}'"  -> quoted code (single)
            '"{{ ... }}"'  -> quoted code (double)
        Helpers below never strip code markers.


    ================================================================
    EXAMPLE 1 — per-key alias mapping
    ================================================================

        class FieldMappingHandler(TextDataLoadAdapter):
            '''
            Maps legacy config keys to Python __init__ parameter names.

            Config file:
                widget:
                    full_name: "Ivan"     # -> name
                    years_old: 25         # -> age

            Python class:
                class Person:
                    def __init__(self, name: str = "", age: int = 0): ...
            '''

            ALIASES = {
                "full_name": "name",
                "years_old": "age",
            }

            def handle(self, class_ref, key, value):
                if key in self.ALIASES:
                    return self.ALIASES[key], value, True
                return key, value, False

        # Usage:
        #   Dic2Object.from_dict(data, Person, handlers=[FieldMappingHandler()])


    ================================================================
    EXAMPLE 2 — whole-dict transformation for a specific class
    ================================================================

        class LayoutSizeHandler(TextDataLoadAdapter):
            '''
            Normalizes layout size: if both width and height are given,
            packs them into a single `size` tuple (width, height).

            Config file:
                widget:
                    width: 100dp
                    height: 50dp

            Python class:
                class Widget:
                    def __init__(self, size=None): ...
            '''

            def __init__(self):
                super().__init__(target_classes=[Widget])  # only for Widget

            def _process_dict(self, class_ref, data_dict):
                if "width" in data_dict and "height" in data_dict:
                    data_dict = dict(data_dict)
                    w = data_dict.pop("width")
                    h = data_dict.pop("height")
                    data_dict["size"] = (w, h)
                return data_dict

        # Usage:
        #   Dic2Object.from_dict(data, Widget, handlers=[LayoutSizeHandler()])


    ================================================================
    EXAMPLE 3 — value coercion using helpers
    ================================================================

        class DimensionHandler(TextDataLoadAdapter):
            '''
            Converts raw strings like "50%" or "100dp" into (number, unit)
            tuples. Skips values that are not dimension-like.

            Config file:
                widget:
                    width: 100dp
                    opacity: 50%

            Python class:
                class Widget:
                    def __init__(self, width=None, opacity=None): ...
            '''

            UNITS = {"dp", "px", "pt", "em", "rem", "%", "vh", "vw"}

            def handle(self, class_ref, key, value):
                if not isinstance(value, str):
                    return key, value, False
                s = value.strip()
                # respect code markers and quoted strings
                if self.is_string_literal(s) or s.startswith("{{"):
                    return key, value, False
                for unit in self.UNITS:
                    if s.endswith(unit):
                        num = s[:-len(unit)].strip()
                        try:
                            num_val = float(num) if "." in num else int(num)
                        except ValueError:
                            return key, value, False
                        return key, (num_val, unit), True
                return key, value, False

        # Usage:
        #   Dic2Object.from_dict(data, Widget, handlers=[DimensionHandler()])


    ================================================================
    EXAMPLE 4 — conditional injection
    ================================================================

        class DefaultsHandler(TextDataLoadAdapter):
            '''
            Injects default values for missing keys before object creation.

            Config file:
                widget:
                    title: "Hello"

            Python class:
                class Widget:
                    def __init__(self, title="", visible=True, color=(1,1,1,1)): ...
            '''

            def __init__(self):
                super().__init__(target_classes=[Widget])

            def _process_dict(self, class_ref, data_dict):
                data_dict = dict(data_dict)
                data_dict.setdefault("visible", True)
                data_dict.setdefault("color", (1.0, 1.0, 1.0, 1.0))
                return data_dict


    ================================================================
    EXAMPLE 5 — combining multiple adapters
    ================================================================

        Dic2Object.from_dict(
            data,
            Widget,
            handlers=[
                FieldMappingHandler(),     # rename keys first
                LayoutSizeHandler(),       # pack width/height -> size
                DimensionHandler(),        # coerce "50%" -> (50, '%')
                DefaultsHandler(),         # inject defaults
            ],
        )
    """

    def __init__(self, target_classes: List[Any] = None):
        self.target_classes = target_classes if target_classes is not None else []

    # ------------------------------------------------------------------ #
    #  Dispatchers (override _process_dict / handle in subclasses)
    # ------------------------------------------------------------------ #

    def handle_dict(self, class_ref: Any, data_dict: dict) -> dict:
        """
        Whole-dict dispatcher. Applies only if class_ref is a subclass of
        any class in target_classes (or target_classes is empty -> always skip).
        """
        is_allowed = False
        for allowed_class in self.target_classes:
            try:
                if issubclass(class_ref, allowed_class):
                    is_allowed = True
                    break
            except TypeError:
                # allowed_class is not a class — skip (no __name__ fallback)
                continue

        if not is_allowed:
            return data_dict

        return self._process_dict(class_ref, data_dict)

    def _process_dict(self, class_ref: Any, data_dict: dict) -> dict:
        """Override in subclasses to transform the whole dict."""
        return data_dict

    def handle(self, class_ref: Any, key: str, value: Any) -> tuple:
        """
        Per-key dispatcher. Default implementation is a no-op.
        Override in subclasses. Returns (key, value, is_handled).
        """
        return key, value, False

    # ------------------------------------------------------------------ #
    #  Helpers (quote / marker detection)
    # ------------------------------------------------------------------ #

    @staticmethod
    def is_string_literal(val: Any) -> bool:
        """
        True if value is a plain quoted string ('...' or "...").
        Returns False for code markers '{{ ... }}' / "{{ ... }}".
        """
        if not isinstance(val, str):
            return False
        s = val.strip()
        if s.startswith("'{{") or s.startswith('"{{'):
            return False
        return (s.startswith('"') and s.endswith('"')) or \
               (s.startswith("'") and s.endswith("'"))

    @staticmethod
    def is_multiline_literal(val: Any) -> bool:
        """
        True if value is wrapped in triple quotes (''' ... ''' or \"\"\" ... \"\"\").
        Requires exactly two occurrences of the marker.
        """
        if not isinstance(val, str):
            return False
        s = val.strip()
        for marker in ("'''", '"""'):
            if s.startswith(marker) and s.endswith(marker) and s.count(marker) == 2:
                return True
        return False

    @staticmethod
    def strip_literal_quotes(val: Any) -> Any:
        """
        Strips single/double/triple quotes from a string literal.
        Does NOT touch code markers '{{ ... }}' / "{{ ... }}".
        """
        if not isinstance(val, str):
            return val
        s = val.strip()
        if TextDataLoadAdapter.is_multiline_literal(s):
            return s[3:-3]
        if TextDataLoadAdapter.is_string_literal(s):
            return s[1:-1]
        return val

    @staticmethod
    def is_variable_reference(val: Any) -> bool:
        """
        True if value looks like a bare identifier (no quotes, no code markers).

        NOTE: reliable only when TextDicLoader used strip_quotes=False.
        With strip_quotes=True (default), 'red' and '"red"' are both returned
        as 'red' by the loader and cannot be distinguished here.
        """
        if not isinstance(val, str):
            return False
        s = val.strip()
        if not s:
            return False
        if s.startswith(('"', "'", "{{")):
            return False
        if s.endswith(('"', "'", "}}")):
            return False
        return True