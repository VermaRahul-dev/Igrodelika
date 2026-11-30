import ftplib
import io
from typing import List, Optional
from urllib.parse import urlparse

from vfs.file_engine_a import FileEngineA
from vfs.file_engine_factory_a import FileEngineFactoryA
from vfs.vfs_node import VfsNode


class FtpFileEngine(FileEngineA):
    """
    Virtual file system engine interacting with a remote FTP server over the network.
    Uses continuous state commands via ftplib to query directory tiers and fetch byte streams.
    """

    def __init__(self, host: str, port: int = 21, user: str = "anonymous", 
                 passwd: str = "", initial_dir: str = "/"):
        # 1. Initialize parent abstract structures first
        super().__init__()

        # 2. Persist network connection details
        self.host: str = host
        self.port: int = port
        self.user: str = user
        self.passwd: str = passwd
        
        # Normalize internal path formatting (must begin with / and not end with / unless it is the root)
        cleaned_dir = "/" + initial_dir.strip("/")
        cleaned_dir = cleaned_dir if cleaned_dir == "/" else cleaned_dir + "/"

        # 3. Establish the strict root sandbox boundary threshold for this connection session
        self.root_boundary: str = cleaned_dir

        # 4. Initialize the single source of truth: current_node
        # internal_data stores the current absolute remote working string directory path context
        self.current_node = VfsNode(
            name=cleaned_dir.split("/")[-2] if cleaned_dir != "/" else self.host,
            is_dir=True,
            url=f"ftp://{self.user}@{self.host}:{self.port}{cleaned_dir}",
            internal_data=cleaned_dir
        )

    @property
    def _remote_working_dir(self) -> str:
        """Helper property to quickly fetch the string path from the current node context."""
        return self.current_node.internal_data

    def _create_connection(self) -> ftplib.FTP:
        """Establishes and configures a fresh connection instance to the remote host."""
        ftp = ftplib.FTP()
        ftp.connect(self.host, self.port, timeout=10)
        ftp.login(self.user, self.passwd)
        return ftp

    # --- REQUIRED ABSTRACT INTERFACE IMPLEMENTATIONS ---

    def is_at_root_level(self) -> bool:
        """Returns True if navigation matches the initial mounting threshold boundary."""
        return self._remote_working_dir == self.root_boundary

    def get_content(self, force_refresh: bool = False) -> List[VfsNode]:
        if self._cached_content is not None and not force_refresh:
            return self._cached_content
        return self.refresh()

    def refresh(self) -> List[VfsNode]:
        final_list: List[VfsNode] = []

        # Inject standard parent directory navigation link if above original boundary
        if not self.is_at_root_level():
            parts = self._remote_working_dir.rstrip("/").split("/")
            parent_dir = "/".join(parts[:-1])
            parent_dir = parent_dir if parent_dir == "" else parent_dir + "/"
            
            final_list.append(VfsNode(
                name="..",
                is_dir=True,
                url=f"ftp://{self.user}@{self.host}:{self.port}{parent_dir}",
                internal_data=parent_dir
            ))

        try:
            with self._create_connection() as ftp:
                # Target the active directory layer on the remote host machine
                ftp.cwd(self._remote_working_dir)
                
                # Fetch directory items list using MLSD command (Machine List for Directories) if supported
                # Fallback to nlst/dir if necessary, but mlsd provides structural dictionary data safely
                for name, facts in ftp.mlsd():
                    if name in (".", ".."):
                        continue
                        
                    item_type = facts.get("type", "file")
                    item_size = int(facts.get("size", 0))
                    item_uri = f"ftp://{self.user}@{self.host}:{self.port}{self._remote_working_dir}{name}"

                    if item_type in ("dir", "pdir", "cdir"):
                        virtual_dir_path = f"{self._remote_working_dir}{name}/"
                        final_list.append(VfsNode(
                            name=name,
                            is_dir=True,
                            url=item_uri + "/",
                            internal_data=virtual_dir_path
                        ))
                    else:
                        final_list.append(VfsNode(
                            name=name,
                            is_dir=False,
                            size=item_size,
                            url=item_uri,
                            internal_data=f"{self._remote_working_dir}{name}"
                        ))
        except Exception:
            pass

        # Sort structure: directories first, files second alphabetically
        self._cached_content = sorted(final_list, key=lambda x: (not x.is_dir, x.name.lower()))
        return self._cached_content

    # def navigate_to(self, node: VfsNode) -> bool:
    #     """Transitions downstream into a nested remote directory layer context."""
    #     if node.is_dir and isinstance(node.internal_data, str):
    #         try:
    #             # Verify access by attempting a temporary remote directory change validation step
    #             with self._create_connection() as ftp:
    #                 ftp.cwd(node.internal_data)
                
    #             self.current_node = node
    #             self._cached_content = None
    #             return True
    #         except Exception:
    #             return False
    #     return False

    def navigate_to(self, node: VfsNode) -> bool:
        """Transitions downstream into a nested remote directory layer context."""
        if node.is_dir and isinstance(node.internal_data, str):
            # ВРЕМЕННО закомментируйте try-except, чтобы увидеть ошибку наружу:
            # try:
            with self._create_connection() as ftp:
                ftp.cwd(node.internal_data)
            
            self.current_node = node
            self._cached_content = None
            return True
            # except Exception:
            #     return False
        return False

    def navigate_up(self) -> bool:
        if self.is_at_root_level():
            return False

        parts = self._remote_working_dir.rstrip("/").split("/")
        parent_dir = "/".join(parts[:-1])
        
        # ИСПРАВЛЕНО: Если мы поднялись до самого верха, 
        # результатом должен быть корень "/", а не пустая строка ""
        if parent_dir == "":
            parent_dir = "/"
        else:
            parent_dir += "/"

        self.current_node = VfsNode(
            name=parts[-2] if len(parts) > 1 and parts[-2] else self.host,
            is_dir=True,
            url=f"ftp://{self.user}@{self.host}:{self.port}{parent_dir}",
            internal_data=parent_dir
        )
        self._cached_content = None
        return True

    def navigate_to_root(self) -> None:
        self.current_node = VfsNode(
            name=self.root_boundary.split("/")[-2] if self.root_boundary != "/" else self.host,
            is_dir=True,
            url=f"ftp://{self.user}@{self.host}:{self.port}{self.root_boundary}",
            internal_data=self.root_boundary
        )
        self._cached_content = None

    def read_file_bytes(self, node: VfsNode) -> bytes:
        """Downloads a binary data stream directly from the remote FTP server file node."""
        if not node.is_dir and isinstance(node.internal_data, str):
            try:
                out_buffer = io.BytesIO()
                with self._create_connection() as ftp:
                    # Execute binary retrieval command transmission pipeline
                    ftp.retrbinary(f"RETR {node.internal_data}", out_buffer.write)
                return out_buffer.getvalue()
            except Exception:
                return b""
        return b""

    def write_file_bytes(self, name: str, data: bytes) -> bool:
        """Uploads a binary buffer stream into the current active remote working directory."""
        try:
            in_buffer = io.BytesIO(data)
            remote_target = f"{self._remote_working_dir}{name}"
            with self._create_connection() as ftp:
                # Execute binary store upload processing command transmission pipeline
                ftp.storbinary(f"STOR {remote_target}", in_buffer)
            self._cached_content = None
            return True
        except Exception:
            return False

    def delete_node(self, node: VfsNode) -> bool:
        """Deletes targeted remote files or empty directory paths directly from the server tier."""
        if not node.internal_data or not isinstance(node.internal_data, str):
            return False
        try:
            with self._create_connection() as ftp:
                if node.is_dir:
                    ftp.rmd(node.internal_data)
                else:
                    ftp.delete(node.internal_data)
            self._cached_content = None
            return True
        except Exception:
            return False


class FtpFileEngineFactory(FileEngineFactoryA):
    """
    Concrete factory interface for lazy virtual FTP server file system runtime generation.
    Interceptors query configurations parsing explicit 'ftp://' string schemas.
    """

    def new_engine(self, vfs_node: VfsNode) -> Optional[FileEngineA]:
        # This factory only responds to explicit network URI schemas
        if not vfs_node.url or not vfs_node.url.lower().startswith("ftp://"):
            return None

        try:
            # Parse connection metadata cleanly out of the string structure via urllib
            parsed_url = urlparse(vfs_node.url)
            
            host = parsed_url.hostname
            if not host:
                return None
                
            port = parsed_url.port if parsed_url.port else 21
            user = parsed_url.username if parsed_url.username else "anonymous"
            passwd = parsed_url.password if parsed_url.password else ""
            
            # Extract query configuration or fallback directly to raw path structure
            target_path = parsed_url.path if parsed_url.path else "/"
            
            # Return fresh, functional engine instance mapped to network configuration parameters
            return FtpFileEngine(
                host=host, 
                port=port, 
                user=user, 
                passwd=passwd, 
                initial_dir=target_path
            )
        except Exception:
            return None