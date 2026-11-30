from typing import Any, Generator, Tuple

from .enums import *
from .types import *


def walk_ast_with_depth(node: Any, current_depth: int = 0) -> Generator[Tuple[Any, int], None, None]:
    """
    Рекурсивно обходит AST-дерево и возвращает пары: (узел, уровень_вложенности).
    Защищен от проблем с импортами isinstance.
    """
    # Проверяем, что это объект нашего AST (у него есть координаты или имя класса)
    if hasattr(node, '__dataclass_fields__'):
        yield node, current_depth
        
        # Обходим все атрибуты ноды через vars()
        for attr_name, attr_value in vars(node).items():
            if not attr_value:
                continue
                
            # 1. Если внутри список (body, global_body, base_types...)
            if isinstance(attr_value, list):
                for item in attr_value:
                    yield from walk_ast_with_depth(item, current_depth + 1)
                    
            # 2. Если внутри словарь (methods...)
            elif isinstance(attr_value, dict):
                for item in attr_value.values():
                    yield from walk_ast_with_depth(item, current_depth + 1)
                    
            # 3. Если это одиночный вложенный узел (initial_value, iterator, left, right...)
            elif hasattr(attr_value, '__dataclass_fields__'):
                yield from walk_ast_with_depth(attr_value, current_depth + 1)

def print_ast_tree(module_node: ModuleNode):
    """
    Печатает структуру AST в виде наглядного текстового дерева с отступами.
    """
    print(f"=== AST TREE FOR: {module_node.file_path or 'inline_code'} ===")
    
    for node, depth in walk_ast_with_depth(module_node):
        indent = "  " * depth  # Два пробела на каждый уровень вложенности
        node_type = type(node).__name__
        
        # Собираем полезные детали для вывода в зависимости от типа ноды
        details = ""
        if isinstance(node, StatementNode):
            details = f" [type='{node.type}']"
        elif isinstance(node, VariableNode):
            details = f" [name='{node.name}']"
        elif isinstance(node, BinaryOpNode):
            details = f" [op='{node.op}']"
        elif isinstance(node, LiteralNode):
            details = f" [value={repr(node.value)}]"
        elif isinstance(node, ClassNode):
            details = f" [class_name='{node.name}']"
        elif isinstance(node, MethodNode):
            details = f" [method_name='{node.name}']"
        elif isinstance(node, UnaryOpNode):
            pos_type = "postfix" if node.is_postfix else "prefix"
            details = f" [op='{node.op}', type='{pos_type}']"
        elif isinstance(node, TernaryOpNode):
            details = " [ternary]"
        # ✨ ДОБАВЛЕНО: Вывод для навигации через точку
        elif isinstance(node, AccessNode):
            details = f" [property='{node.property}']"
        # ✨ ДОБАВЛЕНО: Для вызова функций и аннотаций
        elif isinstance(node, CallNode):
            details = " [call]"
        elif isinstance(node, AnnotationNode):
            details = f" [annotation_name='{node.name}']"

        # Добавляем информацию о строке кода для удобства дебага
        coords = f" (line: {node.line_number})" if node.line_number > 0 else ""
        
        print(f"{indent}└── {node_type}{details}{coords}")