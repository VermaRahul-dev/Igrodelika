import io
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from vfs.ftp_file_engine import FtpFileEngine, FtpFileEngineFactory
from vfs.local_file_engine import LocalFileEngine, LocalFileEngineFactory
from vfs.stack_file_engine import StackFileEngine
from vfs.vfs_node import VfsNode
from vfs.zip_file_engine import ZipFileEngine, ZipFileEngineFactory


@pytest.fixture(autouse=True)
def reset_stack_engine_registry():
    """Cleans up the factory registry before and after each test for isolation."""
    StackFileEngine._engine_factories.clear()
    StackFileEngine._is_initialized = False
    yield
    StackFileEngine._engine_factories.clear()
    StackFileEngine._is_initialized = False


@pytest.fixture
def real_root_engine(tmp_path: Path) -> LocalFileEngine:
    """Creates a real instance of LocalFileEngine bound to a temporary directory."""
    root_dir = (tmp_path / "root_zone").resolve()
    root_dir.mkdir()
    return LocalFileEngine(initial_path=root_dir, root_boundary=root_dir)


def test_stack_initialization_with_real_engine(real_root_engine: LocalFileEngine):
    """Verify stack sets up correctly using a real LocalFileEngine instance."""
    stack = StackFileEngine(root=real_root_engine)
    
    assert stack.current_engine == real_root_engine
    assert stack._stack_engines == [real_root_engine]
    assert stack.is_at_root_level() is True


def test_property_proxying_to_real_engine(real_root_engine: LocalFileEngine):
    """Verify that properties mutate and read state from the real underlying engine."""
    stack = StackFileEngine(root=real_root_engine)
    
    node = VfsNode(name="sample.txt", is_dir=False)
    
    # Trigger setters through the stack wrapper
    stack.active_node = node
    stack.selected_items = {node}
    
    # Verify the real engine received the mutated state
    assert real_root_engine.active_node == node
    assert real_root_engine.selected_items == {node}


def test_content_delegation_to_real_engine(tmp_path: Path, real_root_engine: LocalFileEngine):
    """Verify file operations and listing work seamlessly through the stack pipeline."""
    stack = StackFileEngine(root=real_root_engine)
    
    filename = "integrated.bin"
    payload = b"integration_test_data"
    
    # 1. Test writing bytes through stack into the real filesystem
    assert stack.write_file_bytes(filename, payload) is True
    
    # ИСПРАВЛЕНО: Достаем физический Path из internal_data текущей ноды
    expected_file = real_root_engine.current_node.internal_data / filename
    
    # Verify it physically exists on host machine
    assert expected_file.exists()
    
    # 2. Test reading bytes back through the stack pipeline
    file_node = VfsNode(name=filename, is_dir=False, internal_data=expected_file)
    assert stack.read_file_bytes(file_node) == payload

def test_navigate_to_internal_real_directory(tmp_path: Path, real_root_engine: LocalFileEngine):
    """Verify that internal navigation scales inside the active local engine without expanding the stack."""
    stack = StackFileEngine(root=real_root_engine)
    
    sub_dir = real_root_engine.current_node.internal_data / "pictures"
    sub_dir.mkdir()
    
    sub_node = VfsNode(name="pictures", is_dir=True, internal_data=sub_dir)
    
    # Navigate deeper
    assert stack.navigate_to(sub_node) is True
    assert stack.current_node.internal_data == sub_dir
    assert len(stack._stack_engines) == 1  # Stack depth remains 1 (same engine)


def test_navigate_to_external_spawn_via_factory(tmp_path: Path, real_root_engine: LocalFileEngine):
    """Verify that if the current engine cannot handle a node, a factory spawns a new engine layer."""
    # Register the real LocalFileEngineFactory into the stack
   
    StackFileEngine.register_factory("file", LocalFileEngineFactory())
    
    stack = StackFileEngine(root=real_root_engine)
    
    # Create an completely separate directory outside the root_boundary (simulating another mounting point)
    external_dir = (tmp_path / "external_zone").resolve()
    external_dir.mkdir()
    
    # Create a node pointing to it via file:// schema
    external_node = VfsNode(
        name="external_zone", 
        is_dir=True, 
        url=f"file://{external_dir.as_posix()}"
    )
    
    # Navigate. The root engine will reject it (out of boundary / unknown path), 
    # forcing the factory to spawn a brand new LocalFileEngine layer.
    assert stack.navigate_to(external_node) is True
    
    # The runtime execution stack must now have 2 layers!
    assert len(stack._stack_engines) == 2
    assert isinstance(stack.current_engine, LocalFileEngine)
    assert stack.current_engine.root_boundary == external_dir


def test_navigate_up_escapes_nested_engine_layer(tmp_path: Path, real_root_engine: LocalFileEngine):
    """Verify that hitting the boundary root of a nested engine pops the layer back to the parent context."""
    StackFileEngine.register_factory("file", LocalFileEngineFactory())
    
    stack = StackFileEngine(root=real_root_engine)
    
    # Step 1: Force mount a new engine via factory
    external_dir = (tmp_path / "external_zone").resolve()
    external_dir.mkdir()
    external_node = VfsNode(name="external", is_dir=True, url=f"file://{external_dir.as_posix()}")
    stack.navigate_to(external_node)
    
    assert len(stack._stack_engines) == 2
    
    # Step 2: Navigate up. Since external_dir is the root boundary of the second engine, 
    # it fails internally, causing StackFileEngine to pop it off.
    assert stack.navigate_up() is True
    
    # We are successfully back to the primary root engine
    assert len(stack._stack_engines) == 1
    assert stack.current_engine == real_root_engine


def test_stack_deep_navigation_local_to_zip_archive(tmp_path: Path):
    """
    Integration Test: Verifies that navigating into a physical .zip file 
    residing inside a LocalFileEngine automatically spawns and mounts 
    a ZipFileEngine layer on top of the dynamic execution stack.
    """
    # 1. Register both concrete factories into the Stack registry
    StackFileEngine.register_factory("file", LocalFileEngineFactory())
    StackFileEngine.register_factory("zip", ZipFileEngineFactory())
    
    # 2. Setup physical sandbox architecture on the host machine
    root_dir = (tmp_path / "host_sandbox").resolve()
    root_dir.mkdir()
    
    # Create a real, functional zip archive inside that local directory
    zip_filename = "nested_archive.zip"
    absolute_zip_path = root_dir / zip_filename
    
    with zipfile.ZipFile(absolute_zip_path, 'w') as z:
        z.writestr("archive_content.txt", "secret compressed data stream")
        z.writestr("inner_folder/", "")
        
    # 3. Mount StackFileEngine starting at the physical local host folder
    local_root_engine = LocalFileEngine(initial_path=root_dir, root_boundary=root_dir)
    stack = StackFileEngine(root=local_root_engine)
    
    assert len(stack._stack_engines) == 1
    assert stack.current_engine == local_root_engine
    
    # 4. Trigger directory listing to fetch the VfsNode representing our ZIP file
    local_content = stack.get_content(force_refresh=True)
    
    # Locate the node generated by LocalFileEngine for the zip file
    zip_node = next(node for node in local_content if node.name == zip_filename)
    assert zip_node.is_dir is False  # On the host OS, it's just a regular file
    assert zip_node.internal_data == absolute_zip_path
    
    # 5. SIMULATE USER ACTION: Double-click / Enter the ZIP file node via the Stack
    # LocalFileEngine will reject it because it's a file (is_dir=False), 
    # forcing StackFileEngine to delegate to ZipFileEngineFactory.
    navigation_success = stack.navigate_to(zip_node)
    
    # 6. VERIFY CROSS-LAYER TRANSITION SUCCESS
    assert navigation_success is True
    
    # The runtime execution stack must now automatically expand to 2 layers!
    assert len(stack._stack_engines) == 2
    assert isinstance(stack.current_engine, ZipFileEngine)
    assert stack.current_engine.zip_path == absolute_zip_path
    assert stack.is_at_root_level() is False  # We are nested inside an archive layer now
    
    # 7. VERIFY COMPRESSED CONTENT ACCESS THROUGH THE STACK PIPELINE
    # Reading inside the archive should now show the virtual archive layout
    archive_content = stack.get_content(force_refresh=True)
    archive_node_names = [node.name for node in archive_content]
    
    assert "archive_content.txt" in archive_node_names
    assert "inner_folder" in archive_node_names
    
    # 8. VERIFY ESCAPE ROUTE (NAVIGATING BACK OUT)
    # Triggering navigate_up at the root of the zip archive should pop the layer
    assert stack.navigate_up() is True
    
    # The stack gracefully rolls back to the host filesystem engine
    assert len(stack._stack_engines) == 1
    assert stack.current_engine == local_root_engine
    assert stack.current_node.internal_data == root_dir
    assert stack.is_at_root_level() is True




def test_stack_navigation_local_to_remote_ftp_server(tmp_path: Path):
    """
    Integration Test: Verifies that navigating into a VfsNode containing an ftp:// URI 
    schema automatically spawns and mounts an FtpFileEngine layer on top of the 
    StackFileEngine dynamic execution stack.
    """
    # 1. Register both concrete factories into the Stack registry
    StackFileEngine.register_factory("file", LocalFileEngineFactory())
    StackFileEngine.register_factory("ftp", FtpFileEngineFactory())
    
    # 2. Setup a bulletproof Fake FTP server class to bypass live network demands
    class FakeFTPServer:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass
        def connect(self, host, port, timeout): pass
        def login(self, user, passwd): pass
        def cwd(self, path): return "250 OK"
        def mlsd(self):
            # Simulate files residing on the remote server directory layer
            return [
                ("remote_shared_file.txt", {"type": "file", "size": "500"}),
                ("incoming", {"type": "dir", "size": "0"})
            ]
        def retrbinary(self, cmd, callback):
            callback(b"ftp_remote_stream_bytes")
            return "226 Done"

    fake_server_instance = FakeFTPServer()

    # 3. Mount StackFileEngine starting at a temporary local host directory context
    root_dir = (tmp_path / "host_sandbox").resolve()
    root_dir.mkdir()
    local_root_engine = LocalFileEngine(initial_path=root_dir, root_boundary=root_dir)
    stack = StackFileEngine(root=local_root_engine)
    
    assert len(stack._stack_engines) == 1
    assert stack.current_engine == local_root_engine

    # 4. Create a virtual network bookmark node (e.g., a shortcut link pointing to a remote FTP server)
    ftp_shortcut_node = VfsNode(
        name="Company FTP Server",
        is_dir=True,
        url="ftp://anonymous@ftp.company.org:21/pub/"
    )

    # 5. SIMULATE USER ACTION: Double-click / Enter the FTP shortcut link via the Stack
    # LocalFileEngine will reject it because the path is out of bounds and uses an unknown schema,
    # forcing StackFileEngine to route it through FtpFileEngineFactory.
    # We patch the network engine initialization step with our fake network interceptor.
    with patch("common.vfs.ftp_file_engine.ftplib.FTP", return_value=fake_server_instance):
        navigation_success = stack.navigate_to(ftp_shortcut_node)
        
        # 6. VERIFY CROSS-LAYER NETWORK TRANSITION SUCCESS
        assert navigation_success is True
        
        # The dynamic runtime execution stack must now automatically expand to 2 layers!
        assert len(stack._stack_engines) == 2
        assert isinstance(stack.current_engine, FtpFileEngine)
        assert stack.current_engine.host == "ftp.company.org"
        assert stack.current_engine.user == "anonymous"
        assert stack.is_at_root_level() is False  # We are now nested inside a network layer context
        
        # 7. VERIFY REMOTE STORAGE CONTENT ACCESS VIA DELEGATION
        remote_content = stack.get_content(force_refresh=True)
        remote_names = [node.name for node in remote_content]
        
        assert "remote_shared_file.txt" in remote_names
        assert "incoming" in remote_names

        # 8. VERIFY DATA STREAM PIPELINE DOWNSTREAM DELEGATION
        # Reading a file now extracts byte streams directly from the remote server layer
        target_remote_file = next(node for node in remote_content if node.name == "remote_shared_file.txt")
        assert stack.read_file_bytes(target_remote_file) == b"ftp_remote_stream_bytes"

        # 9. VERIFY ESCAPE ROUTE (NAVIGATING BACK OUT TO HOST OS)
        # Triggering navigate_up at the root boundary of the FTP server should pop the network layer off
        assert stack.navigate_up() is True
        
        # The stack rolls back seamlessly to the primary host local engine
        assert len(stack._stack_engines) == 1
        assert stack.current_engine == local_root_engine
        assert stack.current_node.internal_data == root_dir
        assert stack.is_at_root_level() is True


def test_stack_recursive_zip_inside_zip_navigation(tmp_path: Path):
    """
    Integration Test: Verifies recursive navigation where an outer ZIP archive 
    encapsulates an inner nested ZIP archive using clean, production-grade URI routing.
    """
    # 1. Register both concrete engine factories into the Stack registry
    StackFileEngine.register_factory("file", LocalFileEngineFactory())
    StackFileEngine.register_factory("zip", ZipFileEngineFactory())
    
    # 2. Setup an isolated directory environment on the host filesystem
    sandbox_dir = (tmp_path / "recursive_sandbox").resolve()
    sandbox_dir.mkdir()
    
    # Step A: Build the INNER zip archive data stream configuration in memory
    inner_zip_buffer = io.BytesIO()
    with zipfile.ZipFile(inner_zip_buffer, 'w') as z_inner:
        z_inner.writestr("deep_secret.txt", "hello from the matrix core")
    inner_zip_bytes = inner_zip_buffer.getvalue()
    
    # Step B: Build the OUTER physical zip file containing the inner zip bytes payload
    outer_zip_path = sandbox_dir / "outer_archive.zip"
    with zipfile.ZipFile(outer_zip_path, 'w') as z_outer:
        z_outer.writestr("nested_inner.zip", inner_zip_bytes)

    # 3. Mount StackFileEngine starting at the physical host local folder context
    local_engine = LocalFileEngine(initial_path=sandbox_dir, root_boundary=sandbox_dir)
    stack = StackFileEngine(root=local_engine)
    
    # --- PHASE 1: Enter the Outer ZIP Archive ---
    local_files = stack.get_content(force_refresh=True)
    outer_zip_node = next(n for n in local_files if n.name == "outer_archive.zip")
    assert stack.navigate_to(outer_zip_node) is True
    
    # Verify Step 1 success: We are now inside the outer zip engine layer context
    assert len(stack._stack_engines) == 2
    assert isinstance(stack.current_engine, ZipFileEngine)
    assert stack.current_engine.zip_path == outer_zip_path
    
    # --- PHASE 2: Extract Nested Archive and Navigate Deeper ---
    outer_zip_content = stack.get_content(force_refresh=True)
    
    # Correct variable assignment for the inner virtual target node lookup
    target_inner_zip_node = next(n for n in outer_zip_content if n.name == "nested_inner.zip")
    
    # Simulate UI extraction loop logic: download the byte payload to a temp file container
    extracted_bytes = stack.read_file_bytes(target_inner_zip_node)
    assert len(extracted_bytes) > 0
    
    extracted_temp_zip = sandbox_dir / "extracted_inner.zip"
    extracted_temp_zip.write_bytes(extracted_bytes)
    
    # Ensure OS locks are flushed and filesystem boundaries are stabilized before parsing
    time.sleep(0.05)
    
    # Construct a clean independent VfsNode pointing directly to the new extraction target
     # Construct a clean independent VfsNode pointing directly to the new extraction target
    clean_target_node = VfsNode(
        name="nested_inner.zip",
        is_dir=False,  # FIXED: Must be False so ZipFileEngineFactory (Scenario B) can match it as a file on disk
        internal_data=extracted_temp_zip
    )
    
    
    # Execute deeper routing transition to mount layer 3 inside the execution state stack
    assert stack.navigate_to(clean_target_node) is True
    assert len(stack._stack_engines) == 3
    assert isinstance(stack.current_engine, ZipFileEngine)
    
    # --- PHASE 3: Access Deep Content and Verify Data Pipeline ---
    deep_content = stack.get_content(force_refresh=True)
    deep_names = [node.name for node in deep_content]
    
    assert "deep_secret.txt" in deep_names
    
    secret_file_node = next(n for n in deep_content if n.name == "deep_secret.txt")
    assert stack.read_file_bytes(secret_file_node) == b"hello from the matrix core"
    
    # --- PHASE 4: Sequential Stack Escape and Rollback Validation ---
    # Step A: Exit the inner nested archive layer
    assert stack.navigate_up() is True
    assert len(stack._stack_engines) == 2
    assert stack.current_engine.zip_path == outer_zip_path
    
    # Step B: Exit the outer archive layer back to the primary host local drive context
    assert stack.navigate_up() is True
    assert len(stack._stack_engines) == 1
    assert stack.is_at_root_level() is True
    assert stack.current_node.internal_data == sandbox_dir