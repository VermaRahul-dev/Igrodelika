from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Union

from .enums import *


@dataclass(kw_only=True)
class ASTNode:
    """The root of everything in Igrodelika AST."""
    line_number: int = 0
    col_offset: int = 0
    pos: int = 0 # добавил сейчас
    pos_after: int = 0 # добавил сейчас

@dataclass(kw_only=True)
class ErrorNode(ASTNode):
    message: str
    filename: str
    bad_line: str

@dataclass(kw_only=True)
class AnnotationNode(ASTNode):
    """Декораторы и аннотации: @Override, @JvmStatic."""
    name: str
    arguments: List[BaseExpression] = field(default_factory=list)

@dataclass(kw_only=True)
class TypeNode(ASTNode):
    """Flyweight representation of types: int, list, kivy.BoxLayout."""
    name: str
    arguments: List['TypeNode'] = field(default_factory=list)
    is_primitive: bool = False

@dataclass(kw_only=True)
class GenericNode(ASTNode):
    """
    Описание параметра дженерика/шаблона, например: <T> или <T : Comparable>.
    """
    name: str  # Имя параметра типа (например, 'T', 'K', 'V')
    bound: Optional[TypeNode] = None  # Ограничение типа (например, Comparable в T : Comparable)

@dataclass(kw_only=True)
class CommentNode(ASTNode):
    text: str  # Чистый текст комментария/документации (без символов #, //, ''', """)
    
    # Флаг типа: 'inline' (# / //), 'block' (''' / /*)
    type: str = "inline"  
    
    # True, если это структурный Docstring (""") или KDoc (/**), требующий внимания локализации
    is_doc: bool = False  

@dataclass(kw_only=True)
class BaseExpression(ASTNode):
    """Base class for all evaluable entities (math, calls, literals, collections)."""
    pass

@dataclass(kw_only=True)
class AccessNode(BaseExpression):
    """Выражение навигации и доступа к элементам: object.property или namespace::member."""
    object: BaseExpression  # Левая часть (VariableNode, CallNode или другой AccessNode)
    property: str           # Правая часть (строковое имя целевого свойства/метода/поля)

@dataclass(kw_only=True)
class VariableNode(BaseExpression):
    name: str
    type_hint: Optional[TypeNode] = None         # Аннотация типа (например, : int)
    initial_value: Optional[BaseExpression] = None # Дефолтное значение (например, = 10)
    
    # Флаги для мультиязычности (важно для Kotlin/Swift)
    is_mutable: bool = True   # True для var / обычных переменных, False для val / const
    is_vararg: bool = False    # Поддержка *args в Python или vararg в Kotlin
    is_kwarg: bool = False     # Поддержка **kwargs в Python

@dataclass(kw_only=True)
class MethodNode(ASTNode):
    """Каноническое описание функции или метода класса."""
    name: str
    # Параметры теперь — это просто список универсальных узлов значений/переменных!
    parameters: List[VariableNode] = field(default_factory=list)
    return_type: Optional[TypeNode] = None
    body: List[ASTNode] = field(default_factory=list)
    docstring: Optional[CommentNode] = None
    generics: List[GenericNode] = field(default_factory=list)
    access: Optional[AccessLevel] = None
    is_static: bool = False       # @staticmethod в Python, static в C++/C#
    is_class_level: bool = False   # @classmethod в Python
    is_instance_level: bool = True # Обычный метод экземпляра (имеет self / this)
    is_global: bool = False       # Автономная функция, объявленная вне класса (в корне модуля)
    annotations: List[AnnotationNode] = field(default_factory=list)
    first_param_is_this: bool = False

@dataclass(kw_only=True)
class PropertyNode(ASTNode):
    name: str
    type_hint: Optional[TypeNode] = None
    initial_value: Optional[BaseExpression] = None  # Например: hp = 100 или visible = True

    # --- ФЛАГИ ОБЛАСТИ ВИДИМОСТИ (Scope Flags) ---
    is_mutable: bool = True
    access: Optional[AccessLevel] = None
    is_static: bool = False     # @staticmethod в Python, static в C++/C#
    is_class_level: bool = False # Переменная самого класса (class_members в Python)
    is_instance_level: bool = True # Переменная экземпляра (создается в __init__ или self.*)

    # --- ВЫЧИСЛЯЕМАЯ ЛОГИКА (Геттеры и Сеттеры) ---
    # Если списки пустые — это обычное поле данных (Field). 
    # Если наполнены — это вычисляемое свойство (@property / custom getters).
    getter_method: Optional[MethodNode] = None
    setter_method: Optional[MethodNode] = None
    docstring: Optional[CommentNode] = None
    annotations: List[AnnotationNode] = field(default_factory=list)

@dataclass(kw_only=True)
class ClassNode(ASTNode):
    name: str
    base_types: List[TypeNode] = field(default_factory=list)
    is_interface: bool = False
    is_value_type: bool = False
    is_frozen: bool = False 
    generics: List[GenericNode] = field(default_factory=list)
    body: List[ASTNode] = field(default_factory=list)   # ← единое тело
    specifiers: List[str] = field(default_factory=list) 
    docstring: Optional[CommentNode] = None
    annotations: List[AnnotationNode] = field(default_factory=list)

@dataclass(kw_only=True)
class StatementNode(ASTNode):
    type: StatementType
    target: Optional[BaseExpression] = None  
    value: Optional[BaseExpression] = None   
    condition: Optional[BaseExpression] = None     
    collection: Optional[BaseExpression] = None    
    update: Optional[ASTNode] = None  # одиночный `step` (i++)
    body: List[ASTNode] = field(default_factory=list)
    else_body: List[ASTNode] = field(default_factory=list)

    # --- C-style for(init; cond; step) with comma-separated sections ---
    # `for (i = 2, j = 30; ...; i++, j++)`
    # `inits` / `updates` пусты, если секция не comma-separated.
    # Если заполнены — `target` / `update` содержат только первый элемент
    # (для обратной совместимости с однокомпонентными циклами).
    inits: List[ASTNode] = field(default_factory=list)
    updates: List[ASTNode] = field(default_factory=list)

# =====================================================================
# EXPRESSIONS LAYER 
# =====================================================================
@dataclass(kw_only=True)
class RangeNode(BaseExpression):
    """
    Represents a range expression (e.g., '1..10' in Kotlin or '1...10' in Swift).
    Evaluates to a sequence or iterable collection object.
    """
    left: BaseExpression      # Левая граница диапазона (например, LiteralNode(value=1))
    right: BaseExpression     # Правая граница диапазона (например, VariableNode(name='x'))
    operator: str             # Строковое представление оператора (например, "..", "...", "..<")

@dataclass(kw_only=True)
class LiteralNode(BaseExpression):
    """Constants: 5, 3.14, "Hello", True, None."""
    value: Union[int, float, str, bool, None]

@dataclass(kw_only=True)
class BinaryOpNode(BaseExpression):
    """Math and comparison actions: a * b or x > 5."""
    left: BaseExpression
    op: str
    right: BaseExpression

@dataclass(kw_only=True)
class UnaryOpNode(BaseExpression):
    """Унарные операции: -x, not flag."""
    op: str
    operand: BaseExpression
    is_postfix: bool = False

@dataclass(kw_only=True)
class TernaryOpNode(BaseExpression):
    """Тернарный оператор: true_expr if condition else false_expr."""
    condition: BaseExpression
    true_expr: BaseExpression
    false_expr: BaseExpression

@dataclass(kw_only=True)
class CallNode(BaseExpression):
    """Invocations and function execution calls: print("Hello")."""
    callee: BaseExpression
    arguments: List[BaseExpression] = field(default_factory=list)

# Collections (Expressions that evaluate to container objects)
@dataclass(kw_only=True)
class ListNode(BaseExpression):
    """Array/List expressions: [1, 2, 3] or [] (Kivy/Python matching lists)."""
    elements: List[BaseExpression] = field(default_factory=list)
    type_meta: Optional[str] = None

@dataclass(kw_only=True)
class DictNode(BaseExpression):
    """Map/Dictionary key-value structures expressions: {'a': 1} or {}."""
    keys: List[BaseExpression] = field(default_factory=list)
    values: List[BaseExpression] = field(default_factory=list)
    type_meta: Optional[str] = None

@dataclass(kw_only=True)
class TupleNode(BaseExpression):
    """Immutable sequence layout structures expressions: (1, 2, 3)."""
    elements: List[BaseExpression] = field(default_factory=list)
    type_meta: Optional[str] = None

@dataclass(kw_only=True)
class ModuleNode(ASTNode):
    file_path: str = ""
    source_bytes: bytes = None
    imports: Set[str] = field(default_factory=set)
    errors: List[ErrorNode] = field(default_factory=list)
    global_body: List[ASTNode] = field(default_factory=list)
    ts_node: Any = None

    @property
    def classes(self) -> Dict[str, ClassNode]:
        """Динамический поисковый индекс классов."""
        return {node.name: node for node in self.global_body if isinstance(node, ClassNode)}

    @property
    def global_functions(self) -> Dict[str, MethodNode]:
        """Динамический поисковый индекс глобальных функций."""
        return {node.name: node for node in self.global_body if isinstance(node, MethodNode)}


@dataclass(kw_only=True)
class NewNode(BaseExpression):
    type_ref: TypeNode
    arguments: List[BaseExpression] = field(default_factory=list)


@dataclass(kw_only=True)
class SubscriptNode(BaseExpression):
    """
    Subscript expression: `obj[index]`, `obj[start:stop]`, `obj[start:stop:step]`.
    """
    value: BaseExpression                       # объект (list/dict/str/...)
    index: Optional[BaseExpression] = None      # одиночный индекс `a[0]`, `a['k']`
    slice_start: Optional[BaseExpression] = None  # `a[1:3]` — start
    slice_stop: Optional[BaseExpression] = None   # `a[1:3]` — stop
    slice_step: Optional[BaseExpression] = None   # `a[::2]` — step


@dataclass(kw_only=True)
class EnumNode(ASTNode):
    name: str
    members: List[VariableNode] = field(default_factory=list)  # RED=1, GREEN=2, ...
    base_types: List[TypeNode] = field(default_factory=list)
    annotations: List[AnnotationNode] = field(default_factory=list)

@dataclass(kw_only=True)
class AccessSpecifierNode(ASTNode):
    """C++ access block: `public:`, `private:`, `protected:`."""
    access: AccessLevel