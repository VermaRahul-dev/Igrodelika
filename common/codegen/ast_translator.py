from __future__ import annotations

from typing import Dict, Optional

from common.ast.ast_parser import AstParser

from .registry import get_codegen


class AstTranslator:
    """
    Translate source code from `source_lang` to `target_lang` via AST.

    Example:
        translator = AstTranslator("py", "kt")
        kt_code = translator.translate(py_code)
    """

    def __init__(
        self,
        source_lang: str,
        target_lang: str,
        import_mapping: Optional[Dict[str, str]] = None,
    ):
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.parser = AstParser(lang=source_lang)
        self.import_mapping = import_mapping or {}

    def translate(self, source_code: str) -> str:
        """Parse `source_code` and generate target-language source."""
        module = self.parser.parse(source_code)
        if module.errors:
            err = module.errors[0]
            raise RuntimeError(f"Parse error: {err.message} at pos {err.pos}")

        codegen_cls = get_codegen(self.target_lang)
        codegen = codegen_cls(module, self.import_mapping)
        return codegen.generate()

    def translate_file(self, path: str, encoding: str = "utf-8") -> str:
        """Read source file and translate it."""
        with open(path, "r", encoding=encoding) as f:
            return self.translate(f.read())