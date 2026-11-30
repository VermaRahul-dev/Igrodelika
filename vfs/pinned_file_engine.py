from pathlib import Path
from typing import List, Optional

from vfs.file_engine_a import FileEngineA
from vfs.file_engine_factory_a import FileEngineFactoryA
from vfs.vfs_node import VfsNode


class PinnedFileEngine(FileEngineA):
    """
    Virtual management engine acting as a quick-access dashboard for pinned places.
    Aggregates diverse storage entrypoints (local directories, FTP servers, etc.) into a flat layout.
    Can be used as the root of the StackFileEngine.
    """

    def __init__(self, initial_places: Optional[List[VfsNode]] = None):
        # 1. Initialize parent abstract structures first
        super().__init__()
        
        # 2. Establish the internal array registry context for pinned items
        self._pinned_places: List[VfsNode] = list(initial_places) if initial_places else []
        
        # 3. Mark the dynamic target content as immutable baseline threshold boundary
        self.root_boundary: List[VfsNode] = self._pinned_places

        # 4. Initialize the single source of truth: current_node
        # internal_data stores the active List[VfsNode] reference context map of pinned places
        self.current_node = VfsNode(
            name="Pinned Places",
            is_dir=True,
            url="pinned://root",
            is_virtual_root=True,
            internal_data=self._pinned_places
        )

    def pin_place(self, node: VfsNode) -> None:
        """Dynamically appends a new mounted environment bookmark to the registry tier."""
        # Ensure the appended node is flagged as a container to allow entering via Stack routing
        node.is_dir = True
        
        # Prevent injecting identical bookmark entities
        if node not in self._pinned_places:
            self._pinned_places.append(node)
            self._cached_content = None  # Invalidate tracking layout cache

    def unpin_place(self, node: VfsNode) -> bool:
        """Removes an active mounted environment bookmark configuration target from the registry."""
        if node in self._pinned_places:
            self._pinned_places.remove(node)
            self._cached_content = None
            return True
        return False

    # --- REQUIRED ABSTRACT INTERFACE IMPLEMENTATIONS ---

    def is_at_root_level(self) -> bool:
        """The pinned engine operates strictly as a flat root tier mapping layer."""
        return True

    def get_content(self, force_refresh: bool = False) -> List[VfsNode]:
        if self._cached_content is not None and not force_refresh:
            return self._cached_content
        return self.refresh()

    def refresh(self) -> List[VfsNode]:
        # Pinned engine root directly exposes the sorted collection of available mounted targets
        self._cached_content = sorted(self._pinned_places, key=lambda x: x.name.lower())
        return self._cached_content

    def navigate_to(self, node: VfsNode) -> bool:
        """
        The pinned engine itself cannot scale downwards internally.
        Returns False to force StackFileEngine to intercept the destination node and mount a specialized layer.
        """
        return False

    def navigate_up(self) -> bool:
        """Cannot navigate higher than the pinned root layer tier boundary threshold."""
        return False

    def navigate_to_root(self) -> None:
        """Already maintaining the ultimate root tier context execution mapping sequence."""
        self._cached_content = None

    def read_file_bytes(self, node: VfsNode) -> bytes:
        """Direct file mutations are restricted on the abstract virtual bookmarks dashboard."""
        return b""

    def write_file_bytes(self, name: str, data: bytes) -> bool:
        """Direct stream allocations are restricted on the abstract virtual bookmarks dashboard."""
        return False

    def delete_node(self, node: VfsNode) -> bool:
        """
        Deleting a node here means unpinning it from the dashboard layout configuration mapping list.
        Does not destroy physical target assets on the host/remote system.
        """
        return self.unpin_place(node)

    def to_dict(self) -> List[dict]:
        """
        Serializes the current list of pinned places into a list of primitive dictionaries.
        Ideal for saving configuration state to JSON/YAML files.
        """
        serialized = []
        for node in self._pinned_places:
            serialized.append({
                "name": node.name,
                "uri": node.url,
                # Convert Path object to string safely if it exists, otherwise keep internal_data value
                "internal_data": str(node.internal_data) if isinstance(node.internal_data, Path) else node.internal_data
            })
        return serialized

    @classmethod
    def from_dict(cls, data_list: List[dict]) -> 'PinnedFileEngine':
        """
        Alternative constructor that instantiates a PinnedFileEngine populated with places 
        loaded directly from a primitive dictionary array format.
        """
        from pathlib import Path
        loaded_places = []
        
        for item in data_list:
            name = item.get("name", "Unnamed Place")
            uri = item.get("uri", "")
            raw_data = item.get("internal_data")
            
            # Smart path reconstruction fallback:
            # If the uri is missing or starts with file://, and internal_data exists, resolve it as a physical Path
            internal_data = None
            if raw_data:
                if not uri or uri.lower().startswith("file:"):
                    internal_data = Path(raw_data).resolve()
                else:
                    internal_data = raw_data

            loaded_places.append(VfsNode(
                name=name,
                is_dir=True,
                url=uri,
                internal_data=internal_data
            ))
            
        return cls(initial_places=loaded_places)


class PinnedFileEngineFactory(FileEngineFactoryA):
    def new_engine(self, vfs_node: VfsNode) -> Optional[FileEngineA]:
        if vfs_node.url and vfs_node.url.lower().startswith("pinned://"):
            # Scenario A: Inherit pre-constructed VfsNode instances list
            if isinstance(vfs_node.internal_data, list):
                if all(isinstance(x, VfsNode) for x in vfs_node.internal_data):
                    return PinnedFileEngine(initial_places=vfs_node.internal_data)
                
                # Scenario B: NEW! Dynamically load and parse raw primitive dictionary configs array
                if all(isinstance(x, dict) for x in vfs_node.internal_data):
                    return PinnedFileEngine.from_dict(vfs_node.internal_data)
                    
            return PinnedFileEngine(initial_places=None)
            
        return None
