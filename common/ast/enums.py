from enum import Enum, auto


class WorkflowType(Enum):
    UNKNOWN = auto()
    IF = auto()
    WHILE = auto()
    FOR = auto()
    BREAK = auto()
    CONTINUE = auto()
    PASS = auto()
    RETURN = auto()
    TRY = auto()
    CATCH = auto()
    FINALLY = auto()
    RAISE = auto()      # Сюда же throw в Java/C++
    SWITCH = auto()     # Сюда же match в Python
    CASE = auto()
    DO = auto()
    EXTENSION = auto()

class StatementType(str, Enum):
    ASSIGN = "assign"          # Присваивание 
    RETURN = "return"          # Возврат значения
    BREAK = "break"            # Прерывание цикла
    CONTINUE = "continue"      # Переход к следующей итерации
    IF = "if"                  # Ветвление (содержит condition, body, else_body)
    WHILE = "while"            # Цикл с предусловием (condition, body)
    DO_WHILE = "do_while"      # Цикл с постусловием (C++/Java/JS)    
    FOR = "for"                # Классический C-style (init; cond; step) или по диапазону (Python range)
    FOREACH = "foreach"        # Обход коллекции / итератора (Kotlin/Swift/Python/Java/JS)
    TRY = "try"                # Блок обработки исключений
    RAISE = "raise"            # Выброс исключения (raise в Python, throw в Java/C++/JS)
    EXPR = "expr"
    PASS = "pass" 


class AccessLevel(Enum):
    PUBLIC = auto()
    PROTECTED = auto()
    PRIVATE = auto()
    PACKAGE = auto()   # Java
    INTERNAL = auto()  # Kotlin
    FILE = auto()      # Swift fileprivate
    OPEN = auto()      # Swift