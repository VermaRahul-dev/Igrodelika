import json
import re
from pathlib import Path
from typing import Any, Dict, List


class LocalizationToolchain:
    """
    Automation toolchain helper for extraction and code injection operations.
    Supports standard text literals and Python f-strings with automatic .format() routing.
    """

    # Fully featured Regex pattern that safely captures structural prefixes (self., button.)
    LITERAL_REGEX = re.compile(
        r'\b(?P<prefix>[\w\.]*)(text|title)\s*=\s*(?P<is_f>f?)(?P<quote>\'\'\'|"""|\'|")(?P<content>.*?)(?P=quote)',
        re.DOTALL
    )

    @classmethod
    def extract_text_literals(cls, src_dir: str | Path, output_file: str | Path) -> None:
        """
        Scans all Python files recursively, extracts raw string text and f-string definitions,
        and saves them into a JSON map under auto-generated keys (key001, key002...).
        """
        extracted_map: Dict[str, str] = {}
        key_counter = 1
        
        for file_path in Path(src_dir).rglob("*.py"):
            if "localization" in file_path.parts or "venv" in file_path.parts:
                continue
                
            content = file_path.read_text(encoding="utf-8")
            
            for match in cls.LITERAL_REGEX.finditer(content):
                text_value = match.group("content")
                if not text_value.strip() or text_value.replace(".", "", 1).isdigit():
                    continue
                
                if text_value not in extracted_map.values():
                    generated_key = f"key{key_counter:03d}"
                    extracted_map[generated_key] = text_value
                    key_counter += 1

        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if output_file:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(extracted_map, f, ensure_ascii=False, indent=4)
            
        print(f"[Toolchain] Successfully extracted {len(extracted_map)} items into '{output_file}'")

    @classmethod
    def inject_translation_macros(cls, src_dir: str | Path, replacement_dictionary: Dict[str, str]) -> None:
        """
        Smart Injector (No Anchors Needed): Scans source files, extracts raw text,
        and safely appends or updates the retranslate_ui(self) method at the end of the class.
        """
        for file_path in Path(src_dir).rglob("*.py"):
            if "localization" in file_path.parts or "venv" in file_path.parts:
                continue
                
            original_content = file_path.read_text(encoding="utf-8")
            
            # Temporary state containers for the single-file context processing
            context = {
                "replacement_dict": replacement_dictionary,
                "collected_macros": [],
                "has_replaced": False,
                "base_indent": "    ",
                "raw_content": original_content
            }

            # 1. Run the regex substitution using our beautifully isolated class method!
            # We pass the context dict by reference so it accumulates state records dynamically
            modified_content = cls.LITERAL_REGEX.sub(
                lambda m: cls._process_match_replacement(m, context), 
                original_content
            )
            
            if not context["has_replaced"]:
                continue

            # 2. Inject self.retranslate_ui() trigger into __init__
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
            
            # Scenario A: The method ALREADY EXISTS -> append new lines to it
            if "def retranslate_ui(self):" in content_to_parse:
                final_content = cls._append_to_existing_method(content_to_parse, context["collected_macros"])
            # Scenario B: Method DOES NOT exist -> create a clean one at the very end of the file
            else:
                final_content = cls._generate_new_method_at_end(content_to_parse, context["collected_macros"], context["base_indent"])

            # 4. Write perfectly clean code back to workspace disk
            file_path.write_text(final_content, encoding="utf-8")
            print(f"[Smart Toolchain] Processed clean injection successfully for '{file_path}'")

    @classmethod
    def _process_match_replacement(cls, match: re.Match, context: Dict[str, Any]) -> str:
        """Analyzes a specific regex match and builds a gettext macro representation inside the context."""
        prefix = match.group("prefix") or ""
        attribute_name = prefix + match.group(2)   
        is_f_string = bool(match.group("is_f"))
        raw_text_content = match.group("content")
        
        replacement_dictionary = context["replacement_dict"]
        
        if raw_text_content in replacement_dictionary:
            human_key = replacement_dictionary[raw_text_content]
            context["has_replaced"] = True
            
            # Deduce formatting indentation bounds dynamically
            start_pos = match.start()
            line_start = context["raw_content"].rfind('\n', 0, start_pos) + 1
            current_indent = context["raw_content"][line_start:start_pos]
            if current_indent.strip() == "" and len(current_indent) > 0:
                context["base_indent"] = current_indent

            if is_f_string:
                variables = list(set(re.findall(r'{(.*?)}', raw_text_content)))
                format_args = ", ".join([f"{var}={var}" for var in variables if var.strip()])
                macro_line = f'{attribute_name} = _("{human_key}").format({format_args})'
            else:
                macro_line = f'{attribute_name} = _("{human_key}")'
                
            context["collected_macros"].append(macro_line)
            return "# Replaced by Localization Toolchain"
        
        return match.group(0)

    @staticmethod
    def _append_to_existing_method(content: str, macro_lines: List[str]) -> str:
        """Locates the bounds of an existing retranslate_ui method and appends new macros into it."""
        updated_lines = []
        inside_method = False
        method_indent_len = 0
        last_method_line_idx = -1
        
        lines_list = content.splitlines()
        
        for idx, line in enumerate(lines_list):
            if "def retranslate_ui(self)" in line:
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
