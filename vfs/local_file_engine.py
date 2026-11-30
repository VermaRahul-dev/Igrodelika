from __future__ import annotations

import shutil
from pathlib import Path
from typing import List, Optional

from .file_engine_a import FileEngineA
from .file_engine_factory_a import FileEngineFactoryA
from .vfs_node import VfsNode


class LocalFileEngine(FileEngineA):
    """
    File system engine interacting directly with the host operating system's storage.
    Isolated within a specific directory boundary.
    """
     
    def __init__(self, initial_path: Path = None, root_boundary: Optional[Path] = None):
        
        super().__init__()      
        initial_path = initial_path or Path.cwd()  
        resolved_init = Path(initial_path).resolve()
        self.root_boundary: Optional[Path] = Path(root_boundary).resolve() if root_boundary else None
        self.current_node = VfsNode(
            name=resolved_init.name or str(resolved_init),
            is_dir=True,
            url=f"file://{resolved_init.as_posix()}",
            internal_data=resolved_init  # Физический Path теперь надежно хранится здесь
        )

    @property
    def current_dir(self) -> Path:
        """Helper property to quickly fetch the underlying Path object from the active node."""
        return self.current_node.internal_data

    @classmethod
    def from_node(cls, src: VfsNode) -> Optional[LocalFileEngine]:
        """
        Static factory method constructing a LocalFileEngine from a VfsNode object.
        Analyzes URI schemas or metadata to resolve a valid physical path.
        Returns None if the underlying file system directory does not exist.
        """
        resolved_path: Optional[Path] = None

        # Scenario 1: Parse the string URI schema
        if src.url and src.url.lower().startswith("file:"):
            # Strip standard schemas file:// or file:/ safely
            clean_uri = src.url
            if clean_uri.lower().startswith("file://"):
                clean_path_str = clean_uri[7:]
            else:
                clean_path_str = clean_uri[5:]
                
            resolved_path = Path(clean_path_str).resolve()
            # Update the source node's internal tracking data with the resolved Path object
            src.internal_data = resolved_path

        # Scenario 2: Fallback to evaluating internal_data field directly
        elif src.internal_data:
            if isinstance(src.internal_data, Path):
                resolved_path = src.internal_data.resolve()
            elif isinstance(src.internal_data, str):
                resolved_path = Path(src.internal_data).resolve()
                src.internal_data = resolved_path

        # Validate directory existence on the host machine before instantiation
        if resolved_path and resolved_path.exists() and resolved_path.is_dir():
            # Create engine setting the target folder both as start path and sandbox boundary
            return cls(initial_path=resolved_path, root_boundary=resolved_path)

        return None


    # --- REQUIRED ABSTRACT INTERFACE IMPLEMENTATIONS ---
    def is_at_root_level(self) -> bool:
        """Returns True if at sandbox threshold or host OS filesystem root."""
        if self.root_boundary and self.current_dir == self.root_boundary:
            return True
        return self.current_dir == self.current_dir.parent

    def get_content(self, force_refresh: bool = False) -> List[VfsNode]:
        if self._cached_content is not None and not force_refresh:
            return self._cached_content
        return self.refresh()

    def refresh(self) -> List[VfsNode]:
        final_list: List[VfsNode] = []
        
        # Inject standard parent directory navigation link if above boundaries
        if not self.is_at_root_level():
            final_list.append(VfsNode(
                name="..", 
                is_dir=True, 
                url=f"file://{self.current_dir.parent.as_posix()}",
                internal_data=self.current_dir.parent
            ))

        try:
            for item in self.current_dir.iterdir():
                try:
                    resolved_item = item.resolve()
                    item_uri = f"file://{resolved_item.as_posix()}"
                    
                    if resolved_item.is_dir():
                        final_list.append(VfsNode(
                            name=resolved_item.name, 
                            is_dir=True, 
                            url=item_uri,
                            internal_data=resolved_item
                        ))
                    elif resolved_item.is_file():
                        try:
                            file_size = resolved_item.stat().st_size
                        except (FileNotFoundError, PermissionError):
                            file_size = 0
                            
                        final_list.append(VfsNode(
                            name=resolved_item.name, 
                            is_dir=False, 
                            size=file_size, 
                            url=item_uri,
                            internal_data=resolved_item
                        ))
                except (PermissionError, FileNotFoundError):
                    continue
        except Exception:
            pass

        self._cached_content = sorted(final_list, key=lambda x: (not x.is_dir, x.name.lower()))
        return self._cached_content

    def navigate_to(self, node: VfsNode) -> bool:
        """Navigates into the selected node (directory or container)."""
        if node.is_dir and node.internal_data and isinstance(node.internal_data, Path):
            if node.internal_data.exists() and node.internal_data.is_dir():
                self.current_node = node  
                self._cached_content = None
                return True
        return False

    def navigate_up(self) -> bool:
        """Attempts to navigate one level up within the current context."""
        if self.is_at_root_level():
            return False
            
        # Берем родительский путь через наше свойство (которое читает из текущей ноды)
        parent_path = self.current_dir.parent
        
        self.current_node = VfsNode(
            name=parent_path.name or str(parent_path),
            is_dir=True,
            url=f"file://{parent_path.as_posix()}",
            internal_data=parent_path
        )
        self._cached_content = None
        return True

    def navigate_to_root(self) -> None:
        """Instantly resets navigation back to the top-most (root) level."""
        # 1. Determine the target physical root path
        if self.root_boundary:
            target_path = self.root_boundary
        else:
            # Fallback to the OS filesystem root drive if no boundary is set
            target_path = self.current_dir
            while target_path != target_path.parent:
                target_path = target_path.parent
                
        # 2. FIXED: Assign the newly constructed VfsNode to current_node instead of modifying path directly
        self.current_node = VfsNode(
            name=target_path.name or str(target_path),
            is_dir=True,
            url=f"file://{target_path.as_posix()}",
            internal_data=target_path
        )
        self._cached_content = None

    def read_file_bytes(self, node: VfsNode) -> bytes:
        if node.internal_data and isinstance(node.internal_data, Path):
            if node.internal_data.exists() and node.internal_data.is_file():
                try:
                    return node.internal_data.read_bytes()
                except Exception:
                    return b""
        return b""

    def write_file_bytes(self, name: str, data: bytes) -> bool:
        try:
            target_path = (self.current_dir / name).resolve()
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(data)
            self._cached_content = None
            return True
        except Exception:
            return False

    def delete_node(self, node: VfsNode) -> bool:
        if not node.internal_data or not isinstance(node.internal_data, Path):
            return False
        try:
            target_path = node.internal_data.resolve()
            if target_path.exists():
                if target_path.is_dir():
                    shutil.rmtree(target_path)
                else:
                    target_path.unlink()
                self._cached_content = None
                return True
            return False
        except Exception:
            return False

    def create_file(self, parent_node: VfsNode, name: str, data: bytes) -> VfsNode | None:
        """Новый безопасный метод для создания файлов с возвратом VfsNode."""
        try:
            parent_path = Path(parent_node.internal_data).resolve()
            target_path = parent_path / name
            
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(data)
            
            self._cached_content = None
            
            return VfsNode(
                name=name,
                is_dir=False,
                size=len(data),
                internal_data=target_path
            )
        except Exception as e:
            print(f"[Engine] Не удалось создать файл {name}: {e}")
            return None


    def copy_to(self, src_node: VfsNode, dst_dir_node: VfsNode) -> bool:
        """Реализация копирования для локальной файловой системы."""
        # Защита от пустых данных
        if not src_node.internal_data or not dst_dir_node.internal_data:
            print("[LocalEngine] Ошибка копирования: отсутствуют internal_data")
            return False
            
        try:
            # Превращаем internal_data в абсолютные объекты Path
            src_path = Path(src_node.internal_data).resolve()
            dst_dir_path = Path(dst_dir_node.internal_data).resolve()
            
            # Формируем итоговый путь, куда ляжет копия (сохраняем оригинальное имя)
            dst_path = dst_dir_path / src_path.name
            
            # Проверяем, существует ли физически то, что мы копируем
            if not src_path.exists():
                print(f"[LocalEngine] Источник не найден: {src_path}")
                return False

            if src_node.is_dir:
                # Копируем папку со всей вложенной структурой
                # dirs_exist_ok=True позволяет не падать, если папка-приемник уже частично существует
                shutil.copytree(src_path, dst_path, dirs_exist_ok=True)
            else:
                # На всякий случай гарантируем, что целевая папка создана
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                # Копируем файл. copy2 копирует и данные, и метаданные (даты, права)
                shutil.copy2(src_path, dst_path)
                
            # Сбрасываем кэш текущего состояния движка, так как на диске появились новые файлы
            self._cached_content = None
            return True
            
        except Exception as e:
            print(f"[LocalEngine] Критическая ошибка при копировании {src_node.name}: {e}")
            return False


    def move_to(self, src_node: VfsNode, dst_dir_node: VfsNode) -> bool:
        """Реализация перемещения для локальной файловой системы."""
        if not src_node.internal_data or not dst_dir_node.internal_data:
            print("[LocalEngine] Ошибка перемещения: отсутствуют internal_data")
            return False
            
        try:
            # Приводим пути к абсолютным объектам Path
            src_path = Path(src_node.internal_data).resolve()
            dst_dir_path = Path(dst_dir_node.internal_data).resolve()
            
            # Вычисляем финальный путь назначения файла/папки внутри новой директории
            dst_path = dst_dir_path / src_path.name
            
            if not src_path.exists():
                print(f"[LocalEngine] Источник для перемещения не найден: {src_path}")
                return False

            # Убедимся, что целевая папка физически существует перед переносом
            dst_dir_path.mkdir(parents=True, exist_ok=True)

            # Выполняем перемещение (работает как для файлов, так и для папок)
            shutil.move(src_path, dst_path)
            
            # Сбрасываем кэш движка, так как структура директорий изменилась
            self._cached_content = None
            return True
            
        except Exception as e:
            print(f"[LocalEngine] Критическая ошибка при перемещении {src_node.name}: {e}")
            return False

        
    #-------------------------------------------------------------------------
    @staticmethod
    def get_system_drives() -> List[VfsNode]:
        """
        Scans the underlying host operating system and returns a list of VfsNode objects
        representing all available physical storage drives and mount points.
        Fully cross-platform (supports Windows, Linux, and macOS).
        """
        import sys
        from pathlib import Path
        
        drives: List[VfsNode] = []
        system_platform = sys.platform.lower()

        # --- SCENARIO A: WINDOWS HOST DETECTION ---
        if system_platform.startswith("win"):
            import string
            # Check letters from A: to Z: safely using pathlib
            for letter in string.ascii_uppercase:
                drive_path = Path(f"{letter}:\\")
                if drive_path.exists():
                    try:
                        # Label resolution fallback (using drive letter if empty)
                        drive_name = f"Local Disk ({letter}:)"
                        
                        drives.append(VfsNode(
                            name=drive_name,
                            is_dir=True,
                            url=f"file://{drive_path.as_posix()}",
                            internal_data=drive_path
                        ))
                    except (PermissionError, FileNotFoundError):
                        continue

        # --- SCENARIO B: UNIX (LINUX / MACOS) HOST DETECTION ---
        else:
            # Under Linux/macOS, the absolute system anchor is always the standard root directory
            root_path = Path("/")
            drives.append(VfsNode(
                name="Root Filesystem (/) ",
                is_dir=True,
                url="file:///",
                internal_data=root_path
            ))
            
            # Optional deep scan: append dynamically mounted system directories like USB sticks
            # Standard paths on Linux are /media/user or /mnt, on macOS /Volumes
            mount_bases = [Path("/media"), Path("/mnt"), Path("/Volumes")]
            for base in mount_bases:
                if base.exists() and base.is_dir():
                    try:
                        for item in base.iterdir():
                            if item.is_dir():
                                drives.append(VfsNode(
                                    name=f"Mounted Drive ({item.name})",
                                    is_dir=True,
                                    url=f"file://{item.as_posix()}",
                                    internal_data=item.resolve()
                                ))
                    except (PermissionError, FileNotFoundError):
                        continue

        # Maintain consistent alphabetical layout output matrix
        return sorted(drives, key=lambda x: x.name.lower())


#===========================================================================
class LocalFileEngineFactory(FileEngineFactoryA):
    """
    Concrete factory interface for local host file system adapters.
    Responsible for resolving local directory boundaries and instantiating LocalFileEngine.
    """


    def new_engine(self, vfs_node: VfsNode) -> Optional[FileEngineA]:
        """
        Attempts to construct a new LocalFileEngine instance using a VfsNode object.
        
        Analyzes the URI schema (expects 'file://') or evaluates physical path metadata 
        inside the internal_data field.
        
        Returns:
            A fully initialized LocalFileEngine instance if the directory exists and is accessible.
            None if the adapter cannot resolve or support the provided node.
        """
        if not vfs_node.is_dir:
            return None

        try:
            engine = LocalFileEngine.from_node(vfs_node)
            return engine
        except Exception:
            return None
