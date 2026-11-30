from __future__ import annotations

from typing import Dict, List, Optional, Set

from .file_engine_a import FileEngineA
from .file_engine_factory_a import FileEngineFactoryA
from .vfs_node import VfsNode


class StackFileEngine(FileEngineA):
    """
    Wrapper for a file engine to support deep navigation across multi-layered 
    virtual file systems via a dynamic execution state stack.
    """
    _engine_factories: Dict[str, FileEngineFactoryA] = {
      
    }
    """Global registry of available engine factories/adapters."""

    _is_initialized = False

    #--------------------------------------------------------------------------------
        
    @classmethod
    def _load_default_factories(cls):
        """Локальный импорт дефолтных движков в момент первой необходимости."""
        if cls._is_initialized:
            return
            
        from vfs.ftp_file_engine import FtpFileEngineFactory
        from vfs.local_file_engine import LocalFileEngineFactory
        from vfs.zip_file_engine import ZipFileEngineFactory

        cls._engine_factories["file"] = LocalFileEngineFactory()
        cls._engine_factories["zip"] = ZipFileEngineFactory()
        cls._engine_factories["ftp"] = FtpFileEngineFactory()
        
        cls._is_initialized = True

    @classmethod
    def get_factories(cls) -> Dict[str, FileEngineFactoryA]:
        """Публичный метод доступа к фабрикам."""
        cls._load_default_factories()
        return cls._engine_factories

    @classmethod
    def register_factory(cls, schema: str, factory: FileEngineFactoryA) -> None:
        """
        Публичный метод для регистрации новых фабрик/адаптеров.
        Позволяет динамически расширять возможности стека из внешних модулей.
        """
        if not schema:
            raise ValueError("Схема (ключ) не может быть пустой строкой")
            
        cls._engine_factories[schema.lower()] = factory

    #--------------------------------------------------------------------------------

    def __init__(self, root: FileEngineA):
        # The stack is guaranteed to always contain at least one engine (the root)
        self._stack_engines: List[FileEngineA] = [root]
        super().__init__()
        StackFileEngine._load_default_factories()

    @property
    def current_engine(self) -> FileEngineA:
        """Returns the currently active sub-engine from the top of the runtime stack."""
        return self._stack_engines[-1]

    @property
    def current_node(self) -> Optional[VfsNode]:
        """Returns the node whose content the active engine is currently displaying."""
        return self.current_engine.current_node

    @current_node.setter
    def current_node(self, value: Optional[VfsNode]):
        # Strictly delegate ONLY to the active sub-engine layer
        if value is not None and self._stack_engines:
            self.current_engine.current_node = value

    @property
    def active_node(self) -> Optional[VfsNode]:
        return self.current_engine.active_node

    @active_node.setter
    def active_node(self, value: Optional[VfsNode]):
        if value is not None and self._stack_engines:
            self.current_engine.active_node = value

    @property
    def selected_items(self) -> Set[VfsNode]:
        return self.current_engine.selected_items

    @selected_items.setter
    def selected_items(self, value: Set[VfsNode]):
        if self._stack_engines:
            self.current_engine.selected_items = value

    @property
    def _cached_content(self) -> Optional[List[VfsNode]]:
        return self.current_engine._cached_content

    @_cached_content.setter
    def _cached_content(self, value: Optional[List[VfsNode]]):
        if self._stack_engines:
            self.current_engine._cached_content = value

    # --- CORE CONTENT GENERATION ---
    def get_content(self, force_refresh: bool = False) -> List[VfsNode]:
        return self.current_engine.get_content(force_refresh=force_refresh)
    
    def refresh(self) -> List[VfsNode]:
        return self.current_engine.refresh()

    # --- STATE NAVIGATION ROUTING ---
    def navigate_to(self, node: VfsNode) -> bool:
        # First, attempt navigation within the current active sub-engine scope
        success = self.current_engine.navigate_to(node=node)
        
        # If the active engine cannot handle the node, process it via registered factories
        if not success:
            for factory in StackFileEngine._engine_factories.values():
                spawned_engine = factory.new_engine(node)
                if spawned_engine:
                    self._cached_content = None 
                    self._stack_engines.append(spawned_engine)
                    success = True
                    break  
        
        return success
        
    def navigate_up(self) -> bool:
        # Try to step up internally within the current top engine context
        success = self.current_engine.navigate_up()
        
        # If it hits its boundary root level, pop the layer to escape back to the previous context
        if not success:
            if len(self._stack_engines) > 1:
                self._stack_engines.pop()
                success = True
                
        return success

    def navigate_to_root(self) -> None:
        self.current_engine.navigate_to_root()

    def is_at_root_level(self) -> bool:
        """Returns True only if we are back at the base engine level and it is at its root."""
        return len(self._stack_engines) == 1 and self.current_engine.is_at_root_level()
    
    # --- STREAM DATA TRANSLATION AND OPERATIONS ---
    def read_file_bytes(self, node: VfsNode) -> bytes:
        return self.current_engine.read_file_bytes(node=node)

    def write_file_bytes(self, name: str, data: bytes) -> bool:
        return self.current_engine.write_file_bytes(name=name, data=data)
    
    def delete_node(self, node: VfsNode) -> bool:
        return self.current_engine.delete_node(node=node)