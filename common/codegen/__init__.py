"""
Code generation layer: AST → source code for target languages.

Public API:
    from common.codegen import AstTranslator, register_codegen, get_codegen

    translator = AstTranslator(source_lang="py", target_lang="py")
    output = translator.translate("class Foo: pass")

To add a new target language:
    from common.codegen import register_codegen
    from common.codegen.codegen_base import CodeGen

    class CodegenKotlin(CodeGen):
        language = "kt"
        def generate(self) -> str: ...

    register_codegen("kt", CodegenKotlin)
"""

from .ast_translator import AstTranslator
from .codegen_base import CodegenBase

# -------------------------------------------------------------------------
# Built-in codegens (auto-registered on import)
# -------------------------------------------------------------------------
from .codegen_python import CodegenPython
from .registry import get_codegen, list_codegens, register_codegen

register_codegen("py", CodegenPython)

from .codegen_kotlin import CodegenKotlin

register_codegen("kt", CodegenKotlin)

# TODO: uncomment when implemented
# from .codegen_kotlin import CodegenKotlin
# register_codegen("kt", CodegenKotlin)
#
# from .codegen_cpp import CodegenCpp
# register_codegen("cpp", CodegenCpp)
#
# from .codegen_java import CodegenJava
# register_codegen("java", CodegenJava)
#
# from .codegen_js import CodegenJS
# register_codegen("js", CodegenJS)
#
# from .codegen_swift import CodegenSwift
# register_codegen("swift", CodegenSwift)


__all__ = [
    "CodegenBase",
    "AstTranslator",
    "register_codegen",
    "get_codegen",
    "list_codegens",
    "CodegenPython",
    "CodegenKotlin"
]