from pathlib import Path

import pytest

from vfs.local_file_engine import LocalFileEngine
from vfs.vfs_node import VfsNode


@pytest.fixture
def engine():
    """Фикстура для инициализации движка перед каждым тестом."""
    # Если вашему конструктору требуются аргументы (например, текущая папка), 
    # можно передать их сюда.
    return LocalFileEngine()

def test_engine_initialization(tmp_path: Path):
    """Verify that the engine initializes directly into current_node without duplicate fields."""
    boundary = tmp_path.resolve()
    
    engine = LocalFileEngine(initial_path=boundary, root_boundary=boundary)
    
    assert engine.root_boundary == boundary
    assert isinstance(engine.current_node, VfsNode)
    assert engine.current_node.is_dir is True
    # The physical path is now stored safely inside internal_data
    assert engine.current_node.internal_data == boundary


def test_engine_from_node_factory_success(tmp_path: Path):
    """Verify factory instantiation using valid URI and internal_data metadata."""
    dir_path = (tmp_path / "target_dir").resolve()
    dir_path.mkdir()
    
    # Scenario 1: Valid string URI schema
    node_uri = VfsNode(name="test", is_dir=True, url=f"file://{dir_path.as_posix()}")
    engine_uri = LocalFileEngine.from_node(node_uri)
    assert engine_uri is not None
    assert engine_uri.current_node.internal_data == dir_path
    
    # Scenario 2: Valid internal_data Path object
    node_path = VfsNode(name="test", is_dir=True, internal_data=dir_path)
    engine_path = LocalFileEngine.from_node(node_path)
    assert engine_path is not None
    assert engine_path.current_node.internal_data == dir_path


def test_engine_from_node_factory_failure(tmp_path: Path):
    """Verify factory yields None if the host directory does not physically exist."""
    missing_path = tmp_path / "does_not_exist"
    node = VfsNode(name="bad", is_dir=True, internal_data=missing_path)
    
    assert LocalFileEngine.from_node(node) is None


def test_engine_get_content_sorting_and_cache(tmp_path: Path):
    """Verify directory listing matches directory-first sorting rules."""
    (tmp_path / "b_file.txt").write_text("content")
    (tmp_path / "a_dir").mkdir()
    
    engine = LocalFileEngine(initial_path=tmp_path, root_boundary=tmp_path)
    
    content = engine.get_content()
    assert len(content) == 2
    
    # Directory comes first, file follows
    assert content[0].name == "a_dir"
    assert content[0].is_dir is True
    assert content[1].name == "b_file.txt"
    assert content[1].is_dir is False


def test_engine_navigation_up_and_down(tmp_path: Path):
    """Verify navigation mutates current_node accurately."""
    root_dir = tmp_path.resolve()
    sub_dir = root_dir / "child"
    sub_dir.mkdir()
    
    engine = LocalFileEngine(initial_path=root_dir, root_boundary=root_dir)
    
    # Step down into child directory
    child_node = VfsNode(name="child", is_dir=True, internal_data=sub_dir)
    assert engine.navigate_to(child_node) is True
    assert engine.current_node.internal_data == sub_dir
    
    # Step back up to parent
    assert engine.navigate_up() is True
    assert engine.current_node.internal_data == root_dir


def test_engine_sandbox_protection(tmp_path: Path):
    """Verify navigation is strictly blocked beyond root_boundary threshold."""
    root_dir = tmp_path.resolve()
    engine = LocalFileEngine(initial_path=root_dir, root_boundary=root_dir)
    
    assert engine.is_at_root_level() is True
    assert engine.navigate_up() is False  # Escape attempt blocked
    assert engine.current_node.internal_data == root_dir


def test_engine_navigate_to_root(tmp_path: Path):
    """Verify instant reset back to sandbox root boundary."""
    root_dir = tmp_path.resolve()
    deep_path = root_dir / "l1" / "l2"
    deep_path.mkdir(parents=True)
    
    engine = LocalFileEngine(initial_path=deep_path, root_boundary=root_dir)
    assert engine.current_node.internal_data == deep_path
    
    engine.navigate_to_root()
    assert engine.current_node.internal_data == root_dir


def test_engine_write_and_read_bytes(tmp_path: Path):
    """Verify data stream translation pipeline handles standard write/read cycles."""
    engine = LocalFileEngine(initial_path=tmp_path, root_boundary=tmp_path)
    filename = "test.bin"
    binary_data = b"hello_world_123"
    
    # Test writing data stream
    assert engine.write_file_bytes(filename, binary_data) is True
    
    # Test reading back data stream (Assuming engine file_bytes fix is applied)
    file_node = VfsNode(name=filename, is_dir=False, internal_data=tmp_path / filename)
    assert engine.read_file_bytes(file_node) == binary_data


def test_engine_delete_node(tmp_path: Path):
    """Verify targeted filesystem node removal."""
    engine = LocalFileEngine(initial_path=tmp_path, root_boundary=tmp_path)
    
    target_file = tmp_path / "kill_me.txt"
    target_file.write_text("data")
    file_node = VfsNode(name="kill_me.txt", is_dir=False, internal_data=target_file)
    
    assert engine.delete_node(file_node) is True
    assert not target_file.exists()

def test_local_engine_get_system_drives():
    """Verify cross-platform system drive scanning fetches valid directory nodes."""
    # Execute the static method call mapping context pipeline
    detected_drives = LocalFileEngine.get_system_drives()
    
    # Every running environment must contain at least one storage baseline root root (e.g., C:\\ or /)
    assert len(detected_drives) >= 1
    
    for drive_node in detected_drives:
        assert isinstance(drive_node, VfsNode)
        assert drive_node.is_dir is True
        assert drive_node.internal_data.exists()
        assert drive_node.internal_data.is_dir()



def test_copy_to_file(engine, tmp_path):
    """Проверка успешного копирования одиночного файла."""
    # 1. Создаем исходный файл во временной папке pytest
    src_file = tmp_path / "source.txt"
    src_file.write_text("Hello World", encoding="utf-8")
    src_node = VfsNode(name="source.txt", is_dir=False, internal_data=src_file)

    # 2. Создаем целевую папку
    dst_dir = tmp_path / "target_folder"
    dst_dir.mkdir()
    dst_dir_node = VfsNode(name="target_folder", is_dir=True, internal_data=dst_dir)

    # 3. Выполняем копирование через движок
    result = engine.copy_to(src_node, dst_dir_node)

    # 4. Проверки через стандартный assert
    assert result is True, "Метод copy_to должен вернуть True"
    
    expected_copied_file = dst_dir / "source.txt"
    assert expected_copied_file.exists(), "Скопированный файл должен физически существовать"
    assert src_file.exists(), "Оригинальный файл НЕ должен исчезнуть при копировании"
    assert expected_copied_file.read_text(encoding="utf-8") == "Hello World"


def test_copy_to_directory(engine, tmp_path):
    """Проверка рекурсивного копирования папки со всем вложенным содержимым."""
    # 1. Создаем структуру: /src_dir/inner.txt
    src_dir = tmp_path / "src_dir"
    src_dir.mkdir()
    inner_file = src_dir / "inner.txt"
    inner_file.write_text("Nested data", encoding="utf-8")
    src_node = VfsNode(name="src_dir", is_dir=True, internal_data=src_dir)

    # 2. Создаем целевую папку
    dst_dir = tmp_path / "dst_dir"
    dst_dir.mkdir()
    dst_dir_node = VfsNode(name="dst_dir", is_dir=True, internal_data=dst_dir)

    # 3. Копируем
    result = engine.copy_to(src_node, dst_dir_node)

    # 4. Проверки
    assert result is True
    expected_dir = dst_dir / "src_dir"
    expected_file = expected_dir / "inner.txt"
    
    assert expected_dir.is_dir(), "Целевая папка должна создаться"
    assert expected_file.exists(), "Вложенный файл должен скопироваться вместе с папкой"
    assert expected_file.read_text(encoding="utf-8") == "Nested data"


def test_move_to_file(engine, tmp_path):
    """Проверка успешного перемещения файла (оригинал должен исчезнуть)."""
    # 1. Создаем исходный файл
    src_file = tmp_path / "move_me.txt"
    src_file.write_text("Move payload", encoding="utf-8")
    src_node = VfsNode(name="move_me.txt", is_dir=False, internal_data=src_file)

    # 2. Создаем целевую папку
    dst_dir = tmp_path / "destination"
    dst_dir.mkdir()
    dst_dir_node = VfsNode(name="destination", is_dir=True, internal_data=dst_dir)

    # 3. Перемещаем
    result = engine.move_to(src_node, dst_dir_node)

    # 4. Проверки
    assert result is True, "Метод move_to должен вернуть True"
    
    expected_moved_file = dst_dir / "move_me.txt"
    assert expected_moved_file.exists(), "Файл должен появиться в целевой папке"
    assert not src_file.exists(), "Исходный файл должен физически исчезнуть после перемещения"


def test_operations_with_missing_source(engine, tmp_path):
    """Проверка поведения методов, если физического файла на диске нет."""
    fake_path = tmp_path / "does_not_exist.txt"
    fake_node = VfsNode(name="fake.txt", is_dir=False, internal_data=fake_path)

    dst_dir_node = VfsNode(name="root", is_dir=True, internal_data=tmp_path)

    # Движок не должен выбрасывать исключение наружу, он возвращает False
    copy_result = engine.copy_to(fake_node, dst_dir_node)
    move_result = engine.move_to(fake_node, dst_dir_node)

    assert copy_result is False, "copy_to должен вернуть False, если источника нет"
    assert move_result is False, "move_to должен вернуть False, если источника нет"


def test_move_to_directory(engine, tmp_path):
    """Проверка успешного перемещения папки со всем вложенным содержимым."""
    # 1. Создаем исходную структуру: /src_dir/nested.txt
    src_dir = tmp_path / "src_dir"
    src_dir.mkdir()
    inner_file = src_dir / "nested.txt"
    inner_file.write_text("Secret Data", encoding="utf-8")
    src_node = VfsNode(name="src_dir", is_dir=True, internal_data=src_dir)

    # 2. Создаем целевую папку, куда будем перемещать
    dst_dir = tmp_path / "dst_dir"
    dst_dir.mkdir()
    dst_dir_node = VfsNode(name="dst_dir", is_dir=True, internal_data=dst_dir)

    # 3. Выполняем перемещение через движок
    result = engine.move_to(src_node, dst_dir_node)

    # 4. Проверки
    assert result is True, "Метод move_to должен вернуть True"
    
    # Ожидаемые пути на новом месте
    expected_moved_dir = dst_dir / "src_dir"
    expected_moved_file = expected_moved_dir / "nested.txt"
    
    # Проверяем, что на новом месте всё появилось и данные целы
    assert expected_moved_dir.is_dir(), "Папка должна появиться в целевой директории"
    assert expected_moved_file.exists(), "Вложенный файл должен переместиться вместе с папкой"
    assert expected_moved_file.read_text(encoding="utf-8") == "Secret Data"
    
    # Самое главное: проверяем, что старая папка и её файлы ФИЗИЧЕСКИ ИСЧЕЗЛИ
    assert not src_dir.exists(), "Исходная папка должна полностью исчезнуть"
    assert not inner_file.exists(), "Вложенный файл в исходной папке должен исчезнуть"