from __future__ import annotations

from typing import Callable

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


class ArchitectureFactory:
    """Procedural 3D builder for architectural elements: floors, ceilings, walls, doorways, windows, and stairs."""

    @classmethod
    def _build_quad_wall_parts(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float,
        height: float,
        segments: list[tuple[str, float, float, float, float]],
        *,
        uv_scale: float,
        texture: Texture | None,
        texture_name: str | None,
        color: tuple[float, float, float, float],
        double_sided: bool,
    ) -> list[ModelPart]:
        hw = width * 0.5
        hh = height * 0.5
        parts: list[ModelPart] = []

        for seg_name, x0, y0, x1, y1 in segments:
            if x1 <= x0 or y1 <= y0:
                continue
            cache_key = f'arch_wall_seg_{x0}_{y0}_{x1}_{y1}_{uv_scale}'

            def _build_seg(ax0=x0, ay0=y0, ax1=x1, ay1=y1) -> Mesh:
                u0, u1 = (ax0 + hw) * uv_scale, (ax1 + hw) * uv_scale
                v0, v1 = (ay0 + hh) * uv_scale, (ay1 + hh) * uv_scale
                pts = [(ax0, ay0, 0.0), (ax1, ay0, 0.0), (ax1, ay1, 0.0), (ax0, ay1, 0.0)]
                uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
                verts: list[float] = []
                for p, (u, v) in zip(pts, uvs):
                    verts.extend([p[0], p[1], p[2], 0.0, 0.0, 1.0, u, v])
                return Mesh(
                    vertices=np.array(verts, dtype=np.float32),
                    indices=np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16),
                    format=VertexFormat.POS3_NORM_UV,
                )

            mesh = get_mesh(cache_key, _build_seg)
            parts.append(
                ModelPart(
                    name=seg_name,
                    mesh=mesh,
                    texture=texture,
                    texture_name=texture_name,
                    color=color,
                    draw_mode='triangles',
                    double_sided=double_sided,
                )
            )
        return parts

    @classmethod
    def plane(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 1.0,
        height: float = 1.0,
        *,
        axis: str = 'xz',
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'plane',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 3D plane centered at (0, 0, 0) for floors ('xz') or walls ('xy'/'zy')."""
        axis_norm = axis.lower()
        cache_key = f'arch_plane_{axis_norm}_{width}_{height}_{uv_scale}'

        def _build() -> Mesh:
            hw = width * 0.5
            hh = height * 0.5
            u_max = width * uv_scale
            v_max = height * uv_scale

            if axis_norm == 'xz':
                pts = [(-hw, 0.0, -hh), (hw, 0.0, -hh), (hw, 0.0, hh), (-hw, 0.0, hh)]
                n = (0.0, 1.0, 0.0)
            elif axis_norm == 'xy':
                pts = [(-hw, -hh, 0.0), (hw, -hh, 0.0), (hw, hh, 0.0), (-hw, hh, 0.0)]
                n = (0.0, 0.0, 1.0)
            elif axis_norm == 'zy':
                pts = [(0.0, -hh, -hw), (0.0, -hh, hw), (0.0, hh, hw), (0.0, hh, -hw)]
                n = (1.0, 0.0, 0.0)
            else:
                raise ValueError(f'Unsupported plane axis: {axis!r}. Use "xz", "xy", or "zy".')

            uvs = ((0.0, 0.0), (u_max, 0.0), (u_max, v_max), (0.0, v_max))
            verts: list[float] = []
            for p, (u, v) in zip(pts, uvs):
                verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])

            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        mesh = get_mesh(cache_key, _build)
        part = ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode='triangles',
            double_sided=double_sided,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def wall_with_door(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 8.0,
        height: float = 3.0,
        door_width: float = 2.4,
        door_height: float = 2.2,
        *,
        door_offset_x: float = 0.0,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'wall_with_door',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 3D wall in the XY plane centered at (0, 0, 0) with a doorway cutout."""
        hw = width * 0.5
        hh = height * 0.5
        dx0 = max(-hw, door_offset_x - door_width * 0.5)
        dx1 = min(hw, door_offset_x + door_width * 0.5)
        door_top_y = min(hh, -hh + door_height)

        segments = [
            ('left_pillar', -hw, -hh, dx0, hh),
            ('right_pillar', dx1, -hh, hw, hh),
            ('lintel', dx0, door_top_y, dx1, hh),
        ]
        parts = cls._build_quad_wall_parts(
            get_mesh,
            width,
            height,
            segments,
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            double_sided=double_sided,
        )
        model = Model(name=name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def wall_with_window(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 8.0,
        height: float = 3.0,
        window_width: float = 2.0,
        window_height: float = 1.2,
        *,
        sill_height: float = 0.9,
        window_offset_x: float = 0.0,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'wall_with_window',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 3D wall in the XY plane centered at (0, 0, 0) with a rectangular window cutout."""
        hw = width * 0.5
        hh = height * 0.5
        wx0 = max(-hw, window_offset_x - window_width * 0.5)
        wx1 = min(hw, window_offset_x + window_width * 0.5)
        wy0 = max(-hh, -hh + sill_height)
        wy1 = min(hh, wy0 + window_height)

        segments = [
            ('left_pillar', -hw, -hh, wx0, hh),
            ('right_pillar', wx1, -hh, hw, hh),
            ('sill', wx0, -hh, wx1, wy0),
            ('lintel', wx0, wy1, wx1, hh),
        ]
        parts = cls._build_quad_wall_parts(
            get_mesh,
            width,
            height,
            segments,
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            double_sided=double_sided,
        )
        model = Model(name=name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def stairs(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 2.0,
        height: float = 1.5,
        depth: float = 3.0,
        steps: int = 8,
        *,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = False,
        name: str = 'stairs',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 3D staircase ascending along +Z from Y=0 to Y=height, centered at X=0, Z=0."""
        n_steps = max(1, int(steps))
        cache_key = f'arch_stairs_{width}_{height}_{depth}_{n_steps}_{uv_scale}'

        def _build() -> Mesh:
            hx = width * 0.5
            hz = depth * 0.5
            step_h = height / n_steps
            step_d = depth / n_steps
            uw = width * uv_scale

            verts: list[float] = []
            idxs: list[int] = []
            base = 0

            def _add_quad(
                pts: list[tuple[float, float, float]],
                n: tuple[float, float, float],
                u_max: float,
                v_max: float,
            ) -> None:
                nonlocal base
                uvs = ((0.0, 0.0), (u_max, 0.0), (u_max, v_max), (0.0, v_max))
                for p, (u, v) in zip(pts, uvs):
                    verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])
                idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
                base += 4

            for i in range(n_steps):
                y0 = i * step_h
                y1 = (i + 1) * step_h
                z0 = -hz + i * step_d
                z1 = z0 + step_d

                _add_quad([(hx, y0, z0), (-hx, y0, z0), (-hx, y1, z0), (hx, y1, z0)], (0.0, 0.0, -1.0), uw, step_h * uv_scale)
                _add_quad([(-hx, y1, z1), (hx, y1, z1), (hx, y1, z0), (-hx, y1, z0)], (0.0, 1.0, 0.0), uw, step_d * uv_scale)
                _add_quad([(-hx, 0.0, z0), (-hx, 0.0, z1), (-hx, y1, z1), (-hx, y1, z0)], (-1.0, 0.0, 0.0), step_d * uv_scale, y1 * uv_scale)
                _add_quad([(hx, 0.0, z1), (hx, 0.0, z0), (hx, y1, z0), (hx, y1, z1)], (1.0, 0.0, 0.0), step_d * uv_scale, y1 * uv_scale)

            _add_quad([(-hx, 0.0, hz), (hx, 0.0, hz), (hx, height, hz), (-hx, height, hz)], (0.0, 0.0, 1.0), uw, height * uv_scale)
            _add_quad([(-hx, 0.0, -hz), (hx, 0.0, -hz), (hx, 0.0, hz), (-hx, 0.0, hz)], (0.0, -1.0, 0.0), uw, depth * uv_scale)

            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array(idxs, dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        mesh = get_mesh(cache_key, _build)
        part = ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode='triangles',
            double_sided=double_sided,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model


    @classmethod
    def build_entry(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        entry: dict,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[Model | None, list[tuple[float, float, float, float, float, float]]]:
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

        boxes: list[tuple[float, float, float, float, float, float]] = []

        if kind in ('floor', 'ceiling'):
            depth_xz = float(entry.get('depth', h))
            model = cls.plane(get_mesh, w, depth_xz, axis='xz', uv_scale=uv_scale, texture=texture, color=color, name=kind)
            if solid:
                if kind == 'floor':
                    boxes.append((-w * 0.5, -thickness, -depth_xz * 0.5, w * 0.5, 0.0, depth_xz * 0.5))
                else:
                    boxes.append((-w * 0.5, 0.0, -depth_xz * 0.5, w * 0.5, thickness, depth_xz * 0.5))
            return model, boxes

        if kind == 'wall':
            model = cls.plane(get_mesh, w, h, axis='xy', uv_scale=uv_scale, texture=texture, color=color, name='wall')
            if solid:
                boxes.append((-w * 0.5, -h * 0.5, -thickness * 0.5, w * 0.5, h * 0.5, thickness * 0.5))
            return model, boxes

        if kind in ('doorway', 'wall_with_door'):
            dw = float(entry.get('door_width', 2.4))
            dh = float(entry.get('door_height', 2.2))
            d_off = float(entry.get('door_offset_x', 0.0))
            model = cls.wall_with_door(
                get_mesh, w, h, door_width=dw, door_height=dh, door_offset_x=d_off,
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
                get_mesh, w, h, window_width=ww, window_height=wh, sill_height=sill, window_offset_x=w_off,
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
            model = cls.stairs(get_mesh, w, h, d, steps=steps, uv_scale=uv_scale, texture=texture, color=color)
            if solid:
                hw, hz = w * 0.5, d * 0.5
                step_h, step_d = h / steps, d / steps
                for i in range(steps):
                    y1 = (i + 1) * step_h
                    z0 = -hz + i * step_d
                    boxes.append((-hw, 0.0, z0, hw, y1, z0 + step_d))
            return model, boxes

        return None, []


    @classmethod
    def door_leaf(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 1.0,
        height: float = 2.1,
        thickness: float = 0.08,
        *,
        pivot: str = 'center',
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.55, 0.35, 0.18, 1.0),
        name: str = 'door_leaf',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 3D door leaf with base at Y=0 ('center' for sliding/lifting, 'hinge' at X=0 for swinging)."""
        pv = pivot.strip().lower()
        cache_key = f'arch_door_leaf_{width}_{height}_{thickness}_{pv}_{uv_scale}'

        def _build() -> Mesh:
            x0, x1 = (0.0, width) if pv == 'hinge' else (-width * 0.5, width * 0.5)
            y0, y1 = 0.0, height
            hz = thickness * 0.5
            uw, vh, ud = width * uv_scale, height * uv_scale, thickness * uv_scale

            faces = [
                ([(x0, y0,  hz), (x1, y0,  hz), (x1, y1,  hz), (x0, y1,  hz)], ( 0.0,  0.0,  1.0), uw, vh),
                ([(x1, y0, -hz), (x0, y0, -hz), (x0, y1, -hz), (x1, y1, -hz)], ( 0.0,  0.0, -1.0), uw, vh),
                ([(x0, y0, -hz), (x0, y0,  hz), (x0, y1,  hz), (x0, y1, -hz)], (-1.0,  0.0,  0.0), ud, vh),
                ([(x1, y0,  hz), (x1, y0, -hz), (x1, y1, -hz), (x1, y1,  hz)], ( 1.0,  0.0,  0.0), ud, vh),
                ([(x0, y1,  hz), (x1, y1,  hz), (x1, y1, -hz), (x0, y1, -hz)], ( 0.0,  1.0,  0.0), uw, ud),
                ([(x0, y0, -hz), (x1, y0, -hz), (x1, y0,  hz), (x0, y0,  hz)], ( 0.0, -1.0,  0.0), uw, ud),
            ]

            verts: list[float] = []
            idxs: list[int] = []
            base = 0
            for pts, n, u_max, v_max in faces:
                uvs = ((0.0, 0.0), (u_max, 0.0), (u_max, v_max), (0.0, v_max))
                for p, (u, v) in zip(pts, uvs):
                    verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])
                idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
                base += 4

            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array(idxs, dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        part = ModelPart(
            name=name,
            mesh=get_mesh(cache_key, _build),
            texture=texture,
            color=color,
            draw_mode='triangles',
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def revolving_door(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        radius: float = 1.4,
        height: float = 2.2,
        *,
        wings: int = 4,
        thickness: float = 0.06,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.55, 0.78, 0.88, 0.75),
        name: str = 'revolving_door',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a multi-wing revolving door rotor (mall entrance style) with base at Y=0."""
        n_wings = max(3, int(wings))
        cache_key = f'arch_revolving_{radius}_{height}_{n_wings}_{thickness}_{uv_scale}'

        def _build() -> Mesh:
            hz = thickness * 0.5
            ur, vh, ud = radius * uv_scale, height * uv_scale, thickness * uv_scale
            base_faces = [
                ([(0.0, 0.0,  hz), (radius, 0.0,  hz), (radius, height,  hz), (0.0, height,  hz)], ( 0.0,  0.0,  1.0), ur, vh),
                ([(radius, 0.0, -hz), (0.0, 0.0, -hz), (0.0, height, -hz), (radius, height, -hz)], ( 0.0,  0.0, -1.0), ur, vh),
                ([(radius, 0.0,  hz), (radius, 0.0, -hz), (radius, height, -hz), (radius, height,  hz)], ( 1.0,  0.0,  0.0), ud, vh),
                ([(0.0, height,  hz), (radius, height,  hz), (radius, height, -hz), (0.0, height, -hz)], ( 0.0,  1.0,  0.0), ur, ud),
            ]

            verts: list[float] = []
            idxs: list[int] = []
            base = 0
            for w_idx in range(n_wings):
                ang = (2.0 * np.pi * w_idx) / n_wings
                ca, sa = float(np.cos(ang)), float(np.sin(ang))
                for pts, n, u_max, v_max in base_faces:
                    uvs = ((0.0, 0.0), (u_max, 0.0), (u_max, v_max), (0.0, v_max))
                    nx = n[0] * ca - n[2] * sa
                    nz = n[0] * sa + n[2] * ca
                    for p, (u, v) in zip(pts, uvs):
                        rx = p[0] * ca - p[2] * sa
                        rz = p[0] * sa + p[2] * ca
                        verts.extend([rx, p[1], rz, nx, n[1], nz, u, v])
                    idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
                    base += 4

            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array(idxs, dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        part = ModelPart(
            name=name,
            mesh=get_mesh(cache_key, _build),
            texture=texture,
            color=color,
            draw_mode='triangles',
            double_sided=True,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model
