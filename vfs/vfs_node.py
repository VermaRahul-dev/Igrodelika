from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List
from urllib.parse import urlparse


@dataclass
class VfsNode:
    name: str
    is_dir: bool
    size: int = 0
    url: str = ""
    is_virtual_root: bool = False
    internal_data: Any = field(default=None, compare=False)
    '''Real representation of file objects like Path'''
    tree_content: List[VfsNode] = field(default=None, compare=False)
    '''Can be used by ui to present directory as'''

    @property
    def is_parent_link(self) -> bool:
        """Возвращает True, если узел является ссылкой возврата назад."""
        return self.name.startswith("..") or self.is_virtual_root

    def is_parent_of(self, other: VfsNode) -> bool:
        if not self.is_dir:
            return False
            
        try:
            # Парсим URL обеих нод
            p = urlparse(self.url)
            c = urlparse(other.url)
            
            # Проверяем, что протоколы и хосты строго совпадают
            if p.scheme.lower() != c.scheme.lower() or p.netloc.lower() != c.netloc.lower():
                return False
                
            # Разбиваем пути на списки папок, игнорируя пустые элементы
            p_parts = [part for part in p.path.split('/') if part]
            c_parts = [part for part in c.path.split('/') if part]
            
            # Родитель должен иметь более короткую цепочку папок
            if len(p_parts) >= len(c_parts):
                return False
                
            # Проверяем, что начало пути потомка совпадает с путем родителя
            return c_parts[:len(p_parts)] == p_parts
            
        except Exception:
            return False

    def __eq__(self, other: Any) -> bool:
        if self is other:
            return True
            
        if not isinstance(other, VfsNode):
            return False
            
        if self.url is not None and other.url is not None:
            return self.url == other.url
            
        if self.inner_data is not None and other.inner_data is not None:
            return self.inner_data == other.inner_data
            
        return False

    def __hash__(self) -> int:
        if self.url is not None:
            return hash(self.url)

        if self.inner_data is not None:
            return hash(self.inner_data)
       
        return hash(id(self))

    def __ne__(self, other: Any) -> bool:
        """
        Перегрузка оператора '!='. 
        В Python 3 обычно генерируется автоматически, но лучше прописать явно.
        """
        return not self.__eq__(other)