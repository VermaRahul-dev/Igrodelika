from pathlib import Path

import pytest

from vfs.local_file_engine import LocalFileEngine, LocalFileEngineFactory
from vfs.pinned_file_engine import PinnedFileEngine, PinnedFileEngineFactory
from vfs.stack_file_engine import StackFileEngine
from vfs.vfs_node import VfsNode


@pytest.fixture(autouse=True)
def setup_factories():
    """Register factories into the Stack global registry before each test."""
    StackFileEngine._engine_factories.clear()
    StackFileEngine._is_initialized = False
    StackFileEngine.register_factory("file", LocalFileEngineFactory())
    StackFileEngine.register_factory("pinned", PinnedFileEngineFactory())
    yield
    StackFileEngine._engine_factories.clear()


def test_pinned_engine_initialization_modes():
    """Verify engine boots correctly both with pre-defined places and completely empty."""
    # Case A: Boot empty
    empty_engine = PinnedFileEngine(initial_places=None)
    assert len(empty_engine.get_content()) == 0
    assert empty_engine.is_at_root_level() is True
    
    # Case B: Boot with a pre-configured list
    mock_place = VfsNode(name="Predefined Link", is_dir=True, url="ftp://localhost")
    populated_engine = PinnedFileEngine(initial_places=[mock_place])
    assert len(populated_engine.get_content()) == 1
    assert populated_engine.get_content()[0].name == "Predefined Link"


def test_pinned_engine_dynamic_pin_and_unpin():
    """Verify that places can be dynamically pinned and unpinned at runtime."""
    engine = PinnedFileEngine()
    
    node_local = VfsNode(name="My Documents", is_dir=True, internal_data=Path("/home/user/docs"))
    engine.pin_place(node_local)
    
    node_ftp = VfsNode(name="Backup FTP", is_dir=True, url="ftp://://example.com")
    engine.pin_place(node_ftp)
    
    # Verify both locations exist and are sorted alphabetically
    content = engine.get_content(force_refresh=True)
    assert len(content) == 2
    assert content[0].name == "Backup FTP"
    assert content[1].name == "My Documents"
    
    # Test unpinning (removal) via the delete proxy method
    assert engine.delete_node(node_local) is True
    assert len(engine.get_content(force_refresh=True)) == 1
    assert engine.get_content()[0].name == "Backup FTP"


def test_pinned_engine_prevents_duplicate_pins():
    """Ensure the engine ignores duplicate pin requests for the exact same node object."""
    engine = PinnedFileEngine()
    node = VfsNode(name="Unique Shortcut", is_dir=True, url="ftp://127.0.0.1")
    
    engine.pin_place(node)
    engine.pin_place(node)  # Duplicate attempt
    
    assert len(engine.get_content(force_refresh=True)) == 1


def test_pinned_engine_restricted_operations():
    """Verify that file mutations (read/write/navigate) are safely blocked on the dashboard root layer."""
    engine = PinnedFileEngine()
    dummy_node = VfsNode(name="test.txt", is_dir=False)
    
    # The dashboard root cannot hold raw files or scale downwards internally
    assert engine.write_file_bytes("ghost.txt", b"payload") is False
    assert engine.read_file_bytes(dummy_node) == b""
    assert engine.navigate_up() is False
    assert engine.navigate_to(dummy_node) is False


def test_pinned_factory_resolves_schema():
    """Verify that PinnedFileEngineFactory handles pinned:// URI schemas and inherits states."""
    factory = PinnedFileEngineFactory()
    
    # Valid URI request node
    request_node = VfsNode(name="Dashboard", is_dir=True, url="pinned://root")
    engine = factory.new_engine(request_node)
    
    assert engine is not None
    assert isinstance(engine, PinnedFileEngine)
    
    # Non-matching schema should yield None
    bad_node = VfsNode(name="Local File", is_dir=False, url="file:///etc/hosts")
    assert factory.new_engine(bad_node) is None


def test_stack_integration_dynamic_routing_to_pinned_place(tmp_path: Path):
    """
    Integration Test: Verifies that dynamically pinning a physical location 
    allows StackFileEngine to intercept it and swap execution layers gracefully.
    """
    place_dir = (tmp_path / "connected_folder").resolve()
    place_dir.mkdir()
    (place_dir / "specs.md").write_text("vfs layout blueprint")
    
    dashboard = PinnedFileEngine(initial_places=None)
    stack = StackFileEngine(root=dashboard)
    
    # Dynamically connect a new place at runtime
    target_place_node = VfsNode(name="External Storage", is_dir=True, internal_data=place_dir)
    dashboard.pin_place(target_place_node)
    
    # Navigate into the pinned place via the Stack
    available_places = stack.get_content(force_refresh=True)
    navigation_success = stack.navigate_to(available_places[0])
    
    # Verify cross-engine layer transition success
    assert navigation_success is True
    assert len(stack._stack_engines) == 2
    assert isinstance(stack.current_engine, LocalFileEngine)
    
    # Read files inside the pinned place through the stack proxy
    drive_files = stack.get_content(force_refresh=True)
    file_node = next(node for node in drive_files if node.name == "specs.md")
    assert stack.read_file_bytes(file_node) == b"vfs layout blueprint"
    
    # Escape back to pinned locations dashboard root context
    assert stack.navigate_up() is True
    assert len(stack._stack_engines) == 1
    assert stack.is_at_root_level() is True
    assert stack.current_engine == dashboard


def test_pinned_engine_load_from_dictionary():
    """Verify loading pinned environments out of standard dictionary storage structures."""
    # Mock configuration array representing data loaded from a JSON configuration file
    config_dict_list = [
        {"name": "Local Desktop", "uri": "", "internal_data": "/home/user/Desktop"},
        {"name": "Remote FTP", "uri": "ftp://://server.com", "internal_data": "/pub/"}
    ]
    
    # Instantiate directly using the alternative constructor classmethod
    engine = PinnedFileEngine.from_dict(config_dict_list)
    
    content = engine.get_content(force_refresh=True)
    assert len(content) == 2
    
    # Check that paths and network parameters map accurately
    local_node = next(n for n in content if n.name == "Local Desktop")
    assert isinstance(local_node.internal_data, Path)  # Automatically cast back to a safe Path object!
    
    ftp_node = next(n for n in content if n.name == "Remote FTP")
    assert ftp_node.url == "ftp://://server.com"
    assert ftp_node.internal_data == "/pub/"


def test_pinned_engine_export_to_dictionary():
    """Verify exporting active shortcuts out into a pure native dictionary data format."""
    engine = PinnedFileEngine()
    
    # Inject real entries (Index 0 will be OS Folder, Index 1 will be Net Share)
    engine.pin_place(VfsNode(name="OS Folder", is_dir=True, internal_data=Path("/var/log")))
    engine.pin_place(VfsNode(name="Net Share", is_dir=True, url="ftp://10.0.0.1", internal_data="/share"))
    
    # Export state map
    exported_data = engine.to_dict()
    
    assert len(exported_data) == 2
    
    # FIXED: Index 0 matches "OS Folder" (first pinned item)
    assert exported_data[0]["name"] == "OS Folder"
    assert isinstance(exported_data[0]["internal_data"], str)
    assert exported_data[0]["internal_data"].replace("\\", "/") == "/var/log"
    
    # FIXED: Index 1 matches "Net Share" (second pinned item)
    assert exported_data[1]["name"] == "Net Share"
    assert exported_data[1]["internal_data"] == "/share"