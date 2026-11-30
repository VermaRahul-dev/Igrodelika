import re

import pytest

from common.localization.base_localizer import *


# тестовый локалайзер
class KivyLocalizer(BaseLocalizer):
    def __init__(self, mode: FormatMode = FormatMode.JSON):
        super().__init__(mode)
        self.extensions = {".py", ".kv"}
        # Регулярка с поддержкой префиксов, f-строк и имен с подчеркиванием
        self.pattern = re.compile(
            r'\b(?P<prefix>[\w\.]*?)(text|title)\s*=\s*(?P<is_f>f?)(?P<quote>\'\'\'|"""|\'|")(?P<content>.*?)(?P=quote)',
            re.DOTALL
        )

    def _scan_in_file(self, src_path: Path, dst: dict) -> int:
        content = src_path.read_text(encoding='utf-8')
        count = 0
        counter = len(dst) + 1 
        
        for match in self.pattern.finditer(content):
            if match.group('is_f'):
                continue
            text_val = match.group('content')
            
            if text_val is not None:
                # ГАРАНТИЯ УНИКАЛЬНОСТИ: убираем \r, чтобы Windows/Unix переводы строк были одинаковыми
                text_val = text_val.replace('\r', '')
                
                if text_val not in dst.values():
                    dst[f"msg_{counter}"] = text_val
                    counter += 1  
                    count += 1
        return count
    
    def _replace_in_file(self, src_file: Path, src_translation_dict: dict) -> None:
        content = src_file.read_text(encoding='utf-8')

        def replacer(match):
            prefix = match.group('prefix')
            attr = match.group(2) 
            is_f = match.group('is_f')
            text_val = match.group('content')
            
            if is_f:
                return match.group(0)

            if text_val is not None:
                # Нормализуем текст перед поиском в инвертированном словаре
                text_val = text_val.replace('\r', '')
                if text_val in src_translation_dict:
                    key = src_translation_dict[text_val]
                    return f"{prefix}{attr}=_('{key}')"
                    
            return match.group(0)

        new_content = self.pattern.sub(replacer, content)
        if new_content != content:
            src_file.write_text(new_content, encoding='utf-8')


@pytest.fixture
def test_env(tmp_path):
    """Фикстура для создания структуры исходных файлов в памяти."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    
    # Файл 1: Обычные строки, self, и переменные с подчеркиванием
    file1 = src_dir / "main.py"
    file1.write_text(
        'text = "Hello World"\n'
        'self.title = \'Welcome\'\n'
        'my_text = "Click Here"\n', 
        encoding='utf-8'
    )
    
    # Файл 2: f-строка (не должна локализоваться стандартно) и тройные кавычки
    file2 = src_dir / "view.kv"
    file2.write_text(
        'label_text = f"User {name}"\n'
        'long_title = """Multi\nLine"""\n',
        encoding='utf-8'
    )
    
    return src_dir


import json

import pytest


# Вспомогательные функции (если они лежат в утилитах, импортируйте их)
def flatten_dict(d: dict, parent_key: str = '', sep: str = '.') -> dict:
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)

def unflatten_dict(d: dict, sep: str = '.') -> dict:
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


@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_save_and_load_dictionary_structure(tmp_path, format_mode):
    """
    Проверяет методы _save_dictionary и _load_dictionary:
    1. Для JSON проверяет автоматическое разворачивание точек во вложенную 
       древовидную структуру с красивыми отступами.
    2. Для обох форматов проверяет корректность сохранения и обратного чтения.
    """
    localizer = KivyLocalizer(mode=format_mode)
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    test_file = tmp_path / f"test_strings{ext}"

    # Исходный "плоский" словарь с иерархическими ключами через точку
    flat_data = {
        "menu.main_title": "Main Menu",
        "menu.btn_start": "Start Game",
        "settings.audio.volume": "Volume Level",
        "common_exit": "Exit"
    }

    # 1. Сохраняем словарь инструментами класса
    localizer._save_dictionary(flat_data, test_file)
    assert test_file.exists()

    # 2. СПЕЦИАЛЬНАЯ ПРОВЕРКА ДЛЯ JSON:
    # Читаем файл сырым методом, чтобы увидеть его реальную структуру на диске
    if format_mode == FormatMode.JSON:
        raw_content = test_file.read_text(encoding="utf-8")
        
        # Проверяем, что в файле присутствуют красивые отступы (indent=4)
        assert "    \"menu\": {" in raw_content
        assert "        \"main_title\": \"Main Menu\"" in raw_content
        
        # Проверяем, что структура превратилась в дерево (nested объект)
        nested_json = json.loads(raw_content)
        assert isinstance(nested_json["menu"], dict)
        assert nested_json["menu"]["main_title"] == "Main Menu"
        assert nested_json["settings"]["audio"]["volume"] == "Volume Level"
        assert nested_json["common_exit"] == "Exit"

    # 3. ТЕСТ ЗАГРУЗКИ:
    # Загружаем файл обратно стандартным методом класса
    loaded_data = localizer._load_dictionary(test_file)

    # Проверяем, что на выходе мы получили ТОЧНО такой же плоский словарь,
    # с которым умеет работать вся остальная система (генерация, автозамена)
    assert loaded_data == flat_data
    assert loaded_data["menu.main_title"] == "Main Menu"
    assert loaded_data["settings.audio.volume"] == "Volume Level"


@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_generate_localization_dict(test_env, format_mode):
    """Проверяет сбор строк из разных файлов и генерацию словаря локализации в JSON и TXT форматах."""
    localizer = KivyLocalizer(mode=format_mode)
    
    # Автоматически подставляем нужное расширение файла
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    output_file = test_env / f"loc{ext}"
    
    result = localizer.generate_localization_dict(test_env, output_file)
    
    # 1. Проверяем возвращаемый из метода словарь в памяти
    assert "Hello World" in result.values()
    assert "Welcome" in result.values()
    assert "Click Here" in result.values()
    assert "Multi\nLine" in result.values()
    
    # f-строка должна быть проигнорирована сборщиком
    assert not any("User" in val for val in result.values())
    
    assert output_file.exists()    
    saved_data = localizer._load_dictionary(output_file)
    assert saved_data == result


def test_generate_localization_dict_default_path(test_env):
    """Проверяет, что если output_file не задан, создается локализация по умолчанию."""
    localizer = KivyLocalizer(mode=FormatMode.JSON)
    
    localizer.generate_localization_dict(test_env, output_file=None)
    
    expected_file = test_env / "localization.json"
    assert expected_file.exists()


@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_replace_texts_with_keys(test_env, format_mode):
    """Проверяет корректность замены исходного текста на ключи локализации в JSON и TXT режимах."""
    localizer = KivyLocalizer(mode=format_mode)
    
    # Подстраиваем расширение словаря под формат
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    dict_file = test_env / f"loc{ext}"
    
    # 1. Генерируем базовый словарь (просто вызываем метод, никуда не сохраняя результат выполнения)
    localizer.generate_localization_dict(test_env, dict_file)
    
    # 2. Запускаем замену текста ключами в исходниках
    localizer.replace_texts_with_keys(test_env, dict_file)
    
    # 3. Читаем измененные файлы и проверяем обертку в _()
    main_content = (test_env / "main.py").read_text(encoding='utf-8')
    assert "text=_('msg_1')" in main_content
    assert "self.title=_('msg_2')" in main_content
    assert "my_text=_('msg_3')" in main_content
    
    kv_content = (test_env / "view.kv").read_text(encoding='utf-8')
    # f-строка не должна измениться
    assert 'label_text = f"User {name}"' in kv_content
    # Многострочный текст заменился
    assert "long_title=_('msg_4')" in kv_content


@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_create_translation_templates(tmp_path, format_mode):
    """
    Проверяет первичное создание структуры папок для языков и сохранение 
    переводов-шаблонов как для JSON, так и для TXT форматов.
    """
    # 1. Инициализируем локализатор в проверяемом режиме
    localizer = KivyLocalizer(mode=format_mode)
    
    # Определяем пути к файлам в зависимости от режима
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    base_dict_file = tmp_path / f"base_strings{ext}"
    locale_dir = tmp_path / "locale"
    
    # Ожидаемые пути к создаваемым файлам языков
    ru_file = locale_dir / "ru" / f"strings{ext}"
    en_file = locale_dir / "en" / f"strings{ext}"

    # 2. ШАГ 1: Создаем тестовый базовый словарь
    base_data = {
        "msg_1": "Hello World",
        "msg_2": "Welcome"
    }
    localizer._save_dictionary(base_data, base_dict_file)

    # 3. ШАГ 2: Запускаем создание шаблонов для языков 'en' и 'ru'
    localizer.create_translation_templates(base_dict_file, locale_dir, ["en", "ru"])

    # 4. ПРОВЕРКА: файлы должны физически создаться на диске
    assert ru_file.exists()
    assert en_file.exists()

    # 5. ПРОВЕРКА СОДЕРЖИМОГО: загружаем созданный файл инструментами класса
    saved_ru_data = localizer._load_dictionary(ru_file)
    
    # Проверяем, что все ключи на месте и оригинальный текст скопировался как заглушка
    assert "msg_1" in saved_ru_data
    assert "msg_2" in saved_ru_data
    assert saved_ru_data["msg_1"] == "Hello World"
    assert saved_ru_data["msg_2"] == "Welcome"

@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_create_translation_templates_no_overwrite(tmp_path, format_mode):
    """
    Проверяет, что при обновлении шаблонов:
    1. Существующие переводы от переводчиков не затираются.
    2. Новые ключи из исходного словаря успешно добавляются.
    Тест проверяет работу как для JSON, так и для TXT форматов.
    """
    # 1. Инициализируем локализатор в нужном режиме
    localizer = KivyLocalizer(mode=format_mode)
    
    # Определяем пути к файлам, используя методы вашего класса
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    base_dict_file = tmp_path / f"base_strings{ext}"
    locale_dir = tmp_path / "locale"
    ru_lang_file = locale_dir / "ru" / f"strings{ext}"

    # 2. ШАГ 1: Создаем ИСХОДНЫЙ базовый словарь (версия 1)
    initial_base_data = {
        "msg_1": "Hello World",
        "msg_2": "Welcome"
    }
    localizer._save_dictionary(initial_base_data, base_dict_file)

    # Создаем языковой шаблон первый раз
    localizer.create_translation_templates(base_dict_file, locale_dir, ["ru"])

    # 3. ШАГ 2: Имитируем работу переводчика
    # Загружаем созданный шаблон, переводим одну строку и сохраняем обратно
    ru_data = localizer._load_dictionary(ru_lang_file)
    ru_data["msg_1"] = "Привет Мир"  # Переводчик сделал свою работу
    localizer._save_dictionary(ru_data, ru_lang_file)

    # 4. ШАГ 3: Имитируем эволюцию кода (Появился новый ключ в базе)
    # Мы просто руками создаем обновленную версию базового словаря (версия 2)
    updated_base_data = {
        "msg_1": "Hello World",
        "msg_2": "Welcome",
        "msg_3": "New String"  # Новый ключ, которого еще нет у переводчика
    }
    localizer._save_dictionary(updated_base_data, base_dict_file)

    # 5. ШАГ 4: Запускаем обновление шаблонов
    localizer.create_translation_templates(base_dict_file, locale_dir, ["ru"])

    # 6. ПРОВЕРКА РЕЗУЛЬТАТА
    # Загружаем финальный файл перевода инструментами самого класса
    final_ru_data = localizer._load_dictionary(ru_lang_file)

    # Проверяем, что старый перевод НЕ затерся оригиналом
    assert final_ru_data["msg_1"] == "Привет Мир"
    
    # Проверяем, что нетронутый ключ остался на месте
    assert final_ru_data["msg_2"] == "Welcome"
    
    # Проверяем, что новый ключ УСПЕШНО добавился как заглушка
    assert "msg_3" in final_ru_data
    assert final_ru_data["msg_3"] == "New String"



@pytest.mark.parametrize("format_mode", [FormatMode.JSON, FormatMode.TXT])
def test_localizer_hierarchical_serialization(tmp_path, format_mode):
    """
    Проверяет, что при работе с иерархическими ключами (через точку):
    1. На диск физически записывается древовидная структура с отступами (для обоих форматов).
    2. Метод _load_dictionary корректно парсит это дерево обратно в плоский вид.
    """
    localizer = KivyLocalizer(mode=format_mode)
    ext = ".json" if format_mode == FormatMode.JSON else ".txt"
    test_file = tmp_path / f"nested_strings{ext}"

    # Исходный плоский словарь с вложенными ключами
    flat_source_data = {
        "menu.title": "Main Menu",
        "menu.buttons.start": "Start Game",
        "menu.buttons.exit": "Quit"
    }

    # 1. Сохраняем данные через BaseLocalizer
    localizer._save_dictionary(flat_source_data, test_file)
    assert test_file.exists()

    # 2. ПРОВЕРКА СТРУКТУРЫ НА ДИСКЕ (Сырое чтение текста файла)
    raw_file_content = test_file.read_text(encoding="utf-8")

    if format_mode == FormatMode.JSON:
        # Проверяем иерархические отступы в JSON
        assert "    \"menu\": {" in raw_file_content
        assert "        \"buttons\": {" in raw_file_content
        assert "            \"start\": \"Start Game\"" in raw_file_content

    elif format_mode == FormatMode.TXT:
        # Проверяем вашу KV-подобную структуру с отступами.
        # Подставьте сюда реальные маркеры вложенности вашего TextDataMapper,
        # например, наличие двоеточия на уровне или отступов:
        assert "menu:" in raw_file_content
        # Если ваш формат использует отступы для вложенности:
        assert "buttons:" in raw_file_content or "    buttons" in raw_file_content
        assert "Start Game" in raw_file_content

    # 3. ПРОВЕРКА ОБРАТНОЙ ЗАГРУЗКИ
    # Метод _load_dictionary должен применить flatten_dict и вернуть плоский словарь
    loaded_flat_data = localizer._load_dictionary(test_file)

    # Проверяем, что вся иерархия успешно собралась назад в плоские ключи с точкой
    assert loaded_flat_data == flat_source_data
    assert loaded_flat_data["menu.title"] == "Main Menu"
    assert loaded_flat_data["menu.buttons.start"] == "Start Game"
    assert loaded_flat_data["menu.buttons.exit"] == "Quit"