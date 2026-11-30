from dataclasses import dataclass
from typing import List, Optional

from vfs.vfs_node import VfsNode


@dataclass
class VfsActionContext:
    input_text: str                # Актуальный текст из текстового поля (имя файла)
    current_folder: VfsNode        # Текущая папка, где находится пользователь
    active_node: Optional[VfsNode] # Файл в фокусе (если есть)
    selected_nodes: List[VfsNode]  # Список всех выделенных файлов (если есть)
