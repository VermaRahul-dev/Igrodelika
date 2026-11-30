# common/codegen

AST → source generation for multiple target languages.

Часть проекта **Igrodelika AST Parser**. Использует `common.ast` для парсинга
исходного кода и генерирует код целевого языка из нормализованного AST.

---

## Публичный API

```python
from common.codegen import AstTranslator

translator = AstTranslator(source_lang="py", target_lang="py")
output: str = translator.translate("class Foo: pass")