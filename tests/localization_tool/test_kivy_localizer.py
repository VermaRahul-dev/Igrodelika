
import pytest

from common.localization.base_localizer import *
from localization_tool.model.kivy_localizer import KivyLocalizer

# Предполагается, что FormatMode, KivyLocalizer и зависимости импортированы

@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_extract_text_literals(tmp_path, format_mode):
    """
    1. Тест сборщика строк: сканирует файлы и собирает raw-текст.
    Проверяет, что пробелы вокруг знака '=' и разные типы кавычек обрабатываются корректно.
    """
    localizer = KivyLocalizer(mode=format_mode)
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    
    src_dir = tmp_path / "my_widget"
    src_dir.mkdir()
    
    widget_code = src_dir / "widget.py"
    widget_code.write_text('''
class MyWidget:
    def __init__(self):
        self.title = "Settings Menu"   # Двойные кавычки
        button.text='Play Game'        # Одинарные кавычки без пробелов
        label.text   =   """Warning"""  # Тройные кавычки и куча пробелов
        
        # Строки, которые экстрактор ДОЛЖЕН проигнорировать:
        self.visible = True
        self.width = 500
        self.text = "" # Пустая строка
    ''', encoding="utf-8")
    
    output_file = tmp_path / f"extracted_keys{ext}"
    
    # Запускаем генерацию словаря локализации
    localizer.generate_localization_dict(src_dir, output_file)
    
    assert output_file.exists()
    
    # Загружаем встроенным методом класса, чтобы протестировать и TXT, и JSON
    extracted_data = localizer._load_dictionary(output_file)
    
    # Новые ключи генерируются как msg_1, msg_2...
    assert "msg_1" in extracted_data and extracted_data["msg_1"] == "Settings Menu"
    assert "msg_2" in extracted_data and extracted_data["msg_2"] == "Play Game"
    assert "msg_3" in extracted_data and extracted_data["msg_3"] == "Warning"
    
    assert len(extracted_data) == 3


@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_inject_translation_macros(tmp_path, format_mode):
    """
    2. Тест инжектора: проверяет сборку метода retranslate_ui в конце класса.
    """
    localizer = KivyLocalizer(mode=format_mode)
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    
    src_dir = tmp_path / "my_widget_inject"
    src_dir.mkdir()
    
    widget_code = src_dir / "widget_to_inject.py"
    widget_code.write_text('''
class GameUI:
    def setup(self):
        self.title = "Main Menu"
        button.text = 'Start Game'
        # Этот текст пользователь решил не переводить (его нет в словаре)
        label.text = "Ignore Me" 
    ''', encoding="utf-8")
    
    # Имитируем подготовленный инвертированный словарь (текст -> ключ)
    user_replacement_map = {
        "Main Menu": "menu.main_title",
        "Start Game": "menu.btn_start"
    }
    
    # Запускаем замену текста макросами
    localizer._replace_in_file(widget_code, user_replacement_map)
    
    updated_code = widget_code.read_text(encoding="utf-8")
    
    # ПРОВЕРКА МАГИИ IGRODELIKA TOOLCHAIN:
    # 1. Оригинальные строки заменяются на вызов retranslate_ui (в __init__ или по маркеру замен)
    # Так как у нас в коде нет явного __init__, проверяем маркер замены вызовов:
    assert 'self.retranslate_ui()' in updated_code
    
    # 2. Логика уехала в метод retranslate_ui(self) в самом конце файла
    assert 'def retranslate_ui(self):' in updated_code
    assert 'Automatically compiled by Igrodelika Toolchain.' in updated_code
    assert 'self.title = _("menu.main_title")' in updated_code
    assert 'button.text = _("menu.btn_start")' in updated_code
    
    # 3. Строка, которой не было в словаре замен, осталась нетронутой в теле метода setup!
    assert 'label.text = "Ignore Me"' in updated_code


@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_f_string_extraction_and_injection(tmp_path, format_mode):
    """
    3. Сквозной тест f-строк: Проверяет сбор f-строки и её разворачивание в .format().
    """
    localizer = KivyLocalizer(mode=format_mode)
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    
    src_dir = tmp_path / "my_f_widget"
    src_dir.mkdir()
    
    widget_code = src_dir / "f_widget.py"
    widget_code.write_text('''
class MetricsWidget:
    def update(self, count, name):
        self.text = f"Loaded {count} files in project {name}"
    ''', encoding="utf-8")
    
    dict_file = tmp_path / f"extracted_f_keys{ext}"
    
    # 1. ТЕСТИРУЕМ СБОРЩИК:
    localizer.generate_localization_dict(src_dir, dict_file)
    extracted_data = localizer._load_dictionary(dict_file)
    
    assert "msg_1" in extracted_data
    assert extracted_data["msg_1"] == "Loaded {count} files in project {name}"
    
    # 2. ТЕСТИРУЕМ ИНЖЕКТОР:
    user_map = {
        "Loaded {count} files in project {name}": "widget.metrics.loaded"
    }
    
    localizer._replace_in_file(widget_code, user_map)
    
    updated_code = widget_code.read_text(encoding="utf-8")
    
    # Проверяем инжекцию триггера и сборку метода retranslate_ui
    assert 'self.retranslate_ui()' in updated_code
    assert 'def retranslate_ui(self):' in updated_code
    
    # Проверяем генерацию параметров .format()
    assert 'self.text = _("widget.metrics.loaded").format(' in updated_code
    assert 'count=count' in updated_code
    assert 'name=name' in updated_code
