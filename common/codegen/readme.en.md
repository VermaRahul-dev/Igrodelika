# common/codegen

AST → source code generation for multiple target languages.

Part of **Igrodelika AST Parser**. Uses `common.ast` to parse source code
and generates target-language code from the normalized AST.

---

## Public API

```python
from common.codegen import AstTranslator

translator = AstTranslator(source_lang="py", target_lang="py")
output: str = translator.translate("class Foo: pass")