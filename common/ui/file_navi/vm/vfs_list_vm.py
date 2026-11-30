from pathlib import Path

from kivy.event import EventDispatcher
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)

from vfs import *

from .file_style import FileStyle


class VfsListViewModel(EventDispatcher):
    ui_items = ListProperty([])
    active_index = NumericProperty(-1)
    action_name = StringProperty("")
    action_index = NumericProperty(-1)
    opened_node = ObjectProperty(None, force_dispatch=True, allownone=True)
    is_focused = BooleanProperty(False) 
    need_update = BooleanProperty(False, force_dispatch=True)


    def __init__(self, engine: FileEngineA, **kwargs):
        super().__init__(**kwargs)
        self.engine = engine or LocalFileEngine()
        self.selected_indices = set()
        
        self.accumulative_clipboard = []
        '''[(VfsNode_1, 'copy'), (VfsNode_2, 'move'), ...]
        '''

        self.styles = {
            'directory': FileStyle(icon_source="icons/folder.png", text_color=[1, 0.85, 0.4, 1], is_bold=True),
            'default_file': FileStyle(icon_source="", text_color=[0.9, 0.9, 0.9, 1]),
            'text_file': FileStyle(icon_source="icons/text_file.png", text_color=[0.4, 0.8, 1, 1]),
            'archive': FileStyle(icon_source="icons/archive.png", text_color=[1, 0.4, 0.4, 1])
        }

        self.refresh_state()
        if self.ui_items:
            self.active_index = 0

    def _get_style_for_node(self, node):
        if getattr(node, 'is_dir', False): 
            return self.styles['directory']
        name = getattr(node, 'name', '').lower()
        if name.endswith('.txt'): 
            return self.styles['text_file']
        if name.endswith('.zip') or name.endswith('.rar'): 
            return self.styles['archive']
        return self.styles['default_file']

    def refresh_state(self):
        nodes = self.engine.get_content()
        formatted_items = []
        for i, node in enumerate(nodes):
            node_style = self._get_style_for_node(node)
            formatted_items.append({
                'node': node,
                'vm': self,
                'style': node_style,
                'is_active': False,# (i == self.active_index),
                'is_selected': (i in self.selected_indices)
            })
        self.ui_items = formatted_items

    def set_active_index(self, index):
        if not (0 <= index < len(self.ui_items)):
            return

        old_index = self.active_index
        self.active_index = index

        if 0 <= old_index < len(self.ui_items):
            self.ui_items[old_index]['is_active'] = False
            
        self.ui_items[index]['is_active'] = True

        self.need_update = True

    def toggle_selection_at_current(self):

        if not (0 <= self.active_index < len(self.ui_items)):
            return

        if self.ui_items[self.active_index]['node'].name == '..':
            return

        if self.active_index in self.selected_indices:
            self.selected_indices.remove(self.active_index)
            self.ui_items[self.active_index]['is_selected'] = False
        else:
            self.selected_indices.add(self.active_index)
            self.ui_items[self.active_index]['is_selected'] = True

        self.need_update = True

    def open_current_active(self) -> bool:
        if 0 <= self.active_index < len(self.ui_items):
            current_node = self.ui_items[self.active_index]['node']
            is_opened = self.engine.navigate_to(current_node)
            if is_opened:
                self.selected_indices.clear()
                self.refresh_state()    
                prev_node = self.engine.previous_node
                active_index = next((i for i, item in enumerate(self.ui_items) if item['node'] == prev_node), 0)
                self.set_active_index(active_index)
                self.opened_node = current_node
            return is_opened
        return False
                

    def select_all_files(self):
        for i, item in enumerate(self.ui_items):
            node_name = getattr(item['node'], 'name', '')
            
            if node_name == '..':
                continue
                
            self.selected_indices.add(i)
            item['is_selected'] = True

        self.need_update = True

    #-------------------------------------------------------------------------------------
    def add_selected_to_buffer(self, operation_type: str):
        """
        Добавляет выделенные файлы из ТЕКУЩЕЙ папки в общий буфер обмена.
        operation_type: может быть 'copy' (Ctrl+C) или 'move' (Ctrl+X)
        """
        # Собираем выделенные файлы
        selected_nodes = [item['node'] for item in self.ui_items if item['is_selected']]
        
        if not selected_nodes:
            print("[Буфер] Нет выделенных элементов для добавления.")
            return

        # Накапливаем их в буфер, связывая каждый файл с его типом операции
        for node in selected_nodes:
            # Чтобы один и тот же файл случайно не добавился дважды, проверяем его наличие
            # (сравниваем через наш крутой перегруженный оператор __eq__ по URL)
            already_in_buffer = any(cached_node == node for cached_node, _ in self.accumulative_clipboard)
            
            if not already_in_buffer:
                self.accumulative_clipboard.append((node, operation_type))
                
        print(f"[Буфер] Добавлено элементов: {len(selected_nodes)} в режиме '{operation_type}'. "
              f"Всего в очереди: {len(self.accumulative_clipboard)}")
              
        # После добавления в буфер можно сбросить серое выделение в текущей папке
        self.selected_indices.clear()
        self.need_update = True

    # Хоткеи теперь просто вызывают один метод с нужным параметром:
    def copy_to_buffer(self):
        self.add_selected_to_buffer('copy')

    def cut_to_buffer(self):
        self.add_selected_to_buffer('move')

    def paste_from_buffer(self):
        """Ctrl + V: Универсальный разбор накопленного буфера из разных папок."""
        if not self.accumulative_clipboard:
            print("[Буфер] Буфер обмена пуст, вставлять нечего.")
            return

        # 1. Извлекаем путь целевой папки из текущего узла движка
        target_node = self.engine.current_node
        target_raw_path = target_node.internal_data if hasattr(target_node, 'internal_data') else target_node
        target_directory = Path(target_raw_path).resolve()

        # Счётчики для красивого лога в консоли или UI
        copied_count = 0
        moved_count = 0

        # 2. Перебираем элементы буфера по одному
        for node_raw, op in self.accumulative_clipboard:
            # Извлекаем путь файлового объекта для проверок вложенности
            path_obj = Path(node_raw.internal_data).resolve()
            source_dir = path_obj.parent

            # --- Проверка 1: Вставка в ту же самую папку ---
            if source_dir == target_directory:
                if op == 'move':
                    print(f"[Буфер] Пропущено: {node_raw.name} уже находится в этой папке.")
                    continue
                elif op == 'copy':
                    print(f"[Буфер] Пропущено: нельзя копировать {node_raw.name} в ту же папку без переименования.")
                    continue

            # --- Проверка 2: Защита от перемещения папки внутрь самой себя ---
            if op == 'move' and node_raw.is_dir:
                if target_directory.is_relative_to(path_obj):
                    print(f"[Ошибка] Нельзя переместить папку {node_raw.name} внутрь самой себя.")
                    continue

            # --- 3. Выполнение операций через новые методы движка ---
            if op == 'copy':
                # Вызываем точечный copy_to
                if self.engine.copy_to(src_node=node_raw, dst_dir_node=target_node):
                    copied_count += 1
            elif op == 'move':
                # Вызываем точечный move_to
                if self.engine.move_to(src_node=node_raw, dst_dir_node=target_node):
                    moved_count += 1

        # Логируем итог операции
        if copied_count > 0:
            print(f"[Операция] Успешно скопировано объектов: {copied_count}")
        if moved_count > 0:
            print(f"[Операция] Успешно перемещено объектов: {moved_count}")

        # Полностью очищаем буфер обмена после завершения вставки
        self.accumulative_clipboard.clear()
        
        # Обновляем состояние интерфейса Kivy, чтобы пользователь увидел новые файлы
        self.refresh_state()

    def delete_nodes(self):
        """Вызывается по Ctrl + D. Определяет, что именно нужно удалить."""
        nodes_to_delete = []
        from_clipboard = False

        # Приоритет 1: Накопленный буфер обмена
        if self.accumulative_clipboard:
            nodes_to_delete = [node for node, op in self.accumulative_clipboard]
            from_clipboard = True

        # Приоритет 2: Множественное выделение на экране (selected_indices)
        elif self.selected_indices:
            # Достаем VfsNode по индексам из списка элементов текущей папки
            # ЗАМЕНИТЕ 'self.current_items' на ваше реальное имя списка с VfsNode!
            nodes_to_delete = [self.current_items[i] for i in self.selected_indices if i < len(self.current_items)]

        # Приоритет 3: Текущий активный элемент (active_index), если он выбран (>-1)
        elif self.active_index >= 0:
            # Чтобы избежать случайного удаления, здесь можно вызывать Popup подтверждения.
            # Если вы уверены, что подтверждение пока не нужно, оставляем прямое добавление:
            if self.active_index < len(self.current_items):
                nodes_to_delete = [self.current_items[self.active_index]]

        # Если удалять нечего — выходим
        if not nodes_to_delete:
            print("[Удаление] Нет выбранных элементов для удаления.")
            return False  # или return True/False в зависимости от handle_key

        # Выполняем физическое удаление
        print(f"[Удаление] Запрос на удаление {len(nodes_to_delete)} элементов...")
        success_count = 0
        
        for node in nodes_to_delete:
            # Вызываем ваш метод удаления в движке
            if self.engine.delete_node(node):
                success_count += 1

        print(f"[Удаление] Успешно удалено элементов: {success_count} из {len(nodes_to_delete)}")

        # Очищаем состояния в зависимости от того, откуда удаляли
        if from_clipboard:
            self.accumulative_clipboard.clear()
        
        # В любом случае сбрасываем выделение на экране, так как старых элементов больше нет
        self.selected_indices.clear()
        self.active_index -= 1

        # Обновляем состояние интерфейса
        self.refresh_state()
        return True

    @property
    def active_node(self) -> VfsNode:
        if self.active_index > 0 and self.active_index < len(self.ui_items):
            return self.ui_items[self.active_index]['node']
        else: return None

    @property
    def active_name(self):
        return self.active_node and self.active_node.name      
    
    #---------------------------------------------------------------------
    
    def handle_keys(self, key_code, modifiers):
        if not self.is_focused:
                    return False

        is_ctrl =  modifiers and ('ctrl' in modifiers or 'meta' in modifiers)
        
        if is_ctrl:
            return self.handle_ctrl_key(key_code=key_code)
        else:
            return self.handle_key(key_code, modifiers)
        
        
    def handle_key(self, key_code, modifiers):
       
        total = len(self.ui_items)
        if total == 0:
            return False

        # Перехват клавиши TAB (код клавиши 9)
        if key_code == 9:
            # Сбрасываем фокус с себя, вызывая событие переключения в App
            self.is_focused = False
            return True
 
        r = True
        match key_code:
            case 273: # up arrow
                self.set_active_index(max(0, self.active_index - 1))
            case 274: # down arrow
                self.set_active_index(min(total - 1, self.active_index + 1))
            case 32: # space       
                self.toggle_selection_at_current()
            case 13: # enter
                if not self.open_current_active():
                    self.action_index = self.active_index
                    self.action_name = self.active_name or ""
            case 278: # home
                self.set_active_index(0)
            case 279: # end
                self.set_active_index(total-1)

            case _:
                r = False
            
        return r

    def handle_ctrl_key(self, key_code):
        r = True
        match key_code:
            case 97: # Ctrl+a
                self.select_all_files()
            case 99:   # Ctrl + C
                self.add_selected_to_buffer(operation_type="copy")
            case 120:  # Ctrl + X
                self.add_selected_to_buffer(operation_type="move")
            case 118:  # Ctrl + V
                self.paste_from_buffer()
            case _:
                r = False
        return r