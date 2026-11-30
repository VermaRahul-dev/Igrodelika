from __future__ import annotations

from .ast_parser_class import AstParserClass


class AstParser(AstParserClass):
    """
    Entry point of the AST parser pipeline.

    Full MRO chain:

        AstParserA
          └── AstParserExpression
                └── AstParserWorkflow
                      └── AstParserFunc
                            └── AstParserGenerics
                                  └── AstParserClass
                                        └── AstParser   ← here

    `parse()` (source_code, file_path) → ModuleNode — the public entry point.
    All language-specific behavior is delegated to `lang_helper`
    (see `BaseHelper` and its subclasses).
    """
    pass