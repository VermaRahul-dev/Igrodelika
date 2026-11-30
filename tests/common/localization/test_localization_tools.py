import json


from common.localization.localization_toolchain import LocalizationToolchain


def test_extract_text_literals(tmp_path):
    """
    1. Тест экстрактора: сканирует питоновские файлы и собирает raw-текст.
    Проверяет, что пробелы вокруг знака '=' и разные типы кавычек обрабатываются корректно.
    """
    # Создаем фиктивную папку с исходным кодом виджета
    src_dir = tmp_path / "my_widget"
    src_dir.mkdir()
    
    # Пишем тестовый питоновский файл с грязным UI-кодом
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
    
    output_json = tmp_path / "extracted_keys.json"
    
    # Запускаем экстрактор
    LocalizationToolchain.extract_text_literals(src_dir, output_json)
    
    # Проверяем, что файл успешно создался
    assert output_json.exists()
    
    # Читаем результат
    with open(output_json, "r", encoding="utf-8") as f:
        extracted_data = json.load(f)
        
    # Проверяем, что все три легитимные строки собрались под автоключами
    # (Порядок ключей counter гарантирует последовательность key001, key002...)
    assert "key001" in extracted_data and extracted_data["key001"] == "Settings Menu"
    assert "key002" in extracted_data and extracted_data["key002"] == "Play Game"
    assert "key003" in extracted_data and extracted_data["key003"] == "Warning"
    
    # Проверяем, что лишний мусор (числа, булевы, пустота) не попал в словарь
    assert len(extracted_data) == 3


def test_inject_translation_macros(tmp_path):
    """
    2. Тест инжектора: автоматически заменяет сырой текст в коде на макросы _("key").
    """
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
    
    # Словарь перевода/переименований, который подготовил пользователь:
    # "Сырой текст из кода" -> "красивый.человеческий.ключ"
    user_replacement_map = {
        "Main Menu": "menu.main_title",
        "Start Game": "menu.btn_start"
    }
    
    # Запускаем инжектор кода
    LocalizationToolchain.inject_translation_macros(src_dir, user_replacement_map)
    
    # Читаем измененный питоновский файл
    updated_code = widget_code.read_text(encoding="utf-8")
    
    # ПРОВЕРКА: Текст успешно заменился на макросы с правильными отступами!
    assert 'self.title = _("menu.main_title")' in updated_code
    assert 'button.text = _("menu.btn_start")' in updated_code
    
    # ПРОВЕРКА: Строка, которой не было в словаре замен, осталась нетронутой!
    assert 'label.text = "Ignore Me"' in updated_code



def test_f_string_extraction_and_injection(tmp_path):
    """
    3. Сквозной тест f-строк: Проверяет, что f-строки успешно извлекаются,
    а инжектор заменяет их на макрос _() с автоматическим суффиксом .format().
    """
    src_dir = tmp_path / "my_f_widget"
    src_dir.mkdir()
    
    # Пишем исходный код с f-строкой
    widget_code = src_dir / "f_widget.py"
    widget_code.write_text('''
class MetricsWidget:
    def update(self, count, name):
        self.text = f"Loaded {count} files in project {name}"
    ''', encoding="utf-8")
    
    output_json = tmp_path / "extracted_f_keys.json"
    
    # 1. ТЕСТИРУЕМ ЭКСТРАКТОР:
    LocalizationToolchain.extract_text_literals(src_dir, output_json)
    
    with open(output_json, "r", encoding="utf-8") as f:
        extracted_data = json.load(f)
        
    # Шаблон f-строки должен зафиксироваться один в один вместе со скобками
    assert "key001" in extracted_data
    assert extracted_data["key001"] == "Loaded {count} files in project {name}"
    
    # 2. ТЕСТИРУЕМ ИНЖЕКТОР:
    # Имитируем, что пользователь дал этой фразе красивое имя 'widget.metrics.loaded'
    user_map = {
        "Loaded {count} files in project {name}": "widget.metrics.loaded"
    }
    
    LocalizationToolchain.inject_translation_macros(src_dir, user_map)
    
    # Читаем измененный код питоновского файла
    updated_code = widget_code.read_text(encoding="utf-8")
    
    # ПРОВЕРКА МАГИИ ТУЛЧЕЙНА:
    # f-строка должна была превратиться в вызов макроса с методом .format()!
    # Порядок переменных count и name внутри format() может быть любым (так как это set),
    # поэтому проверим наличие ключевых элементов в строке:
    assert 'self.text = _("widget.metrics.loaded").format(' in updated_code
    assert 'count=count' in updated_code
    assert 'name=name' in updated_code



#===============================================
def test_automated_retranslate_ui_without_anchors(tmp_path):
    """
    4. Тест умного генератора: Проверяет сборку метода без маркеров-якорей.
    Сценарий 1: Создание метода с нуля в конце файла.
    Сценарий 2: Дописывание новых строк в уже существующий метод.
    """
    src_dir = tmp_path / "my_clean_widget"
    src_dir.mkdir()
    
    # --- СЦЕНАРИЙ 1: МЕТОДА НЕТ (Робот создает его с нуля) ---
    widget_code = src_dir / "clean_widget.py"
    widget_code.write_text('''
class CleanWidget:
    def __init__(self):
        self.title = "Настройки"
    ''', encoding="utf-8")
    
    # Запускаем первую инжекцию
    LocalizationToolchain.inject_translation_macros(src_dir, {"Настройки": "widget.title"})
    
    content_step1 = widget_code.read_text(encoding="utf-8")
    assert 'self.retranslate_ui()' in content_step1
    assert 'def retranslate_ui(self):' in content_step1
    assert 'self.title = _("widget.title")' in content_step1

    # --- СЦЕНАРИЙ 2: МЕТОД УЖЕ ЕСТЬ (Робот должен дописать строку внутрь него!) ---
    # Допишем в конструктор новую сырую строку "ОК", метод retranslate_ui уже болтается внизу файла
    widget_code.write_text(content_step1.replace(
        'self.retranslate_ui()',
        'self.retranslate_ui()\n        self.btn_text = "ОК"'
    ), encoding="utf-8")
    
    # Запускаем вторую инжекцию для новой строки
    LocalizationToolchain.inject_translation_macros(src_dir, {"ОК": "common.ok"})
    
    content_step2 = widget_code.read_text(encoding="utf-8")
    
    # Проверяем, что в файле остался ровно один заголовок метода def retranslate_ui
    assert content_step2.count('def retranslate_ui(self):') == 1
    # И при этом внутри него теперь лежат ОБЕ строки перевода!
    assert 'self.title = _("widget.title")' in content_step2
    assert 'self.btn_text = _("common.ok")' in content_step2
