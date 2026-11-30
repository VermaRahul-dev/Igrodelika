from __future__ import annotations

from game_engine.worlds.tile_game_object import DIRTY_POS


class MapViewportMixin:
    """Grid geometry, camera navigation, proportional resize zoom, and hit-testing."""

    def _grid_dims(self) -> tuple[int, int]:
        if self.adapter is None:
            return (0, 0)
        return self.adapter.get_grid_size()

    def _update_world_size(self) -> None:
        rows, cols = self._grid_dims()
        csize = float(self.cell_size)
        sp = float(self.spacing)
        pl, pt, pr, pb = (float(v) for v in self.padding)

        if rows <= 0 or cols <= 0:
            w = max(self._scroll.width, pl + pr)
            h = max(self._scroll.height, pt + pb)
        else:
            w = pl + pr + cols * csize + max(0, cols - 1) * sp
            h = pt + pb + rows * csize + max(0, rows - 1) * sp

        self._world.size = (max(w, self._scroll.width), max(h, self._scroll.height))

    def _on_geometry_changed(self, *a) -> None:
        self._update_world_size()
        for _, _, obj in self._active_objects.values():
            obj._dirty_mask |= DIRTY_POS
        self._layout_visible()

    def _on_viewport_resized(self, *a) -> None:
        from kivy.clock import Clock

        vw, vh = float(self._scroll.width), float(self._scroll.height)
        if vw <= 1.0 or vh <= 1.0:
            return

        is_first_layout = self._prev_vp_size is None

        if self.auto_fit:
            self._prev_vp_size = (vw, vh)
            self.fit_to_viewport()
            if is_first_layout:
                Clock.schedule_once(self._reset_initial_scroll, 0)
            return

        if getattr(self, 'scale_on_resize', True) and not is_first_layout:
            prev_w, prev_h = self._prev_vp_size
            if prev_w > 1.0 and prev_h > 1.0 and (abs(vw - prev_w) > 0.5 or abs(vh - prev_h) > 0.5):
                ratio = min(vw / prev_w, vh / prev_h)
                center_win = self._scroll.to_window(
                    self._scroll.x + vw * 0.5,
                    self._scroll.y + vh * 0.5,
                )
                self._prev_vp_size = (vw, vh)
                self.zoom_at(float(self.cell_size) * ratio, center_win)
                return

        self._prev_vp_size = (vw, vh)
        self._update_world_size()
        self._layout_visible()
        if is_first_layout:
            Clock.schedule_once(self._reset_initial_scroll, 0)

    def fit_to_viewport(self) -> None:
        rows, cols = self._grid_dims()
        vw, vh = float(self._scroll.width), float(self._scroll.height)
        if rows <= 0 or cols <= 0 or vw <= 1 or vh <= 1:
            return
        sp = float(self.spacing)
        pl, pt, pr, pb = (float(v) for v in self.padding)
        cw = (vw - pl - pr - max(0, cols - 1) * sp) / cols
        ch = (vh - pt - pb - max(0, rows - 1) * sp) / rows
        target = max(float(self.min_cell_size), min(float(self.max_cell_size), min(cw, ch)))
        if abs(float(self.cell_size) - target) > 0.25:
            self.cell_size = target
        else:
            self._update_world_size()
            self._schedule_layout()

    def zoom_at(self, new_cell_size: float, anchor_win_pos: tuple[float, float]) -> None:
        clamped = max(float(self.min_cell_size), min(float(self.max_cell_size), float(new_cell_size)))
        old_size = float(self.cell_size)
        if abs(clamped - old_size) < 0.05:
            return

        lx, ly = self._scroll.to_widget(*anchor_win_pos)
        wx, wy = self._scroll.to_local(lx, ly)
        old_w, old_h = max(1.0, float(self._world.width)), max(1.0, float(self._world.height))
        rel_x = wx / old_w
        rel_y = wy / old_h

        self.cell_size = clamped
        self._update_world_size()

        new_w, new_h = float(self._world.width), float(self._world.height)
        vp_w, vp_h = float(self._scroll.width), float(self._scroll.height)
        max_dx = new_w - vp_w
        max_dy = new_h - vp_h

        if max_dx > 0:
            target_left = rel_x * new_w - lx
            self._scroll.scroll_x = max(0.0, min(1.0, target_left / max_dx))
        if max_dy > 0:
            target_bottom = rel_y * new_h - ly
            self._scroll.scroll_y = max(0.0, min(1.0, target_bottom / max_dy))

        for _, _, obj in self._active_objects.values():
            obj._dirty_mask |= DIRTY_POS
        self._sync_visible_objects(0.0)
        self._layout_visible()

    def _reset_initial_scroll(self, _dt: float) -> None:
        self._scroll.scroll_x = 0.0
        self._scroll.scroll_y = 1.0
        self._layout_visible()

    def scroll_to_cell(self, row: int, col: int, center: bool = True) -> None:
        rows, cols = self._grid_dims()
        if rows <= 0 or cols <= 0:
            return
        row = max(0, min(rows - 1, int(row)))
        col = max(0, min(cols - 1, int(col)))

        x, y, w, h = self._cell_rect(row, col)
        cx, cy = x + w * 0.5, y + h * 0.5
        vp_w, vp_h = float(self._scroll.width), float(self._scroll.height)
        max_dx = float(self._world.width) - vp_w
        max_dy = float(self._world.height) - vp_h

        if max_dx > 0:
            left = (cx - vp_w * 0.5) if center else x
            self._scroll.scroll_x = max(0.0, min(1.0, left / max_dx))
        if max_dy > 0:
            bottom = (cy - vp_h * 0.5) if center else y
            self._scroll.scroll_y = max(0.0, min(1.0, bottom / max_dy))

        self._layout_visible()

    def _cell_rect(self, row: int, col: int) -> tuple[float, float, float, float]:
        csize = float(self.cell_size)
        sp = float(self.spacing)
        pl, pt, _, _ = (float(v) for v in self.padding)
        step = csize + sp
        x = pl + col * step
        y = self._world.height - pt - (row + 1) * csize - row * sp
        return (x, y, csize, csize)

    def _object_to_world_pos(
        self,
        row: float,
        col: float,
        scale_x: float,
        scale_y: float,
    ) -> tuple[float, float]:
        csize = float(self.cell_size)
        sp = float(self.spacing)
        pl, pt, _, _ = (float(v) for v in self.padding)
        step = csize + sp
        w_px = csize * scale_x
        h_px = csize * scale_y

        wx = pl + col * step + (csize - w_px) / 2.0
        wy = (
            self._world.height
            - pt
            - (row + 1) * csize
            - row * sp
            + (csize - h_px) / 2.0
        )
        return (wx, wy)

    def cell_at_win_pos(self, win_x: float, win_y: float) -> tuple[int, int] | None:
        rows, cols = self._grid_dims()
        if rows <= 0 or cols <= 0:
            return None
        wx, wy = self._world.to_widget(win_x, win_y)

        csize = float(self.cell_size)
        sp = float(self.spacing)
        step = csize + sp
        if step <= 0:
            return None

        pl, pt, _, _ = (float(v) for v in self.padding)
        col = int((wx - pl) // step)
        row = int((self._world.height - pt - wy) // step)
        if 0 <= row < rows and 0 <= col < cols:
            return (row, col)
        return None

    def object_at_win_pos(self, win_x: float, win_y: float):
        """Return topmost visible `GameObject` whose sprite contains `(win_x, win_y)`, or None."""
        wx, wy = self._world.to_widget(win_x, win_y)
        for view in self.overlay_layer.children:
            if getattr(view, 'opacity', 1.0) <= 0.01:
                continue
            if view.collide_point(wx, wy):
                for _pkey, active_view, obj in self._active_objects.values():
                    if active_view is view:
                        return obj
        return None

    def objects_in_win_rect(
        self,
        p1_win: tuple[float, float],
        p2_win: tuple[float, float],
    ) -> list:
        """Return all visible `GameObject` entities whose sprites intersect the window rect."""
        x1, y1 = self._world.to_widget(*p1_win)
        x2, y2 = self._world.to_widget(*p2_win)
        rx0, rx1 = min(x1, x2), max(x1, x2)
        ry0, ry1 = min(y1, y2), max(y1, y2)

        hit: list = []
        for view in reversed(self.overlay_layer.children):
            if getattr(view, 'opacity', 1.0) <= 0.01:
                continue
            vx0, vy0 = float(view.x), float(view.y)
            vx1, vy1 = vx0 + float(view.width), vy0 + float(view.height)
            if vx1 >= rx0 and vx0 <= rx1 and vy1 >= ry0 and vy0 <= ry1:
                for _pkey, active_view, obj in self._active_objects.values():
                    if active_view is view:
                        hit.append(obj)
                        break
        return hit
