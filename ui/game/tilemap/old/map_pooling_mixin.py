from __future__ import annotations

from kivy.clock import Clock
from kivy.uix.widget import Widget

from game_engine.worlds.tile_game_object import DIRTY_ALL


class MapPoolingMixin:
    """Virtualized cell & GameObject view pooling, batch invalidation, and auto_tick."""

    def _visible_bounds(self) -> tuple[int, int, int, int]:
        rows, cols = self._grid_dims()
        if rows <= 0 or cols <= 0:
            return (0, -1, 0, -1)

        csize = float(self.cell_size)
        sp = float(self.spacing)
        step = max(1e-5, csize + sp)
        margin = int(self.viewport_margin)
        pl, pt, _, _ = (float(v) for v in self.padding)

        world_w, world_h = float(self._world.width), float(self._world.height)
        vp_w, vp_h = float(self._scroll.width), float(self._scroll.height)
        max_dx = max(0.0, world_w - vp_w)
        max_dy = max(0.0, world_h - vp_h)

        vis_left = float(self._scroll.scroll_x) * max_dx
        vis_bottom = float(self._scroll.scroll_y) * max_dy
        vis_right = vis_left + vp_w
        vis_top = vis_bottom + vp_h

        c0 = max(0, int((vis_left - pl) // step) - margin)
        c1 = min(cols - 1, int((vis_right - pl) // step) + margin)
        r0 = max(0, int((world_h - pt - vis_top) // step) - margin)
        r1 = min(rows - 1, int((world_h - pt - vis_bottom) // step) + margin)
        return (r0, r1, c0, c1)

    def _schedule_layout(self, *a) -> None:
        if not self._layout_scheduled:
            self._layout_scheduled = True
            Clock.schedule_once(self._do_scheduled_layout, 0)

    def _do_scheduled_layout(self, _dt: float) -> None:
        self._layout_scheduled = False
        self._layout_visible()

    def _acquire_and_place_cell(self, row: int, col: int, cell_type: str, csize: float) -> None:
        pool = self._pools.get(cell_type)
        view = pool.pop() if pool else self.adapter.create_cell(cell_type)
        view.size_hint = (None, None)
        x, y, w, h = self._cell_rect(row, col)
        view.pos = (x, y)
        view.size = (w, h)
        self.adapter.bind_cell(view, row, col, csize)
        self._active[(row, col)] = (cell_type, view)
        self.tile_layer.add_widget(view)

    def _recycle_cell(self, key: tuple[int, int]) -> None:
        entry = self._active.pop(key, None)
        if entry is None:
            return
        cell_type, view = entry
        if self.adapter is not None:
            self.adapter.unbind_cell(view)
        if view.parent is self.tile_layer:
            self.tile_layer.remove_widget(view)
        self._pools.setdefault(cell_type, []).append(view)

    def _layout_visible(self) -> None:
        if self.adapter is None:
            return
        r0, r1, c0, c1 = self._visible_bounds()
        csize = float(self.cell_size)

        for key in list(self._active.keys()):
            r, c = key
            if r < r0 or r > r1 or c < c0 or c > c1:
                self._recycle_cell(key)

        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                entry = self._active.get((r, c))
                if entry is None:
                    ctype = self.adapter.get_cell_type(r, c)
                    self._acquire_and_place_cell(r, c, ctype, csize)
                else:
                    _, view = entry
                    x, y, w, h = self._cell_rect(r, c)
                    view.pos = (x, y)
                    view.size = (w, h)

        self._sync_visible_objects(0.0)

    def _acquire_object_view(self, obj) -> tuple[str, Widget]:
        pool_key = self.adapter.get_object_pool_key(obj)
        pool = self._object_pools.get(pool_key)
        view = pool.pop() if pool else self.adapter.create_object_view(pool_key)
        view.size_hint = (None, None)
        view.opacity = 1.0          # <-- вернуть видимость при выдаче из пула
        self.adapter.bind_object_view(view, obj)
        obj._dirty_mask = DIRTY_ALL
        obj._view = view
        return pool_key, view

    def _recycle_object(self, entity_id: str) -> None:
        entry = self._active_objects.pop(entity_id, None)
        if entry is None:
            return
        pool_key, view, obj = entry
        if self.adapter is not None:
            self.adapter.unbind_object_view(view, obj)
        if view.parent is not None:
            view.parent.remove_widget(view)
        view.opacity = 0.0
        if obj is not None:
            obj._view = None
        self._object_pools.setdefault(pool_key, []).append(view)

    def _sync_visible_objects(self, dt: float = 0.0) -> None:
        if self.adapter is None:
            return

        r0, r1, c0, c1 = self._visible_bounds()
        csize = float(self.cell_size)
        visible_objs = list(self.adapter.get_visible_objects(r0, r1, c0, c1))
        visible_ids = {obj.entity_id for obj in visible_objs}

        for eid in list(self._active_objects.keys()):
            if eid not in visible_ids:
                self._recycle_object(eid)

        for obj in visible_objs:
            entry = self._active_objects.get(obj.entity_id)
            if entry is None:
                pool_key, view = self._acquire_object_view(obj)
                self._active_objects[obj.entity_id] = (pool_key, view, obj)
                self.overlay_layer.add_widget(view)
            else:
                _, view, _ = entry

            self.adapter.sync_object_view(view, obj, csize, self._object_to_world_pos)

            if dt > 0.0:
                upd = getattr(view, 'update', None)
                if callable(upd):
                    upd(dt)

    def update(self, dt: float) -> None:
        """Single game-loop tick: advance world model, sync dirty cells & visible sprites."""
        if self.adapter is not None:
            tick_fn = getattr(self.adapter, 'tick', None)
            if callable(tick_fn):
                tick_fn(dt)

        for _, view in self._active.values():
            upd = getattr(view, 'update', None)
            if callable(upd):
                upd(dt)

        self._sync_visible_objects(dt)

    def _sync_auto_tick(self, *_a) -> None:
        if getattr(self, 'auto_tick', False) and self.parent is not None:
            if self._tick_ev is None:
                self._tick_ev = Clock.schedule_interval(self.update, 1.0 / 60.0)
        elif self._tick_ev is not None:
            self._tick_ev.cancel()
            self._tick_ev = None