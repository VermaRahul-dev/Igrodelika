from __future__ import annotations

from abc import ABC, abstractmethod

from .file_engine_a import FileEngineA
from .vfs_node import VfsNode


class FileEngineFactoryA(ABC):
    """
    Abstract factory interface for virtual file system adapters.
    Provides a unified contract for lazy runtime engine initialization.
    """

    @abstractmethod
    def new_engine(self, vfs_node: VfsNode) -> FileEngineA:
        """
        Creates a new FileEngine using a VfsNode object based on its name, URI, or metadata.
        Returns None if the adapter cannot resolve or support the provided node.
        """
        pass

