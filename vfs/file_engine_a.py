from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, Set

from .vfs_node import VfsNode


class FileEngineA(ABC):
    """
    Abstract interface for all virtual file system engines.
    Guarantees an identical set of methods for local directories, archives, and the master engine.
    """
    def __init__(self) -> None:
        self.selected_items: Set[VfsNode] = set()
        """Selected nodes, necessary for the UI."""
        self.active_node: Optional[VfsNode] = None
        """Active node, necessary for the UI."""
        self._current_node: Optional[VfsNode] = None
        """The node whose content the engine displays."""
        self._previous_node: Optional[VfsNode] = None
        """The node whose content was shown previously."""
        
        self._cached_content: Optional[List[VfsNode]] = None

    @property
    def current_node(self) -> Optional[VfsNode]:
        """The node whose content the engine displays."""
        return self._current_node

    @current_node.setter
    def current_node(self, value: Optional[VfsNode]):
        self._previous_node = self._current_node
        self._current_node = value

    @property
    def previous_node(self) -> Optional[VfsNode]:
        return self._previous_node

    @abstractmethod    
    def get_content(self, force_refresh: bool = False) -> List[VfsNode]:
        """
        Returns a list of nodes (files and folders) in the current directory.
        """
        pass

    @abstractmethod
    def refresh(self) -> List[VfsNode]:
        """
        Forcedly rereads the content of the current directory.
        """
        pass

    @abstractmethod
    def navigate_to(self, node: VfsNode) -> bool:
        """
        Navigates into the selected node (directory or container).
        """
        pass

    @abstractmethod
    def navigate_up(self) -> bool:
        """
        Attempts to navigate one level up within the current context.
        """
        pass

    @abstractmethod
    def navigate_to_root(self) -> None:
        """
        Instantly resets navigation back to the top-most (root) level.
        """
        pass

    @abstractmethod
    def is_at_root_level(self) -> bool:
        """
        Returns True if navigation is currently at the root level of its context.
        """
        pass

    @abstractmethod
    def read_file_bytes(self, node: VfsNode) -> bytes:
        """
        Reads a binary stream of bytes from the specified file node.
        """
        pass

    @abstractmethod
    def write_file_bytes(self, node: VfsNode, data: bytes) -> bool:
        """
        Writes an array of bytes into the current working directory of the engine.
        """
        pass

    @abstractmethod
    def delete_node(self, node: VfsNode) -> bool:
        """
        Deletes a file or directory from the current context.
        """
        pass

    def create_file(self, parent_node: VfsNode, name: str, data: bytes) -> VfsNode | None:
        """
        Физически создает новый файл в указанной родительской директории.
        Возвращает заполненный объект VfsNode или None, если создать не удалось.
        """
        raise NotImplementedError


    def copy_to(self, src_node: VfsNode, dst_dir_node: VfsNode) -> bool:
        """
        Копирует узел (файл или папку) в целевую директорию.
        Возвращает True в случае успеха, иначе False.
        """
        raise NotImplementedError

    def move_to(self, src_node: VfsNode, dst_dir_node: VfsNode) -> bool:
        """
        Перемещает узел (файл или папку) в целевую директорию.
        Возвращает True в случае успеха, иначе False.
        """
        raise NotImplementedError

    def clear_selections(self) -> None:
        """
        Clears the set of selected items.
        """
        self.selected_items.clear()