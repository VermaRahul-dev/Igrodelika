
from vfs.vfs_node import VfsNode


def test_vfs_node_default_values():
    """Проверяем, что дефолтные значения полей инициализируются корректно."""
    node = VfsNode(name="documents", is_dir=True)
    
    assert node.name == "documents"
    assert node.is_dir is True
    assert node.size == 0
    assert node.url == ""
    assert node.is_virtual_root is False
    assert node.internal_data is None
    assert node.tree_content is None


def test_vfs_node_is_parent_link_by_name():
    """Проверяем, что нода распознается как parent-ссылка, если имя начинается с '..'."""
    node = VfsNode(name="..", is_dir=True)
    assert node.is_parent_link is True

    node_with_dots = VfsNode(name="...backup", is_dir=True)
    assert node_with_dots.is_parent_link is True


def test_vfs_node_is_parent_link_by_virtual_root():
    """Проверяем, что нода распознается как parent-ссылка, если выставлен флаг виртуального корня."""
    node = VfsNode(name="RootFolder", is_dir=True, is_virtual_root=True)
    assert node.is_parent_link is True


def test_vfs_node_is_not_parent_link():
    """Проверяем обычные файлы и папки на свойство parent-ссылки."""
    file_node = VfsNode(name="main.py", is_dir=False)
    assert file_node.is_parent_link is False

    dir_node = VfsNode(name="projects", is_dir=True)
    assert dir_node.is_parent_link is False
