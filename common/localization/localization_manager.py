
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Импортируем наш фасад для работы с текстовым форматом
# Import our custom mapping tool
from common.utils.serialization import TextDataMapper


class LocalizationManager:
    """
    Manages internationalization (i18n). Automatically detects system language,
    loads translation dictionaries (JSON or Custom Text format), merges localized
    resources from separate widgets, and provides lookup and live updates.

    IMPORTANT FOR F-STRINGS / DYNAMIC TRANSLATIONS:
    If a translation contains dynamic variables (templated with curly braces {}),
    the file assets must preserve the exact variable names, and the Python code
    MUST invoke the .format() method immediately after the translation macro.
    
    Translation File Example:
        widget.status: "Loaded {count} files in project {name}"
        
    Python Code Example:
        self.text = _("widget.status").format(count=count, name=name)
    """
    _current_locale: str = "en"
    _translations: Dict[str, str] = {}
    _global_dir: Optional[Path] = None
    
    # Keeps track of active observers and their unique locale directories
    # Format: [(widget_instance, Optional[Path]), ...]
    _observers: List[Tuple[Any, Optional[Path]]] = []

    @classmethod
    def detect_system_locale(cls) -> str:
        """Detects the current operating system language across all platforms."""
        try:
            plyer_l10n = __import__('plyer.l10n', fromlist=['l10n'])
            sys_lang = plyer_l10n.language
            if sys_lang and len(sys_lang) >= 2:
                return sys_lang[:2].lower()
        except (ImportError, AttributeError, Exception):
            pass

        try:
            import locale
            sys_lang, _ = locale.getlocale()
            if sys_lang and len(sys_lang) >= 2:
                return sys_lang[:2].lower()
        except Exception:
            pass

        try:
            sys_lang, _ = locale.getdefaultlocale()
            if sys_lang and len(sys_lang) >= 2:
                return sys_lang[:2].lower()
        except Exception:
            pass

        return "en"

    @classmethod
    def initialize(cls, global_locale_dir: str | Path, user_override: Optional[str] = None) -> None:
        """Initializes the manager and loads baseline global dictionary assets."""
        cls._current_locale = user_override if user_override else cls.detect_system_locale()
        cls._global_dir = Path(global_locale_dir)
        cls._translations.clear()
        
        # Load global baseline definitions
        cls.load_locale_directory(cls._global_dir)

    @classmethod
    def get_current_locale(cls) -> str:
        """Returns the currently active 2-letter locale string."""
        return cls._current_locale

    @classmethod
    def set_locale(cls, new_locale: str) -> None:
        """
        Switches the active language at runtime, cleans old state,
        reloads global assets, reloads all active widget-scoped assets,
        and finally notifies all observers to refresh their UI text.
        """
        cls._current_locale = new_locale.lower()
        cls._translations.clear()
        
        # 1. Reload global definitions first if available
        if cls._global_dir and cls._global_dir.exists():
            cls.load_locale_directory(cls._global_dir)
            
        # 2. Automatically reload localized assets for all registered widgets!
        for _, widget_locale_dir in cls._observers:
            if widget_locale_dir and widget_locale_dir.exists():
                cls.load_locale_directory(widget_locale_dir)
                
        # 3. Trigger UI re-translation across all live components
        cls.notify_observers()

    @classmethod
    def load_locale_directory(cls, directory_path: str | Path) -> None:
        """Scans a language subfolder and merges its files into the live runtime database."""
        base_dir = Path(directory_path)
        lang_subfolder = base_dir / cls._current_locale

        if not lang_subfolder.exists() or not lang_subfolder.is_dir():
            return

        for file_path in lang_subfolder.glob("*"):
            if file_path.is_file() and file_path.suffix in (".txt", ".json"):
                cls._merge_file_data(file_path)

    # --- OBSERVER PATTERN METHODS (OBSERVER / WATCHER REGISTRATION) ---

    @classmethod
    def register_widget(cls, widget: Any, local_locale_dir: Optional[str | Path] = None) -> None:
        """
        Registers a widget for runtime language change notifications.
        If local_locale_dir is provided, its assets are tracked and reloaded automatically on switch.
        """
        dir_path = Path(local_locale_dir) if local_locale_dir else None
        
        # Prevent duplicate registrations
        if not any(obs == widget for obs, _ in cls._observers):
            cls._observers.append((widget, dir_path))
            
        # If the widget registered late and brought its own directory, load its files immediately
        if dir_path:
            cls.load_locale_directory(dir_path)

    @classmethod
    def unregister_widget(cls, widget: Any) -> None:
        """Removes a widget from the notification system to prevent memory leaks."""
        cls._observers = [(obs, path) for obs, path in cls._observers if obs != widget]

    @classmethod
    def notify_observers(cls) -> None:
        """Loops through active widgets and triggers their text refresh interface method."""
        for widget, _ in cls._observers:
            if hasattr(widget, 'retranslate_ui'):
                try:
                    widget.retranslate_ui()
                except Exception as e:
                    print(f"[Localization Warning] Retranslation failed for '{widget.__class__.__name__}': {e}", file=sys.stderr)

    # --- CORE TRANSLATION LOGIC ---

    @classmethod
    def _merge_file_data(cls, file_path: Path) -> None:
        """Parses a specific asset file and flattens it into lookup states."""
        try:
            raw_data: Dict[str, Any] = {}
            if file_path.suffix == ".txt":
                raw_data = TextDataMapper.load_dict(file_path, strip_quotes=True)
            elif file_path.suffix == ".json":
                with open(file_path, "r", encoding="utf-8") as f:
                    raw_data = json.load(f)

            flattened = cls._flatten_dict(raw_data)
            cls._translations.update(flattened)
        except Exception as e:
            print(f"[Localization Error] Failed to read '{file_path}': {e}", file=sys.stderr)

    @classmethod
    def translate(cls, key: str) -> str:
        return cls._translations.get(key, key)

    @staticmethod
    def _flatten_dict(d: dict, parent_key: str = '', sep: str = '.') -> dict:
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(LocalizationManager._flatten_dict(v, new_key, sep=sep).items())
            else:
                items.append((new_key, str(v)))
        return dict(items)


def _(key: str) -> str:
    return LocalizationManager.translate(key)
