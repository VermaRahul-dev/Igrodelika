import json
from pathlib import Path
from typing import Optional

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

# Импортируем наши инструменты автоматизации, маппер и сейвер
from common.localization.localization_toolchain import LocalizationToolchain
from common.ui.file_dialogs import FileDialogs
from common.utils.serialization import TextDataMapper


class LocalizationTool(BoxLayout):
    """
    Advanced Professional Localization Studio for Igrodelika Tools.
    Buttons are always enabled for the best user experience. Displays clear error 
    messages if data or paths are missing upon action.
    """
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", spacing=8, padding=10, **kwargs)
        
        # Paths tracking state
        self.scan_dir: Optional[Path] = None       # Папка, где сканируем код Python
        self.save_root_dir: Optional[Path] = None  # Базовая папка, где будет лежать res/locale/
        self.temp_json_path: Optional[Path] = None # Путь к временному файлу маппинга
        self.target_file_path: Optional[Path] = None # Итоговый физический файл strings (txt или json)

        # ---------------------------------------------------------------------------
        # PANEL 1: VISUAL PATH ANCHORS AND TRACKING INFO
        # ---------------------------------------------------------------------------
        info_panel = BoxLayout(orientation="vertical", size_hint_y=0.12, spacing=2)
        
        self.lbl_source = Label(
            text="[Source]: No file loaded or scanned yet.",
            halign="left", valign="middle", size_hint_y=0.5, color=[0.7, 0.7, 0.7, 1]
        )
        self.lbl_destination = Label(
            text="[Destination]: No save folder selected.",
            halign="left", valign="middle", size_hint_y=0.5, color=[0.4, 0.8, 0.4, 1]
        )
        self.lbl_source.bind(size=self.lbl_source.setter('text_size'))
        self.lbl_destination.bind(size=self.lbl_destination.setter('text_size'))
        
        info_panel.add_widget(self.lbl_source)
        info_panel.add_widget(self.lbl_destination)
        self.add_widget(info_panel)

        # ---------------------------------------------------------------------------
        # PANEL 2: CONTROL TOP ROW (Управление путями, выбором, языком и форматом)
        # ---------------------------------------------------------------------------
        controls_panel = BoxLayout(orientation="horizontal", size_hint_y=0.08, spacing=8)
        
        btn_scan_dir = Button(text="Scan Python Code", size_hint_x=0.22, on_press=self.open_scan_chooser)
        btn_load_file = Button(text="Load Existing Translation", size_hint_x=0.25, on_press=self.open_file_loader)
        btn_save_dir = Button(text="Choose Save Destination", size_hint_x=0.25, on_press=self.open_save_chooser)
        
        # Текстовое поле для ручного ввода кода языка
        lang_layout = BoxLayout(orientation="horizontal", size_hint_x=0.14, spacing=4)
        lang_layout.add_widget(Label(text="Lang:", size_hint_x=0.4))
        self.txt_lang = TextInput(
            text="ru", multiline=False, write_tab=False, size_hint_x=0.6,
            background_color=[0.2, 0.2, 0.2, 1], foreground_color=[0.9, 0.9, 0.9, 1]
        )
        self.txt_lang.bind(text=self.on_config_changed)
        lang_layout.add_widget(self.txt_lang)
        
        # Выпадающее поле выбора формата сохранения (TXT или JSON)
        format_layout = BoxLayout(orientation="horizontal", size_hint_x=0.14, spacing=4)
        format_layout.add_widget(Label(text="Ext:", size_hint_x=0.4))
        self.spn_format = Spinner(
            text="txt",
            values=("txt", "json"),
            size_hint_x=0.6,
            background_color=[0.25, 0.25, 0.25, 1]
        )
        self.spn_format.bind(text=self.on_config_changed)
        format_layout.add_widget(self.spn_format)
        
        controls_panel.add_widget(btn_scan_dir)
        controls_panel.add_widget(btn_load_file)
        controls_panel.add_widget(btn_save_dir)
        controls_panel.add_widget(lang_layout)
        controls_panel.add_widget(format_layout)
        self.add_widget(controls_panel)

        # ---------------------------------------------------------------------------
        # PANEL 3: THE MAIN TEXT EDITOR SURFACE
        # ---------------------------------------------------------------------------
        self.editor = TextInput(
            text="# Use buttons above to scan code or load an existing translation catalog...",
            multiline=True,
            readonly=True, 
            font_name="Roboto", 
            background_color=[0.08, 0.08, 0.08, 1],
            foreground_color=[0.95, 0.95, 0.95, 1],
            size_hint_y=0.7
        )
        self.add_widget(self.editor)

        # ---------------------------------------------------------------------------
        # PANEL 4: LOWER ACTION FOOTER (Кнопки ВСЕГДА активны со старта!)
        # ---------------------------------------------------------------------------
        bottom_panel = BoxLayout(orientation="horizontal", size_hint_y=0.1, spacing=10)
        
        self.btn_save = Button(text="Save Changes", on_press=self.save_editor_content)
        self.btn_inject = Button(text="Inject _() Macros to Code", on_press=self.run_macro_injection)
        
        bottom_panel.add_widget(self.btn_save)
        bottom_panel.add_widget(self.btn_inject)
        self.add_widget(bottom_panel)
    # ---------------------------------------------------------------------------
    # DISPATCH NAVIGATION HANDLERS
    # ---------------------------------------------------------------------------
    def open_scan_chooser(self, instance):
        """Opens directory picker specifically to capture Python widget source files."""
        FileDialogs.select_directory(on_success_cb=self.confirm_scan_directory, title="Select Python Source Folder")

    def open_save_chooser(self, instance):
        """Opens file picker to specify where the 'res/locale' root must be deployed."""
        FileDialogs.select_file_to_save(file_type_key="locale",
                                        on_success_cb=self.confirm_save_directory, 
                                        title="Select Base Destination Folder")
        #select_directory(on_success_cb=self.confirm_save_directory, title="Select Base Destination Folder")

    def open_file_loader(self, instance):
        """Uses shared FileDialogs to select any existing TXT/JSON file for translation editing."""
        FileDialogs.select_file_to_load(on_success_cb=self.confirm_file_load, title="Open Translation File")

    # ---------------------------------------------------------------------------
    # CALLBACK CONFIRMATIONS
    # ---------------------------------------------------------------------------
    def confirm_scan_directory(self, selected_path: Path):
        """Triggered when a developer confirms a folder to scan for text attributes."""
        self.scan_dir = selected_path
        self.lbl_source.text = f"[Source (Scanned Code)]: .../{self.scan_dir.name}"
        
        if not self.save_root_dir:
            self.save_root_dir = self.scan_dir
            
        self.refresh_pipeline_paths()
        self.execute_extraction_pipeline()

    def confirm_save_directory(self, selected_path: Path):
        """Triggered when a developer selects a custom project output target structure."""
        self.save_root_dir = selected_path
        self.refresh_pipeline_paths()

    def confirm_file_load(self, selected_file_path: Path):
        """Loads an external file (.txt or .json) and translates its structure into RAM."""
        file_path = Path(selected_file_path)
        self.lbl_source.text = f"[Source (Loaded File)]: {file_path.name}"
        
        try:
            if file_path.suffix == ".json":
                with open(file_path, "r", encoding="utf-8") as f:
                    raw_dict = json.load(f)
                text_content = TextDataMapper.dict_to_txt(raw_dict)
            else:
                text_content = file_path.read_text(encoding="utf-8")

            self.editor.text = text_content
            self.editor.readonly = False
            
            # Умный ход: если папка сохранения ещё не задана, подхватываем родительскую папку загруженного файла
            if not self.save_root_dir:
                self.save_root_dir = file_path.parent
                
            self.refresh_pipeline_paths()
                
        except Exception as e:
            self.editor.text = f"# ERROR: Failed to load external file: {e}"

    def on_config_changed(self, instance, text):
        """Listens to text updates in Lang field or format Spinner and updates destinations."""
        self.refresh_pipeline_paths()

    # ---------------------------------------------------------------------------
    # PIPELINE PATH RE-CALCULATION ENVIRONMENT
    # ---------------------------------------------------------------------------
    def refresh_pipeline_paths(self):
        """Dynamically builds absolute destination path models safely verifying structural integrity."""
        if not self.save_root_dir:
            return
            
        lang_code = self.txt_lang.text.strip().lower()
        if not lang_code:
            lang_code = "ru"

        target_ext = self.spn_format.text.strip().lower()

        # Защита от дублирования: проверяем, не выбрал ли пользователь уже конечную папку языка
        if self.save_root_dir.name in ("ru", "en", "es", "zh", "fr") or "res/locale" in str(self.save_root_dir):
            locale_root = self.save_root_dir.parent if self.save_root_dir.name in ("ru", "en", "es", "zh", "fr") else self.save_root_dir
            self.temp_json_path = locale_root / "extracted_keys.json"
            if self.save_root_dir.name in ("ru", "en", "es", "zh", "fr"):
                self.target_file_path = self.save_root_dir / f"strings.{target_ext}"
            else:
                self.target_file_path = locale_root / lang_code / f"strings.{target_ext}"
        else:
            locale_root = self.save_root_dir / "res" / "locale"
            self.temp_json_path = locale_root / "extracted_keys.json"
            self.target_file_path = locale_root / lang_code / f"strings.{target_ext}"
        
        self.lbl_destination.text = f"[Destination]: {self.target_file_path.resolve()}"

    def execute_extraction_pipeline(self):
        """Runs strings harvesting over scan target and syncs data to text screen layout."""
        if not self.scan_dir or not self.target_file_path:
            return

        LocalizationToolchain.extract_text_literals(self.scan_dir, self.temp_json_path)
        
        with open(self.temp_json_path, "r", encoding="utf-8") as f:
            raw_dict = json.load(f)

        target_ext = self.spn_format.text.strip().lower()
        self.target_file_path.parent.mkdir(parents=True, exist_ok=True)
        
        if target_ext == "json":
            with open(self.target_file_path, "w", encoding="utf-8") as f:
                json.dump(raw_dict, f, ensure_ascii=False, indent=4)
        else:
            TextDataMapper.save_dict(raw_dict, self.target_file_path)

        text_content = TextDataMapper.dict_to_txt(raw_dict)
        self.editor.text = text_content
        self.editor.readonly = False

    # ---------------------------------------------------------------------------
    # BUSINESS WORKSPACE ACTIONS WITH FRIENDLY VALIDATIONS (Умные проверки)
    # ---------------------------------------------------------------------------
    def save_editor_content(self, instance):
        """Dumps UI text input area straight to targets with active guard validation."""
        # ПРОВЕРКА 1: Проверяем, есть ли вообще текст для сохранения
        if self.editor.readonly or not self.editor.text.strip() or self.editor.text.startswith("# Use buttons"):
            self.editor.text = "# ERROR: Nothing to save! Please scan python code or load an existing file first."
            return

        # ПРОВЕРКА 2: Проверяем, выбрана ли директория назначения
        if not self.target_file_path:
            self.editor.text = (
                "# ERROR: Destination folder path is missing!\n"
                "# Please click 'Choose Save Destination' to specify where to write the file."
            )
            return

        try:
            # Превращаем текст экрана в словарь в RAM
            edited_dict = TextDataMapper.txt_to_dict(self.editor.text, strip_quotes=True)
        except Exception as e:
            self.editor.text = f"# SYNTAX ERROR IN EDITOR TEXT:\n# {e}\n\n{self.editor.text}"
            return

        # Запись на диск
        self.target_file_path.parent.mkdir(parents=True, exist_ok=True)
        target_ext = self.spn_format.text.strip().lower()

        if target_ext == "json":
            with open(self.target_file_path, "w", encoding="utf-8") as f:
                json.dump(edited_dict, f, ensure_ascii=False, indent=4)
        else:
            TextDataMapper.save_dict(edited_dict, self.target_file_path)
        
        # Обновляем кэш JSON для инжектора
        if self.temp_json_path:
            self.temp_json_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.temp_json_path, "w", encoding="utf-8") as f:
                json.dump(edited_dict, f, ensure_ascii=False, indent=4)
                
        print(f"[LocalizationTool] Masterfully saved at: {self.target_file_path}")

    def run_macro_injection(self, instance):
        """Runs the python code parser with strong error diagnostics fallback handles."""
        # ПРОВЕРКА 1: Выбрана ли папка с кодом
        if not self.scan_dir:
            self.editor.text = (
                "# ERROR: Cannot inject macros! Python source code path is missing.\n"
                "# Please click 'Scan Python Code' first so the tool knows which files to modify."
            )
            return

        # ПРОВЕРКА 2: Есть ли кэш-файл со связями ключей
        if not self.temp_json_path or not self.temp_json_path.exists():
            self.editor.text = (
                "# ERROR: Mapping configurations file (extracted_keys.json) is missing.\n"
                "# Please scan the python code again before running injection."
            )
            return

        self.save_editor_content(None)

        with open(self.temp_json_path, "r", encoding="utf-8") as f:
            saved_map = json.load(f)

        user_replacement_map = {text: key for key, text in saved_map.items()}
        LocalizationToolchain.inject_translation_macros(self.scan_dir, user_replacement_map)
        
        self.editor.text = (
            "# PIPELINE COMPLETE AND INJECTED SUCCESSFULLY!\n"
            "# 1. All raw text strings converted into macro hooks inside code.\n"
            "# 2. Clean retranslate_ui(self) structures appended at class scopes.\n"
            "# 3. Open your python source files inside VS Code to verify the clean results!"
        )
