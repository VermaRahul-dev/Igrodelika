import zipfile
from pathlib import Path

import pytest

from vfs.vfs_node import VfsNode
from vfs.zip_file_engine import ZipFileEngine, ZipFileEngineFactory


@pytest.fixture
def sample_zip_file(tmp_path: Path) -> Path:
    """Creates a temporary, valid ZIP archive containing mock folders and files."""
    zip_path = (tmp_path / "test_archive.zip").resolve()
    
    with zipfile.ZipFile(zip_path, 'w') as z:
        # Create a file at the root level of the archive
        z.writestr("root_file.txt", "hello root")
        # Create a nested structure: documents/work/report.pdf
        z.writestr("documents/", "")  # explicit folder entry
        z.writestr("documents/work/", "")
        z.writestr("documents/work/report.pdf", "pdf content payload")
        z.writestr("documents/notes.txt", "some personal notes")
        
    return zip_path


def test_zip_engine_initialization(sample_zip_file: Path):
    """Verify that the engine properly mounts the root of a ZIP file."""
    engine = ZipFileEngine(zip_path=sample_zip_file)
    
    assert engine.zip_path == sample_zip_file
    assert engine.is_at_root_level() is True
    assert isinstance(engine.current_node, VfsNode)
    assert engine.current_node.is_dir is True
    assert engine.current_node.internal_data == ""  # Root level virtual path is empty string


def test_zip_engine_get_content_at_root(sample_zip_file: Path):
    """Verify listing the root level of the zip file detects folders and files correctly."""
    engine = ZipFileEngine(zip_path=sample_zip_file)
    
    content = engine.get_content(force_refresh=True)
    
    # Root contains: 'documents' (directory) and 'root_file.txt' (file)
    assert len(content) == 2
    
    # Sorting ensures directories come first
    assert content[0].name == "documents"
    assert content[0].is_dir is True
    assert content[0].internal_data == "documents/"
    
    assert content[1].name == "root_file.txt"
    assert content[1].is_dir is False
    assert content[1].size == len("hello root")


def test_zip_engine_navigation_down_and_up(sample_zip_file: Path):
    """Verify descending deeper into archive virtual tiers and escaping back via navigate_up."""
    engine = ZipFileEngine(zip_path=sample_zip_file)
    
    # Step Down into 'documents/'
    doc_node = VfsNode(name="documents", is_dir=True, internal_data="documents/")
    assert engine.navigate_to(doc_node) is True
    assert engine._current_virtual_dir == "documents/"
    assert engine.is_at_root_level() is False
    
    # Verify content inside 'documents/'
    # Should contain '..' (parent link), 'work/' (dir), and 'notes.txt' (file)
    sub_content = engine.get_content(force_refresh=True)
    assert len(sub_content) == 3
    assert sub_content[0].name == ".."
    assert sub_content[0].is_parent_link is True
    
    # Step Back Up to the root level
    assert engine.navigate_up() is True
    assert engine.is_at_root_level() is True
    assert engine._current_virtual_dir == ""


def test_zip_engine_read_file_bytes(sample_zip_file: Path):
    """Verify extracting raw byte streams directly from specific file nodes in the zip archive."""
    engine = ZipFileEngine(zip_path=sample_zip_file)
    
    # Target a nested file
    file_node = VfsNode(name="report.pdf", is_dir=False, internal_data="documents/work/report.pdf")
    
    data = engine.read_file_bytes(file_node)
    assert data == b"pdf content payload"


def test_zip_engine_write_file_bytes(sample_zip_file: Path):
    """Verify injecting new data streams into the active working layer of the archive."""
    # Start the engine deep inside 'documents/' context boundary
    engine = ZipFileEngine(zip_path=sample_zip_file, internal_working_dir="documents/")
    
    filename = "dynamic.bin"
    payload = b"in_memory_zip_append"
    
    # Write file
    assert engine.write_file_bytes(filename, payload) is True
    
    # Refresh and check if it is part of the virtual listing
    content = engine.refresh()
    names = [node.name for node in content]
    assert filename in names
    
    # Verify the file was physically appended to the zip archive and can be read back
    new_file_node = VfsNode(name=filename, is_dir=False, internal_data=f"documents/{filename}")
    assert engine.read_file_bytes(new_file_node) == payload


def test_zip_engine_delete_node_unsupported(sample_zip_file: Path):
    """Ensure deletions return False as mutation maps are natively unsupported in static zip formats."""
    engine = ZipFileEngine(zip_path=sample_zip_file)
    file_node = VfsNode(name="root_file.txt", is_dir=False, internal_data="root_file.txt")
    
    assert engine.delete_node(file_node) is False


def test_zip_factory_resolves_schemas_and_extensions(sample_zip_file: Path, tmp_path: Path):
    """Verify that ZipFileEngineFactory correctly intercepts both extension types and custom URI schemas."""
    factory = ZipFileEngineFactory()
    
    # Case 1: Direct fallback via matching a local physical Path ending in .zip
    fallback_node = VfsNode(name="archive.zip", is_dir=False, internal_data=sample_zip_file)
    engine_1 = factory.new_engine(fallback_node)
    assert engine_1 is not None
    assert isinstance(engine_1, ZipFileEngine)
    
    # Case 2: Parsing custom zip:// string schemas with query parameter path mappings
    uri_node = VfsNode(
        name="virtual_tier", 
        is_dir=True, 
        url=f"zip://{sample_zip_file.as_posix()}?path=documents/work/"
    )
    engine_2 = factory.new_engine(uri_node)
    assert engine_2 is not None
    assert engine_2._current_virtual_dir == "documents/work/"
    
    # Case 3: Rejecting invalid extensions or non-existent zip setups
    bad_node = VfsNode(name="image.png", is_dir=False, internal_data=tmp_path / "image.png")
    assert factory.new_engine(bad_node) is None
