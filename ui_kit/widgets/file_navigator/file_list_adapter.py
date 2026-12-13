import os
from kivy.metrics import dp, sp
from vfs import VfsNode
from ..recycle.styled_recycle_list_adapter import StyledRecycleListAdapter
from ..list.styled_list_item import StyledListItem


class FileListAdapter(StyledRecycleListAdapter):
    """Adapter converting VfsNode → dict for StyledRecycleView."""

    shared_groups = {
        'text': ('.txt', '.doc', '.docx', '.md', '.rtf', '.odt'),
        'pdf': ('.pdf',),
        'table': ('.csv', '.xls', '.xlsx', '.ods'),
        'images': ('.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp', '.svg', '.ico'),
        'audio': ('.mp3', '.wav', '.ogg', '.flac', '.aac', '.m4a'),
        'video': ('.mp4', '.mkv', '.avi', '.mov', '.webm', '.wmv'),
        'archive': ('.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz'),
        'code': ('.py', '.java', '.kt', '.cpp', '.c', '.h', '.hpp', '.js', '.ts', '.html', '.css', '.rs', '.go'),
        'config': ('.json', '.yaml', '.yml', '.toml', '.ini', '.xml', '.env'),
        'script': ('.sh', '.bash', '.bat', '.cmd', '.ps1'),
        'executable': ('.exe', '.msi', '.apk', '.deb', '.rpm', '.appimage', '.bin'),
    }

    shared_icons = {
        'parent_dir': 'arrow-up-bold-outline',
        'folder': 'folder',
        'file': 'file-outline',
        'text': 'text-box-outline',
        'pdf': 'file-pdf-box',
        'table': 'file-table-outline',
        'images': 'image-outline',
        'audio': 'music-note-outline',
        'video': 'movie-outline',
        'archive': 'archive-outline',
        'code': 'file-code-outline',
        'config': 'cog-outline',
        'script': 'console',
        'executable': 'application-cog-outline',
    }

    def __init__(self, vm, selection_state, **kwargs):
        self.vm = vm
        super().__init__(items=[], selection_state=selection_state, **kwargs)
        self._sync_items()
        vm.bind(ui_items=self._sync_items, need_update=self._sync_items)

    def _sync_items(self, *args):
        self.items = [
            self._node_to_dict(i, d) for i, d in enumerate(self.vm.ui_items)
        ]
        self.notify_data_changed()

    @staticmethod
    def _format_size(size: int) -> str:
        if size < 1024:
            return f'{size} B'
        for unit in ('KB', 'MB', 'GB'):
            size /= 1024
            if size < 1024:
                return f'{size:.1f} {unit}'
        return f'{size:.1f} TB'

    def _default_item_factory(self) -> StyledListItem:
        item = StyledListItem(
            style=self.item_style,
            auto_translate=False,
            background_color='surface',
            color='secondary',
            size_hint=(None, None),
            auto_size_y=True,
            icon_size=dp(24),
            show_separator=self.show_separator,
            separator_inset=dp(self.separator_inset),
        )

        if not any(item.padding):
            item.padding = [dp(16), dp(8), dp(16), dp(8)]

        if item._primary is not None:
            item._primary.font_size = sp(16)
        return item

    def _default_item_binder(self, view, index: int, item: dict) -> None:
        """Стандартный биндер + жирный текст и акцентная иконка для папок."""
        super()._default_item_binder(view, index, item)

        is_dir = item.get('is_dir', False)
        is_parent = item.get('is_parent', False)

        if getattr(view, '_primary', None) is not None:
            view._primary.bold = is_dir and not is_parent

        view.icon = item['icon']

        # Если StyledListItem поддерживает icon_color — выделяем папки акцентным цветом темы
        if hasattr(view, 'icon_color'):
            view.icon_color = 'primary' if (is_dir and not is_parent) else 'on_surface_variant'

    def estimate_height(self, index, item, view_type):
        return dp(48)

    @classmethod
    def _icon_for(cls, node: VfsNode) -> str:
        if node.name == '..':
            return cls.shared_icons.get('parent_dir', 'arrow-up-bold-outline')

        if node.is_dir:
            return cls.shared_icons.get('folder', 'folder')

        _, ext = os.path.splitext(node.name)
        ext = ext.lower()

        if ext:
            for group, exts in cls.shared_groups.items():
                if ext in exts:
                    return cls.shared_icons.get(group, cls.shared_icons['file'])

        return cls.shared_icons['file']

    def _node_to_dict(self, index: int, ui_item: dict) -> dict:
        node = ui_item['node']
        is_parent_link = node.name == '..'
        return {
            'type': 'item',
            'text': node.name,
            'secondary_text': '' if node.is_dir else self._format_size(node.size),
            'icon': self._icon_for(node),
            'value': index,
            'item_id': str(index),
            'selectable': not is_parent_link,
            'auto_select_on_click': True,
            '_node': node,
            'is_dir': bool(node.is_dir),
            'is_parent': is_parent_link,
        }
