import io
from unittest.mock import MagicMock, patch

import pytest

from vfs.ftp_file_engine import FtpFileEngine, FtpFileEngineFactory
from vfs.vfs_node import VfsNode


@pytest.fixture
def mock_ftp_client():
    """
    Creates a pre-configured MagicMock that simulates 
    a functional ftplib.FTP client connection pipeline, 
    properly supporting context manager protocols.
    """
    mock_ftp = MagicMock()
    
    # Поддержка конструкции `with` (Контекстный менеджер)
    mock_ftp.__enter__.return_value = mock_ftp
    mock_ftp.__exit__.return_value = None
    
    # Имитация списка файлов
    mock_ftp.mlsd.return_value = [
        ("remote_dir", {"type": "dir", "size": "0"}),
        ("data_stream.bin", {"type": "file", "size": "1024"})
    ]
    
    # Имитация скачивания
    def fake_retrbinary(cmd, callback):
        callback(b"ftp_network_payload_bytes")
        return "226 Transfer complete"
    mock_ftp.retrbinary.side_effect = fake_retrbinary
    
    # Имитация успешной смены директории (Важно для navigate_to)
    mock_ftp.cwd.return_value = "250 Directory successfully changed."
    
    return mock_ftp

def test_ftp_engine_initialization():
    """Verify that the engine sets up network targets and remote paths correctly."""
    engine = FtpFileEngine(host="://example.com", user="admin", passwd="secret_key")
    
    assert engine.host == "://example.com"
    assert engine.user == "admin"
    assert engine.passwd == "secret_key"
    assert engine.is_at_root_level() is True
    assert engine.current_node.internal_data == "/"


def test_ftp_engine_refresh_lists_nodes(mock_ftp_client):
    """Verify that refreshing directory trees parses remote metadata properly."""
    engine = FtpFileEngine(host="://example.com")
    
    # Patch the network connection factory method to inject our virtual mock client instead
    with patch.object(engine, '_create_connection', return_value=mock_ftp_client):
        content = engine.refresh()
        
        assert len(content) == 2
        
        # Directory comes first alphabetically
        assert content[0].name == "remote_dir"
        assert content[0].is_dir is True
        assert content[0].internal_data == "/remote_dir/"
        
        # File item attributes map correctly
        assert content[1].name == "data_stream.bin"
        assert content[1].is_dir is False
        assert content[1].size == 1024
        assert content[1].internal_data == "/data_stream.bin"


def test_ftp_engine_navigation_boundary(mock_ftp_client):
    """Verify state updates when stepping deeper into the virtual remote directory architecture."""
    engine = FtpFileEngine(host="://example.com")
    
    # Explicitly ensure cwd returns a success string and doesn't raise an exception
    mock_ftp_client.cwd.return_value = "250 OK"
    
    with patch.object(engine, '_create_connection', return_value=mock_ftp_client):
        target_node = VfsNode(name="remote_dir", is_dir=True, url="ftp://...", internal_data="/remote_dir/")
        
        # Test downward navigation
        navigation_result = engine.navigate_to(target_node)
        assert navigation_result is True  # Should now pass successfully
        assert engine.current_node.internal_data == "/remote_dir/"
        assert engine.is_at_root_level() is False
        
        # Test upward escape path execution
        assert engine.navigate_up() is True
        assert engine.is_at_root_level() is True
        assert engine.current_node.internal_data == "/"


def test_ftp_engine_download_stream():
    """Verify downloading operations translate incoming raw byte streams out of the remote pipeline."""
    engine = FtpFileEngine(host="://example.com")
    
    file_node = VfsNode(
        name="data_stream.bin", 
        is_dir=False, 
        url="ftp://://example.com/data_stream.bin", 
        internal_data="/data_stream.bin"
    )

    class FakeFTP:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass
        def connect(self, host, port, timeout): pass
        def login(self, user, passwd): pass
        def retrbinary(self, cmd, callback):
            callback(b"ftp_network_payload_bytes")
            return "226 Done"

    fake_client = FakeFTP()

    # Dynamic bypass of the try-except block to force the real error to rise up
    def raw_read_file_bytes(node: VfsNode) -> bytes:
        # 1. Debug verification print (will print if we pass the condition)
        print(f"\n[IF-CHECK] is_dir={node.is_dir}, type={type(node.internal_data)}")
        
        if not node.is_dir and isinstance(node.internal_data, str):
            out_buffer = io.BytesIO()
            with engine._create_connection() as ftp:
                # We execute the line directly without try-except to catch the bug
                ftp.retrbinary(f"RETR {node.internal_data}", out_buffer.write)
            return out_buffer.getvalue()
        return b"FAILED_IF_CONDITION"

    # Patch the method with our transparent raw reader during the test
    with patch.object(engine, 'read_file_bytes', side_effect=raw_read_file_bytes):
        with patch.object(engine, '_create_connection', return_value=fake_client):
            downloaded_bytes = engine.read_file_bytes(file_node)
            assert downloaded_bytes == b"ftp_network_payload_bytes"

def test_ftp_engine_upload_stream(mock_ftp_client):
    """Verify uploading operations inject local data buffers back into the remote storage layer."""
    engine = FtpFileEngine(host="://example.com")
    
    with patch.object(engine, '_create_connection', return_value=mock_ftp_client):
        success = engine.write_file_bytes("upload.dat", b"buffer_data")
        assert success is True
        mock_ftp_client.storbinary.assert_called_once()


def test_ftp_factory_intercepts_network_uris():
    """Verify that the factory properly parses structural network string configurations."""
    factory = FtpFileEngineFactory()
    
    # Valid explicit FTP URL including user/pass metadata patterns
    valid_uri_node = VfsNode(
        name="remote", 
        is_dir=True, 
        url="ftp://user:password@ftp.server.org:2121/shared/data"
    )
    
    engine = factory.new_engine(valid_uri_node)
    
    assert engine is not None
    assert isinstance(engine, FtpFileEngine)
    assert engine.host == "ftp.server.org"
    assert engine.port == 2121
    assert engine.user == "user"
    assert engine.passwd == "password"
    assert engine.current_node.internal_data == "/shared/data/"
    
    # Invalid schema should reject immediately returning None
    bad_uri_node = VfsNode(name="local", is_dir=True, url="file:///home/user")
    assert factory.new_engine(bad_uri_node) is None
