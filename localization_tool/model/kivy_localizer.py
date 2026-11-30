import re
from pathlib import Path
from typing import Any, Dict, List

from common.localization.base_localizer import BaseLocalizer, FormatMode


class KivyLocalizer(BaseLocalizer):

    PLATFORM: str = "kivy-python"
    
    def __init__(self, mode: FormatMode = FormatMode.JSON):
        super().__init__(mode)
        # Ограничиваемся только Python-файлами для инжекции методов
        self.extensions = {".py"}
        
        # Исправленный паттерн: ленивый префикс [\w\.]*? теперь ловит имена с подчеркиванием (my_text)
        self.pattern = re.compile(
            r'\b(?P<prefix>[\w\.]*?)(text|title)\s*=\s*(?P<is_f>f?)(?P<quote>\'\'\'|"""|\'|")(?P<content>.*?)(?P=quote)',
            re.DOTALL
        )

    def _scan_in_file(self, src_path: Path, dst: dict) -> int:
        """Реализация абстрактного метода: сканирует файл и собирает уникальные строки."""
        if "localization" in src_path.parts or "venv" in src_path.parts:
            return 0
            
        content = src_path.read_text(encoding="utf-8")
        count = 0
        counter = len(dst) + 1  # Запускаем ваш ручной инкремент счетчика
        
        for match in self.pattern.finditer(content):
            text_value = match.group("content")
            
            # Пропускаем пустые строки или чистые числа (их переводить не нужно)
            if not text_value.strip() or text_value.replace(".", "", 1).isdigit():
                continue
            
            # Нормализуем переносы строк для кроссплатформенности
            text_value = text_value.replace('\r', '')
            
            if text_value not in dst.values():
                generated_key = f"msg_{counter}"
                dst[generated_key] = text_value
                counter += 1
                count += 1
                
        return count

    def _replace_in_file(self, src_file: Path, src_translation_dict: dict) -> None:
        """
        Реализация абстрактного метода: производит инжекцию макросов 
        и автоматически формирует retranslate_ui(self) в конце классов.
        """
        if "localization" in src_file.parts or "venv" in src_file.parts:
            return
            
        original_content = src_file.read_text(encoding="utf-8")
        
        # Контекст для обработки текущего файла
        context = {
            "replacement_dict": src_translation_dict,  # Это инвертированный словарь (текст -> ключ)
            "collected_macros": [],
            "has_replaced": False,
            "base_indent": "    ",
            "raw_content": original_content
        }

        # 1. Заменяем строки в коде на маркер-заглушку и собираем макросы
        modified_content = self.pattern.sub(
            lambda m: self._process_match_replacement(m, context), 
            original_content
        )
        
        if not context["has_replaced"]:
            return  # Если в файле нечего было переводить, выходим

        # 2. Внедряем вызов self.retranslate_ui() внутрь __init__ вместо заглушек
        lines = modified_content.splitlines()
        injected_trigger = False
        cleaned_lines = []
        for line in lines:
            if "# Replaced by Localization Toolchain" in line:
                if not injected_trigger:
                    indent_len = len(line) - len(line.lstrip())
                    cleaned_lines.append(f"{' ' * indent_len}self.retranslate_ui()")
                    injected_trigger = True
                continue
            cleaned_lines.append(line)

        content_to_parse = "\n".join(cleaned_lines)
        
        # 3. Дописываем или обновляем метод retranslate_ui
        if "def retranslate_ui(self):" in content_to_parse:
            final_content = self._append_to_existing_method(content_to_parse, context["collected_macros"])
        else:
            final_content = self._generate_new_method_at_end(content_to_parse, context["collected_macros"], context["base_indent"])

        # 4. Сохраняем обновленный рабочий код
        src_file.write_text(final_content, encoding="utf-8")
        print(f"[KivyLocalizer] Successfully injected localization layout into '{src_file}'")

    def _process_match_replacement(self, match: re.Match, context: Dict[str, Any]) -> str:
        """Анализирует совпадение и формирует строку макроса для перевода."""
        prefix = match.group("prefix") or ""
        attr_name = match.group(2)  # text или title
        attribute_full = prefix + attr_name   
        is_f_string = bool(match.group("is_f"))
        raw_text_content = match.group("content").replace('\r', '') # Нормализуем
        
        replacement_dictionary = context["replacement_dict"]
        
        if raw_text_content in replacement_dictionary:
            msg_key = replacement_dictionary[raw_text_content]
            context["has_replaced"] = True
            
            # Динамически вычисляем отступ текущей строки
            start_pos = match.start()
            line_start = context["raw_content"].rfind('\n', 0, start_pos) + 1
            current_indent = context["raw_content"][line_start:start_pos]
            if current_indent.strip() == "" and len(current_indent) > 0:
                context["base_indent"] = current_indent

            # ПОДДЕРЖКА F-СТРОК: вытягиваем переменные {var} и превращаем в .format(var=var)
            if is_f_string:
                variables = list(set(re.findall(r'{(.*?)}', raw_text_content)))
                format_args = ", ".join([f"{var}={var}" for var in variables if var.strip() and not var.isdigit()])
                macro_line = f'{attribute_full} = _("{msg_key}").format({format_args})' if format_args else f'{attribute_full} = _("{msg_key}")'
            else:
                macro_line = f'{attribute_full} = _("{msg_key}")'
                
            context["collected_macros"].append(macro_line)
            return "# Replaced by Localization Toolchain"
        
        return match.group(0)

    @staticmethod
    def _append_to_existing_method(content: str, macro_lines: List[str]) -> str:
        """Находит границы уже существующего метода retranslate_ui и дописывает туда новые макросы."""
        updated_lines = []
        inside_method = False
        method_indent_len = 0
        last_method_line_idx = -1
        
        lines_list = content.splitlines()
        
        for idx, line in enumerate(lines_list):
            if "def retranslate_ui(self):" in line:
                inside_method = True
                method_indent_len = len(line) - len(line.lstrip())
                last_method_line_idx = idx
                continue
            
            if inside_method:
                if line.strip() == "": 
                    continue
                current_indent_len = len(line) - len(line.lstrip())
                if current_indent_len <= method_indent_len:
                    inside_method = False
                else:
                    last_method_line_idx = idx
        
        for idx, line in enumerate(lines_list):
            updated_lines.append(line)
            if idx == last_method_line_idx:
                for macro in macro_lines:
                    updated_lines.append(f"{' ' * (method_indent_len + 4)}{macro}")
                    
        return "\n".join(updated_lines)

    @staticmethod
    def _generate_new_method_at_end(content: str, macro_lines: List[str], base_indent: str) -> str:
        """Appends a beautifully formatted new retranslate_ui method to the very end of the file content."""
        method_block = [
            "",
            f"{base_indent}def retranslate_ui(self):",
            f"{base_indent}    \"\"\"Automatically compiled by Igrodelika Toolchain.\"\"\""
        ]
        for macro in macro_lines:
            method_block.append(f"{base_indent}    {macro}")
        
        return content + "\n" + "\n".join(method_block) + "\n"