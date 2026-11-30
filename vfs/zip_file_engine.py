import zipfile
from pathlib import Path
from typing import List, Optional, Set

from vfs.file_engine_a import FileEngineA
from vfs.file_engine_factory_a import FileEngineFactoryA
from vfs.vfs_node import VfsNode


class ZipFileEngine(FileEngineA):
    """
    Virtual file system engine capable of navigating and extracting binary streams 
    directly from within a compressed host ZIP archive layer.
    """

    def __init__(self, zip_path: Path, internal_working_dir: str = ""):
        # 1. Initialize parent abstract structures first
        super().__init__()
        
        # 2. Persist archive state parameters
        self.zip_path: Path = Path(zip_path).resolve()
        
        # Clean internal directory representation to ensure consistent syntax (e.g., 'folder/subfolder/')
        cleaned_dir = internal_working_dir.strip("/")
        if cleaned_dir and not cleaned_dir.endswith("/"):
            cleaned_dir += "/"
            
        # 3. Establish the immutable baseline root boundary for this ZIP archive instance
        self.root_boundary: str = ""

        # 4. Initialize the single source of truth: current_node
        # internal_data stores the current virtual working string directory context
        self.current_node = VfsNode(
            name=cleaned_dir.split("/")[-2] if cleaned_dir else self.zip_path.name,
            is_dir=True,
            url=f"zip://{self.zip_path.as_posix()}?path={cleaned_dir}",
            internal_data=cleaned_dir
        )

    @property
    def _current_virtual_dir(self) -> str:
        """Helper property to retrieve the working folder context within the archive."""
        return self.current_node.internal_data

    # --- REQUIRED ABSTRACT INTERFACE IMPLEMENTATIONS ---

    def is_at_root_level(self) -> bool:
        """Returns True if navigation is at the very top structure level of this archive file."""
        return self._current_virtual_dir == self.root_boundary

    def get_content(self, force_refresh: bool = False) -> List[VfsNode]:
        if self._cached_content is not None and not force_refresh:
            return self._cached_content
        return self.refresh()

    def refresh(self) -> List[VfsNode]:
        final_list: List[VfsNode] = []
        
        if not self.is_at_root_level():
            parts = self._current_virtual_dir.rstrip("/").split("/")
            parent_dir = "/".join(parts[:-1])
            if parent_dir:
                parent_dir += "/"
                
            final_list.append(VfsNode(
                name="..",
                is_dir=True,
                url=f"zip://{self.zip_path.as_posix()}?path={parent_dir}",
                internal_data=parent_dir
            ))

        if not self.zip_path.exists() or not zipfile.is_zipfile(self.zip_path):
            return final_list

        try:
            with zipfile.ZipFile(self.zip_path, 'r') as z:
                seen_dirs: Set[str] = set()
                current_prefix = self._current_virtual_dir
                
                for info in z.infolist():
                    name = info.filename
                    
                    if name.startswith(current_prefix) and name != current_prefix:
                        relative_name = name[len(current_prefix):]
                        
                        if "/" in relative_name:
                            # ИСПРАВЛЕНО: берем [0] элемент, то есть имя БЛИЖАЙШЕЙ папки на текущем уровне
                            dir_name = relative_name.split("/")[0]
                            virtual_dir_path = f"{current_prefix}{dir_name}/"
                            
                            # Теперь dir_name — это строка, она идеально хэшируется в set()
                            if dir_name not in seen_dirs:
                                seen_dirs.add(dir_name)
                                final_list.append(VfsNode(
                                    name=dir_name,
                                    is_dir=True,
                                    url=f"zip://{self.zip_path.as_posix()}?path={virtual_dir_path}",
                                    internal_data=virtual_dir_path
                                ))
                        else:
                            is_directory = name.endswith('/')
                            if not is_directory:
                                final_list.append(VfsNode(
                                    name=relative_name,
                                    is_dir=False,
                                    size=info.file_size,
                                    url=f"zip://{self.zip_path.as_posix()}?path={name}",
                                    internal_data=name
                                ))
        except Exception:
            pass

        self._cached_content = sorted(final_list, key=lambda x: (not x.is_dir, x.name.lower()))
        return self._cached_content

    def navigate_to(self, node: VfsNode) -> bool:
        """Transitions downstream deeper into a nested context inside the archive."""
        if node.is_dir and isinstance(node.internal_data, str):
            # Ensure it references a valid path within our target context bounds
            self.current_node = node
            self._cached_content = None
            return True
        return False

    def navigate_up(self) -> bool:
        if self.is_at_root_level():
            return False
            
        parts = self._current_virtual_dir.rstrip("/").split("/")
        parent_dir = "/".join(parts[:-1])
        if parent_dir:
            parent_dir += "/"
            
        self.current_node = VfsNode(
            name=parts[-2] if len(parts) > 1 else self.zip_path.name,
            is_dir=True,
            url=f"zip://{self.zip_path.as_posix()}?path={parent_dir}",
            internal_data=parent_dir
        )
        self._cached_content = None
        return True

    def navigate_to_root(self) -> None:
        self.current_node = VfsNode(
            name=self.zip_path.name,
            is_dir=True,
            url=f"zip://{self.zip_path.as_posix()}?path={self.root_boundary}",
            internal_data=self.root_boundary
        )
        self._cached_content = None

    def read_file_bytes(self, node: VfsNode) -> bytes:
        """Extracts data directly into a temporary stream container out of the archive."""
        if not node.is_dir and isinstance(node.internal_data, str):
            try:
                with zipfile.ZipFile(self.zip_path, 'r') as z:
                    return z.read(node.internal_data)
            except Exception:
                return b""
        return b""

    def write_file_bytes(self, name: str, data: bytes) -> bool:
        """Appending files directly inside active zip structures in place."""
        try:
            internal_target = f"{self._current_virtual_dir}{name}"
            # Standard append 'a' execution mode allows injecting nodes into zip structures
            with zipfile.ZipFile(self.zip_path, 'a') as z:
                z.writestr(internal_target, data)
            self._cached_content = None
            return True
        except Exception:
            return False

    def delete_node(self, node: VfsNode) -> bool:
        """
        Standard ZIP formats do not inherently support individual node mutations/deletions.
        Returns False as deleting individual objects natively inside standard zip files is unsupported.
        """
        return False

    def create_file(self, parent_node: VfsNode, name: str, data: bytes) -> VfsNode | None:
        """
        Добавляет новый файл внутрь ZIP-архива.
        parent_node: узел папки внутри архива (например, 'images/' или '' для корня)
        """
        try:
            # Путь к самому физическому .zip файлу на диске
            zip_path = Path(self.zip_file_path).resolve()
            
            # Вычисляем внутренний путь файла в архиве (например, "folder/file.txt")
            # В ZIP путях всегда используются прямые слэши '/'
            parent_internal_path = parent_node.url if parent_node.url else ""
            if parent_internal_path and not parent_internal_path.endswith('/'):
                parent_internal_path += '/'
                
            internal_file_path = f"{parent_internal_path}{name}"
            
            # Открываем архив в режиме добавления ('a')
            with zipfile.ZipFile(zip_path, mode='a') as zf:
                # Записываем байты напрямую в архив под нужным внутренним путем
                zf.writestr(internal_file_path, data)
                
            # Сбрасываем кэш содержимого движка
            self._cached_content = None
            
            # Возвращаем новый виртуальный узел
            return VfsNode(
                name=name,
                is_dir=False,
                size=len(data),
                url=internal_file_path,
                internal_data=zip_path # указывает на сам файл архива
            )
        except Exception as e:
            print(f"[ZipEngine] Не удалось добавить файл в архив: {e}")
            return None


class ZipFileEngineFactory(FileEngineFactoryA):
    """
    Concrete factory interface for lazy virtual zip file system runtime generation.
    Parses 'zip://' patterns or metadata nodes referencing local compressed archives.
    """
    def new_engine(self, vfs_node: VfsNode) -> Optional[FileEngineA]:
        resolved_zip_path: Optional[Path] = None
        target_internal_path: str = ""

        # Scenario A: Explicit zip schema URI
        if vfs_node.url and vfs_node.url.lower().startswith("zip://"):
            try:
                clean_uri = vfs_node.url[6:]
                if "?" in clean_uri:
                    path_part, query_part = clean_uri.split("?", 1)
                    resolved_zip_path = Path(path_part).resolve()
                    if query_part.startswith("path="):
                        target_internal_path = query_part[5:]
                else:
                    resolved_zip_path = Path(clean_uri).resolve()
            except Exception:
                return None

        # Scenario B: Target local physical file matching .zip extension
        elif not vfs_node.is_dir and isinstance(vfs_node.internal_data, Path):
            if vfs_node.internal_data.suffix.lower() == ".zip":
                resolved_zip_path = vfs_node.internal_data.resolve()

        if resolved_zip_path and resolved_zip_path.exists() and zipfile.is_zipfile(resolved_zip_path):
            return ZipFileEngine(zip_path=resolved_zip_path, internal_working_dir=target_internal_path)

        return None