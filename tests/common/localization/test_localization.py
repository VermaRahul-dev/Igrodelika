import json


from common.localization.localization_manager import LocalizationManager, _


def test_localization_fallback():
    """1. Тест фоллбека: если перевода нет, макрос _() должен вернуть сам ключ."""
    LocalizationManager._translations.clear()
    assert _("non_existent_key") == "non_existent_key"


def test_localization_load_custom_text_format(tmp_path):
    """2. Тест: загрузка ВСЕХ файлов .txt из подпапки языка (например, base_dir/ru/)."""
    base_locale_dir = tmp_path / "res_locale"
    
    # СОЗДАЕМ ПОДПАПКУ ЯЗЫКА: res_locale/ru/
    ru_subfolder = base_locale_dir / "ru"
    ru_subfolder.mkdir(parents=True)
    
    # Создаем файл с любым именем, например ui_strings.txt
    ui_txt = ru_subfolder / "ui_strings.txt"
    ui_txt.write_text("""
    common:
        ok: "ОК"
        cancel: "Отмена"
    menu:
        title: "Главное Меню"
    user_text: "my user text"
    """, encoding="utf-8")
    
    # Инициализируем менеджер, указав КОРНЕВУЮ папку res_locale
    LocalizationManager.initialize(base_locale_dir, user_override="ru")
    
    assert LocalizationManager.get_current_locale() == "ru"
    assert _("common.ok") == "ОК"
    assert _("common.cancel") == "Отмена"
    assert _("menu.title") == "Главное Меню"
    assert _("user_text") == "my user text"


def test_localization_load_multiple_files_combined(tmp_path):
    """3. Тест: менеджер должен объединять данные из РАЗНЫХ файлов (txt и json) внутри папки языка."""
    base_locale_dir = tmp_path / "res_locale_multi"
    ru_subfolder = base_locale_dir / "ru"
    ru_subfolder.mkdir(parents=True)
    
    # Файл №1: Наш формат .txt
    (ru_subfolder / "menu.txt").write_text("menu_title: 'Игроделика'", encoding="utf-8")
    
    # Файл №2: Формат .json
    json_data = {"dialog_welcome": "Добро пожаловать!"}
    (ru_subfolder / "dialogs.json").write_text(json.dumps(json_data, ensure_ascii=False), encoding="utf-8")
    
    # Загружаем корневую папку
    LocalizationManager.initialize(base_locale_dir, user_override="ru")
    
    # Проверяем, что склеились оба файла независимо от их расширения и имени!
    assert _("menu_title") == "Игроделика"
    assert _("dialog_welcome") == "Добро пожаловать!"


def test_localization_merge_widget_resources(tmp_path):
    """4. Тест слияния ресурсов виджета из его собственной подпапки языка."""
    # Глобальная корневая папка проекта
    global_base_dir = tmp_path / "global_res"
    (global_base_dir / "ru").mkdir(parents=True)
    (global_base_dir / "ru" / "core.txt").write_text("global_key: 'Глобальный текст'", encoding="utf-8")
    
    LocalizationManager.initialize(global_base_dir, user_override="ru")
    assert _("global_key") == "Глобальный текст"
    
    # Локальная папка ресурсов конкретного виджета (например, widgets/pseudo3dtext/res/locale/)
    widget_base_dir = tmp_path / "widget_res"
    (widget_base_dir / "ru").mkdir(parents=True)
    (widget_base_dir / "ru" / "strings.txt").write_text("widget_title: 'Генератор 3D'", encoding="utf-8")
    
    # Виджет при старте подгружает свою КОРНЕВУЮ папку ресурсов
    LocalizationManager.load_locale_directory(widget_base_dir)
    
    # И глобальный, и локальный ключи работают в тандеме!
    assert _("global_key") == "Глобальный текст"
    assert _("widget_title") == "Генератор 3D"


def test_localization_runtime_language_switch(tmp_path):
    """5. Тест: переключение локали на лету пересобирает пути к нужным подпапкам."""
    base_locale_dir = tmp_path / "runtime_switch"
    
    # Создаем папки ru и en
    (base_locale_dir / "ru").mkdir(parents=True)
    (base_locale_dir / "en").mkdir(parents=True)
    
    (base_locale_dir / "ru" / "data.txt").write_text("msg: 'Привет'", encoding="utf-8")
    (base_locale_dir / "en" / "data.txt").write_text("msg: 'Hello'", encoding="utf-8")
    
    # Стартуем с ru
    LocalizationManager.initialize(base_locale_dir, user_override="ru")
    assert _("msg") == "Привет"
    
    # Переключаем на en
    LocalizationManager.set_locale("en")
    assert LocalizationManager.get_current_locale() == "en"
    assert _("msg") == "Hello"
#======================================================================
class MockFontTab:
    """Имитирует дочернюю вкладку внутри виджета (не регистрируется в менеджере)."""
    def __init__(self):
        self.label_size = ""
        self.retranslate_ui()

    def retranslate_ui(self):
        self.label_size = _("widget.text_tool.font_size")


class MockPseudo3DWidget:
    """
    Имитирует главный Kivy-виджет. 
    Он один регистрируется в менеджере и каскадом обновляет дочерние вкладки.
    """
    def __init__(self, locale_dir):
        # 1. Регистрируем в системе только ГЛАВНЫЙ виджет
        LocalizationManager.register_widget(self, local_locale_dir=locale_dir)
        
        # 2. Создаем дочернюю вкладку внутри себя
        self.tab_font = MockFontTab()
        
        # Тексты самого главного виджета
        self.title = ""
        self.btn_text = ""
        
        # Инициализируем тексты в первый раз
        self.retranslate_ui()

    def retranslate_ui(self):
        """Каскадный метод перевода: обновляет себя и пинает вкладки!"""
        self.title = _("widget.name")
        self.btn_text = _("common.ok")
        
        # Передаем сигнал каскадом вглубь дочерней вкладки
        if hasattr(self, 'tab_font'):
            self.tab_font.retranslate_ui()

    def on_parent(self, widget, parent):
        """Аналог поведения Kivy для автоматической чистки."""
        if parent is None:
            self.on_destroy()

    def on_destroy(self):
        """Главный деструктор очистки памяти."""
        LocalizationManager.unregister_widget(self)


def test_localization_observer_chain_with_cascading_updates(tmp_path):
    """
    6. Тест паттерна Наблюдатель с каскадным обновлением дочерних вкладок:
    Доказывает, что при вызове set_locale() менеджер автоматически очищает память,
    заново перечитывает файлы из глобальной папки И файлы из локальной папки виджета,
    а затем успешно обновляет поля виджета и его внутренних вкладок.
    """
    # Шаг 1. Готовим глобальную папку проекта (res/locale/)
    global_dir = tmp_path / "global_res"
    (global_dir / "ru").mkdir(parents=True)
    (global_dir / "en").mkdir(parents=True)
    (global_dir / "ru" / "core.txt").write_text("common.ok: 'ОК'", encoding="utf-8")
    (global_dir / "en" / "core.txt").write_text("common.ok: 'OK'", encoding="utf-8")
    
    # Стартуем систему локализации Igrodelika Tools на РУССКОМ языке
    LocalizationManager.initialize(global_dir, user_override="ru")
    
    # Шаг 2. Готовим локальную папку переводов нашего виджета-инструмента
    widget_dir = tmp_path / "widget_res"
    (widget_dir / "ru").mkdir(parents=True)
    (widget_dir / "en").mkdir(parents=True)
    
    (widget_dir / "ru" / "strings.txt").write_text(
        "widget.name: 'Редактор 3D Текста'\n"
        "widget.text_tool.font_size: 'Глубина шрифта'", 
        encoding="utf-8"
    )
    (widget_dir / "en" / "strings.txt").write_text(
        "widget.name: '3D Text Editor'\n"
        "widget.text_tool.font_size: 'Font Depth'", 
        encoding="utf-8"
    )
    
    # Шаг 3. Создаем наш виджет (он сам зарегистрируется внутри __init__)
    my_widget = MockPseudo3DWidget(locale_dir=widget_dir)
    
    # --- ПРОВЕРКА СОСТОЯНИЯ НА РУССКОМ ЯЗЫКЕ ---
    assert my_widget.title == "Редактор 3D Текста"
    assert my_widget.btn_text == "ОК"  # Пришло из глобального core.txt
    assert my_widget.tab_font.label_size == "Глубина шрифта"  # Вкладка успешно перевелась!
    
    # В менеджере должен сидеть ровно 1 наблюдатель
    assert len(LocalizationManager._observers) == 1
    
    # Шаг 4. Меняем язык в игре на АНГЛИЙСКИЙ всего ОДНОЙ строчкой!
    LocalizationManager.set_locale("en")
    
    # --- ПРОВЕРКА ОПОВЕЩЕНИЯ И КАСКАДНОГО ПЕРЕВОДА НА АНГЛИЙСКИЙ ---
    assert LocalizationManager.get_current_locale() == "en"
    assert my_widget.title == "3D Text Editor"   # Главный виджет обновился!
    assert my_widget.btn_text == "OK"             # Глобальный текст обновился!
    assert my_widget.tab_font.label_size == "Font Depth" # Вкладка обновилась каскадом!
    
    # Шаг 5. ТЕСТИРУЕМ БЕЗОПАСНОСТЬ ПАМЯТИ
    my_widget.on_destroy()
    
    # Список обсерверов в менеджере должен стать абсолютно пустым. Утечки памяти нет!
    assert len(LocalizationManager._observers) == 0