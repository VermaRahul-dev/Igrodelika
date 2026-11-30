import logging
from pathlib import Path
from typing import Any, List, Optional

from .dic_2_object import Dic2Object
from .object_2_dic import Object2Dic
from .schema_generator import SchemaGenerator
from .text_data_load_adapter import TextDataLoadAdapter
from asset_kit.io.text_dic_loader import TextDicLoader
from ....asset_kit.io.text_dic_saver import TextDicSaver

logger = logging.getLogger(__name__)


class TextDataMapper:
    """
    A Facade class providing a unified, clean interface for loading, saving,
    and converting between custom text files, dictionaries, and Python objects.

    ===========================================================================
    USE CASE & ARCHITECTURE FLOW (HOW SCHEMAS & HANDLERS WORK TOGETHER):
    ===========================================================================

    1. YOUR TEXT DATA FILE (e.g., ui_layout.txt):
       --------------------------------------------
       MainWindow:
           title: "Game Menu"
           layout_data:
               size: 800px, 600px
               pos: 0, 0
       --------------------------------------------

    2. YOUR PYTHON DATA MODELS (WITH TYPE HINTS):
       --------------------------------------------
       class CustomLayout:
           def __init__(self, size=None, pos=None):
               self.size = size
               self.pos = pos

       class MainWindow:
           def __init__(self, layout_data: CustomLayout, title: str = ""):
               self.layout_data = layout_data
               self.title = title
       --------------------------------------------

    3. HOW THE MAPPER PROCESSES THIS VIA THE FACADE:
       --------------------------------------------
       from common.utils.serialization import TextDataMapper

       # SCENARIO A: AUTOMATIC SCHEMA GENERATION (Most common)
       window_obj = TextDataMapper.load_to_object("ui_layout.txt", root_class=MainWindow)

       # SCENARIO B: EXPLICIT SCHEMA OVERRIDE (Advanced)
       custom_schema = {"layout_data": "AdvancedLayout"}
       window_obj = TextDataMapper.load_to_object(
           file_path="ui_layout.txt",
           root_class=MainWindow,
           schema=custom_schema,
       )

       # SCENARIO C: INTEGRATING DICTIONARY PLUGINS/HANDLERS
       my_handlers = [LayoutSizeHandler(target_classes=[CustomLayout])]
       window_obj = TextDataMapper.load_to_object(
           file_path="ui_layout.txt",
           root_class=MainWindow,
           handlers=my_handlers,
       )
       --------------------------------------------
    """

    # ------------------------------------------------------------------ #
    #  Dict utilities
    # ------------------------------------------------------------------ #

    @classmethod
    def flatten_dict(cls, d: dict, parent_key: str = '', sep: str = '.') -> dict:
        """Flattens nested dict: {'a': {'b': 'x'}} -> {'a.b': 'x'}."""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(cls.flatten_dict(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)

    @classmethod
    def unflatten_dict(cls, d: dict, sep: str = '.') -> dict:
        """Unflattens dict: {'a.b': 'x'} -> {'a': {'b': 'x'}}."""
        result = {}
        for key, value in d.items():
            parts = key.split(sep)
            d_current = result
            for part in parts[:-1]:
                if part not in d_current:
                    d_current[part] = {}
                d_current = d_current[part]
            d_current[parts[-1]] = value
        return result

    # ------------------------------------------------------------------ #
    #  Text <-> dict
    # ------------------------------------------------------------------ #

    @classmethod
    def txt_to_dict(cls, text_content: str, strip_quotes: bool = True,
                    file_label: str = "String Stream") -> dict:
        """Parses any raw string text into a structured Python dictionary."""
        return TextDicLoader.txt_to_dict(
            text_content, strip_quotes=strip_quotes, file_label=file_label
        )

    @classmethod
    def dict_to_txt(cls, data: dict, indent_level: int = 0,
                    indent_size: int = 4) -> str:
        """Converts a nested dict into a custom indented text format."""
        return TextDicSaver.dict_to_txt(data, indent_level, indent_size)

    @staticmethod
    def load_dict(file_path, strip_quotes=True, resolver=None):
        return TextDicLoader.load(file_path, strip_quotes, resolver=resolver)

    @staticmethod
    def save_dict(data: dict, file_path: str | Path,
                  indent_level: int = 0, indent_size: int = 4) -> None:
        """Saves a raw dictionary back into the custom text format file."""
        TextDicSaver.save(data, file_path, indent_level, indent_size)

    # ------------------------------------------------------------------ #
    #  Dict <-> object
    # ------------------------------------------------------------------ #

    @staticmethod
    def dict_to_object(raw_dict: dict, root_class: Any,
                       schema: Optional[dict] = None,
                       adapters: Optional[List[TextDataLoadAdapter]] = None) -> Any:
        """Converts a dictionary into strongly-typed Python objects."""
        return Dic2Object.from_dict(raw_dict, root_class, schema, adapters)

    @staticmethod
    def object_to_dict(obj: Any) -> Any:
        """Converts custom Python objects back into a clean nested dictionary."""
        return Object2Dic.to_dict(obj)

    @staticmethod
    def generate_schema(target_class: Any) -> dict:
        """Automatically creates a structural schema from class type hints."""
        return SchemaGenerator.generate(target_class)

    # ------------------------------------------------------------------ #
    #  Combo methods
    # ------------------------------------------------------------------ #

    @classmethod
    def load_to_object(cls, file_path: str | Path, root_class: Any,
                       strip_quotes: bool = True,
                       schema: Optional[dict] = None,
                       adapters: Optional[List[TextDataLoadAdapter]] = None) -> Any:
        """
        [Combo] Loads a text file and builds a Python object tree.
        If schema is None, it is auto-generated from root_class type hints.
        """
        raw_dict = cls.load_dict(file_path, strip_quotes)

        if schema is None:
            schema = cls.generate_schema(root_class)

        return cls.dict_to_object(raw_dict, root_class, schema, adapters)

    @classmethod
    def save_from_object(cls, obj: Any, file_path: str | Path,
                         indent_level: int = 0, indent_size: int = 4) -> None:
        """
        [Combo] Extracts fields from a Python object into a dict
        and writes it in the custom text format.
        """
        raw_dict = cls.object_to_dict(obj)
        cls.save_dict(raw_dict, file_path, indent_level, indent_size)

    # ------------------------------------------------------------------ #
    #  File converters
    # ------------------------------------------------------------------ #

    @classmethod
    def json_to_txt(cls, json_file_path: str | Path, txt_file_path: str | Path,
                    indent_level: int = 0, indent_size: int = 4) -> None:
        """Reads a JSON file and converts it into the custom text format."""
        import json
        json_path = Path(json_file_path)

        if not json_path.exists():
            raise FileNotFoundError(f"Source JSON file not found: {json_file_path}")

        with open(json_path, "r", encoding="utf-8") as f:
            raw_dict = json.load(f)

        cls.save_dict(raw_dict, txt_file_path, indent_level, indent_size)
        logger.info("Converted JSON -> TXT: %s", txt_file_path)

    @classmethod
    def txt_to_json(cls, txt_file_path: str | Path, json_file_path: str | Path,
                    strip_quotes: bool = True) -> None:
        """Reads a custom text file and exports it to a standard JSON file."""
        import json
        txt_path = Path(txt_file_path)

        if not txt_path.exists():
            raise FileNotFoundError(f"Source TXT file not found: {txt_file_path}")

        raw_dict = cls.load_dict(txt_path, strip_quotes)

        json_path = Path(json_file_path)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(raw_dict, f, ensure_ascii=False, indent=4)

        logger.info("Converted TXT -> JSON: %s", json_file_path)