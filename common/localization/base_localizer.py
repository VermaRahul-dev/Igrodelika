import json
from abc import ABC, abstractmethod
from enum import Enum, auto
from pathlib import Path
from typing import Dict, List


from common.utils.files.file_utils import FileUtils
from common.utils.serialization import TextDataMapper


# 1. Режимы работы с файлами
class FormatMode(Enum):
    TXT = auto()
    JSON = auto()


class BaseLocalizer(ABC):
    PLATFORM: str = "base"

    def __init__(self, mode: FormatMode = FormatMode.JSON):
        self.mode = mode
        self.extensions = None

    # ==========================================
    def _save_dictionary(self, data: Dict[str, str], output_file: Path) -> None:
        """Save dic to file (TXT or JSON)."""
        
        output_file.parent.mkdir(parents=True, exist_ok=True)

        data = TextDataMapper.unflatten_dict(data)
        
        if output_file.suffix == '.json':
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)

        elif output_file.suffix == '.txt':
            TextDataMapper.save_dict(data=data, file_path=output_file)
            
    def _load_dictionary(self, input_file: Path) -> Dict[str, str]:
        """Load dictionary from file using current mode (TXT or JSON)"""
        if not input_file.exists():
            return {}


        if input_file.suffix == '.json':
            with open(input_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
        elif input_file.suffix == '.txt':
            data = TextDataMapper.load_dict(input_file, strip_quotes=True)
        else: data ={}

        data = TextDataMapper.flatten_dict(data)
        return data

    def generate_localization_dict(self, src_dir: Path, output_file: Path = None) -> Dict[str, str]:
        """
        Scan directory and collect strings to the localization.
        """
        localization_dict = {}
        cb = lambda file_path: self._scan_in_file(file_path, localization_dict)
        FileUtils.traverse(src_dir=src_dir, extensions=self.extensions, callback=cb)

        if not output_file:
            suffix = ".json" if self.mode == FormatMode.JSON else ".txt"
            output_file= src_dir/f"localization{suffix}"

        self._save_dictionary(localization_dict, output_file)
        return localization_dict

    @abstractmethod
    def _scan_in_file(self, src_path: Path, dst: dict) -> int:
        '''Return count of the found strings.'''
        pass

    def replace_texts_with_keys(self, src_dir: Path, translation_dict_file: Path) -> None:
        """
        Search for source text in source files by dictionary values 
        and replace it with _(localization_dictionary_key).
        """
        local_dict = self._load_dictionary(translation_dict_file)
        if not local_dict:
            print("Dictionary is empty or not found. Nothing to replace.")
            return

        reverse_dict = {v: k for k, v in local_dict.items()}
        cb = lambda file_path: self._replace_in_file(file_path, reverse_dict)
        FileUtils.traverse(src_dir=src_dir, extensions=self.extensions, callback=cb)

       
    @abstractmethod
    def _replace_in_file(self, src_file: Path, src_translation_dict: dict) -> None:
        """
        Find and replace source text with localization keys in a single file.

        :param src_file: The path to the file being processed.
        :param src_translation_dict: An inverted translation dictionary, where the KEY 
                                     is the source text and the VALUE is the localization key.
        """
        pass

    def create_translation_templates(self, base_dict_file: Path, output_locale_dir: Path, languages: List[str]) -> None:
        """
        Create a directory structure (locale/lang_code/) and copy the template dictionary there.
        
        :param base_dict_file: Path to the generated source dictionary.
        :param output_locale_dir: Root directory for localization (e.g., 'locale').
        :param languages: List of language codes to create templates for, e.g., ['en', 'ru', 'es'].
        """

        # Загружаем текущий базовый словарь
        base_data = self._load_dictionary(base_dict_file)
        if not base_data:
            print(f"Исходный словарь {base_dict_file} пуст или не найден.")
            return

        ext = ".json" if self.mode == FormatMode.JSON else ".txt"
        filename = f"strings{ext}"

        for lang in languages:
            # Строим путь: locale/ru/strings.json
            lang_dir = output_locale_dir / lang
            lang_file = lang_dir / filename
            
            # Если файл перевода уже существует, не перезаписываем его полностью,
            # чтобы не стереть чужую работу, а только добавляем новые ключи.
            existing_data = self._load_dictionary(lang_file) if lang_file.exists() else {}
            
            # Объединяем: оставляем существующие переводы, добавляем новые ключи
            template_data = {}
            for key, original_val in base_data.items():
                # Если перевода еще нет, оставляем оригинальный текст как заглушку
                template_data[key] = existing_data.get(key, original_val)

            # Сохраняем заготовку для конкретного языка
            self._save_dictionary(template_data, lang_file)
            print(f"Создан/обновлен шаблон локализации: {lang_file}")
