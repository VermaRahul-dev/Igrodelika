from __future__ import annotations

from graphic_kit.g3d.factories.architecture.doors import build_door_leaf, build_revolving_door
from graphic_kit.g3d.factories.architecture.stairs import build_stairs
from graphic_kit.g3d.factories.architecture.surfaces import (
    build_plane,
    build_wall_with_door,
    build_wall_with_window,
)
from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


class ArchitectureFactory(BaseModelFactory):
    """Thin facade factory for architectural elements: floors, walls, doors, and stairs."""

    @classmethod
    def plane(cls, width: float = 1.0, height: float = 1.0, **kwargs) -> Model:
        return build_plane(width, height, **kwargs)

    @classmethod
    def wall_with_door(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        door_width: float = 2.4,
        door_height: float = 2.2,
        **kwargs,
    ) -> Model:
        return build_wall_with_door(width, height, door_width, door_height, **kwargs)

    @classmethod
    def wall_with_window(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        window_width: float = 2.0,
        window_height: float = 1.2,
        **kwargs,
    ) -> Model:
        return build_wall_with_window(width, height, window_width, window_height, **kwargs)

    @classmethod
    def stairs(
        cls,
        width: float = 2.0,
        height: float = 1.5,
        depth: float = 3.0,
        steps: int = 8,
        **kwargs,
    ) -> Model:
        return build_stairs(width, height, depth, steps, **kwargs)

    @classmethod
    def door_leaf(
        cls,
        width: float = 1.0,
        height: float = 2.1,
        thickness: float = 0.08,
        **kwargs,
    ) -> Model:
        return build_door_leaf(width, height, thickness, **kwargs)

    @classmethod
    def revolving_door(cls, radius: float = 1.4, height: float = 2.2, **kwargs) -> Model:
        return build_revolving_door(radius, height, **kwargs)

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        **kwargs,
    ) -> tuple[Model | None, list[AABB3D]]:
        """Build a procedural architectural Model and its local AABB collider boxes from a manifest dict."""
        kind = str(entry.get('type', 'wall')).strip().lower()
        uv_scale = float(entry.get('uv_scale', 0.5))
        thickness = float(entry.get('thickness', 0.24))
        solid = bool(entry.get('solid', kind not in ('floor', 'ceiling')))

        raw_size = entry.get('size')
        if isinstance(raw_size, (list, tuple)) and len(raw_size) >= 2:
            w = float(raw_size[0])
            h = float(raw_size[1])
            d = float(raw_size[2]) if len(raw_size) >= 3 else float(entry.get('depth', thickness))
        else:
            w = float(entry.get('width', 1.0))
            h = float(entry.get('height', 3.0))
            d = float(entry.get('depth', thickness))

        boxes: list[AABB3D] = []

        if kind in ('floor', 'ceiling'):
            depth_xz = float(entry.get('depth', h))
            model = cls.plane(w, depth_xz, axis='xz', uv_scale=uv_scale, texture=texture, color=color, name=kind)
            if solid:
                y0, y1 = (-thickness, 0.0) if kind == 'floor' else (0.0, thickness)
                boxes.append((-w * 0.5, y0, -depth_xz * 0.5, w * 0.5, y1, depth_xz * 0.5))
            return model, boxes

        if kind == 'wall':
            model = cls.plane(w, h, axis='xy', uv_scale=uv_scale, texture=texture, color=color, name='wall')
            if solid:
                boxes.append((-w * 0.5, -h * 0.5, -thickness * 0.5, w * 0.5, h * 0.5, thickness * 0.5))
            return model, boxes

        if kind in ('doorway', 'wall_with_door'):
            dw = float(entry.get('door_width', 2.4))
            dh = float(entry.get('door_height', 2.2))
            d_off = float(entry.get('door_offset_x', 0.0))
            model = cls.wall_with_door(
                w, h, door_width=dw, door_height=dh, door_offset_x=d_off,
                uv_scale=uv_scale, texture=texture, color=color,
            )
            if solid:
                hw, hh, ht = w * 0.5, h * 0.5, thickness * 0.5
                dx0 = max(-hw, d_off - dw * 0.5)
                dx1 = min(hw, d_off + dw * 0.5)
                d_top = min(hh, -hh + dh)
                if dx0 > -hw:
                    boxes.append((-hw, -hh, -ht, dx0, hh, ht))
                if dx1 < hw:
                    boxes.append((dx1, -hh, -ht, hw, hh, ht))
                if hh > d_top and dx1 > dx0:
                    boxes.append((dx0, d_top, -ht, dx1, hh, ht))
            return model, boxes

        if kind in ('window_wall', 'wall_with_window'):
            ww = float(entry.get('window_width', 2.0))
            wh = float(entry.get('window_height', 1.2))
            sill = float(entry.get('sill_height', 0.9))
            w_off = float(entry.get('window_offset_x', 0.0))
            model = cls.wall_with_window(
                w, h, window_width=ww, window_height=wh, sill_height=sill, window_offset_x=w_off,
                uv_scale=uv_scale, texture=texture, color=color,
            )
            if solid:
                hw, hh, ht = w * 0.5, h * 0.5, thickness * 0.5
                wx0 = max(-hw, w_off - ww * 0.5)
                wx1 = min(hw, w_off + ww * 0.5)
                wy0 = max(-hh, -hh + sill)
                wy1 = min(hh, wy0 + wh)
                if wx0 > -hw:
                    boxes.append((-hw, -hh, -ht, wx0, hh, ht))
                if wx1 < hw:
                    boxes.append((wx1, -hh, -ht, hw, hh, ht))
                if wy0 > -hh and wx1 > wx0:
                    boxes.append((wx0, -hh, -ht, wx1, wy0, ht))
                if hh > wy1 and wx1 > wx0:
                    boxes.append((wx0, wy1, -ht, wx1, hh, ht))
            return model, boxes

        if kind == 'stairs':
            steps = max(1, int(entry.get('steps', 8)))
            model = cls.stairs(w, h, d, steps=steps, uv_scale=uv_scale, texture=texture, color=color)
            if solid:
                hw, hz = w * 0.5, d * 0.5
                step_h, step_d = h / steps, d / steps
                for i in range(steps):
                    y1 = (i + 1) * step_h
                    z0 = -hz + i * step_d
                    boxes.append((-hw, 0.0, z0, hw, y1, z0 + step_d))
            return model, boxes

        return None, []
