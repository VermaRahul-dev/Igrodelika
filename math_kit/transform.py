from __future__ import annotations

import math
from typing import Any, Callable, Sequence
import numpy as np

DIRTY_POS = 1
DIRTY_TRANSFORM = 2


class Transform:
    """Универсальная 2D/3D трансформация на NumPy (OpenGL Column-Major 4x4)."""

    __slots__ = (
        '_translation',
        '_rotation',
        '_scale',
        '_matrix',
        '_is_dirty',
        'render_dirty',
        '_inv_matrix',
        '_is_inverse_dirty',
        '_cached_cos_z',
        '_cached_sin_z',
        'on_dirty',
    )

    def __init__(
        self,
        translation: Sequence[float] | None = None,
        rotation: Sequence[float] | None = None,
        scale: Sequence[float] | None = None,
        on_dirty: Callable[[int], None] | None = None,
        *,
        x: float | None = None,
        y: float | None = None,
        z: float | None = None,
        rx: float | None = None,
        ry: float | None = None,
        rz: float | None = None,
        sx: float | None = None,
        sy: float | None = None,
        sz: float | None = None,
    ) -> None:
        tx = float(translation[0]) if translation is not None else 0.0
        ty = float(translation[1]) if translation is not None else 0.0
        tz = float(translation[2]) if (translation is not None and len(translation) > 2) else 0.0
        if x is not None:
            tx = float(x)
        if y is not None:
            ty = float(y)
        if z is not None:
            tz = float(z)
        self._translation: list[float] = [tx, ty, tz]

        arx = float(rotation[0]) if rotation is not None else 0.0
        ary = float(rotation[1]) if rotation is not None else 0.0
        arz = float(rotation[2]) if (rotation is not None and len(rotation) > 2) else 0.0
        if rx is not None:
            arx = float(rx)
        if ry is not None:
            ary = float(ry)
        if rz is not None:
            arz = float(rz)
        self._rotation: list[float] = [arx % 360.0, ary % 360.0, arz % 360.0]

        asx = float(scale[0]) if scale is not None else 1.0
        asy = float(scale[1]) if scale is not None else 1.0
        asz = float(scale[2]) if (scale is not None and len(scale) > 2) else 1.0
        if sx is not None:
            asx = float(sx)
        if sy is not None:
            asy = float(sy)
        if sz is not None:
            asz = float(sz)
        self._scale: list[float] = [asx, asy, asz]

        self._matrix = np.eye(4, dtype=np.float32, order='F')
        self._inv_matrix = np.eye(4, dtype=np.float32, order='F')
        self._is_dirty = True
        self._is_inverse_dirty = True
        self.render_dirty = True

        rad_z = math.radians(self._rotation[2])
        self._cached_cos_z = math.cos(rad_z)
        self._cached_sin_z = math.sin(rad_z)
        self.on_dirty = on_dirty


    def _mark_dirty(self, mask: int) -> None:
        self._is_dirty = True
        self._is_inverse_dirty = True
        self.render_dirty = True
        if self.on_dirty is not None:
            self.on_dirty(mask)

    # ------------------------------------------------------------------ #
    # Позиция (tx, ty, tz)
    # ------------------------------------------------------------------ #

    @property
    def tx(self) -> float:
        return self._translation[0]

    @tx.setter
    def tx(self, value: float) -> None:
        val = float(value)
        if val != self._translation[0]:
            self._translation[0] = val
            self._mark_dirty(DIRTY_POS)

    @property
    def ty(self) -> float:
        return self._translation[1]

    @ty.setter
    def ty(self, value: float) -> None:
        val = float(value)
        if val != self._translation[1]:
            self._translation[1] = val
            self._mark_dirty(DIRTY_POS)

    @property
    def tz(self) -> float:
        return self._translation[2]

    @tz.setter
    def tz(self, value: float) -> None:
        val = float(value)
        if val != self._translation[2]:
            self._translation[2] = val
            self._mark_dirty(DIRTY_POS)

    @property
    def position(self) -> tuple[float, float, float]:
        return (self._translation[0], self._translation[1], self._translation[2])

    # ------------------------------------------------------------------ #
    # Поворот в градусах (rx, ry, rz)
    # ------------------------------------------------------------------ #

    @property
    def rx(self) -> float:
        return self._rotation[0]

    @rx.setter
    def rx(self, val: float) -> None:
        norm = float(val) % 360.0
        if norm != self._rotation[0]:
            self._rotation[0] = norm
            self._mark_dirty(DIRTY_TRANSFORM)

    @property
    def ry(self) -> float:
        return self._rotation[1]

    @ry.setter
    def ry(self, val: float) -> None:
        norm = float(val) % 360.0
        if norm != self._rotation[1]:
            self._rotation[1] = norm
            self._mark_dirty(DIRTY_TRANSFORM)

    @property
    def rz(self) -> float:
        return self._rotation[2]

    @rz.setter
    def rz(self, val: float) -> None:
        norm = float(val) % 360.0
        if norm != self._rotation[2]:
            self._rotation[2] = norm
            self._mark_dirty(DIRTY_TRANSFORM)

    @property
    def rotation(self) -> tuple[float, float, float]:
        return (self._rotation[0], self._rotation[1], self._rotation[2])

    # ------------------------------------------------------------------ #
    # Масштаб (sx, sy, sz)
    # ------------------------------------------------------------------ #

    @property
    def sx(self) -> float:
        return self._scale[0]

    @sx.setter
    def sx(self, val: float) -> None:
        v = float(val)
        if v != self._scale[0]:
            self._scale[0] = v
            self._mark_dirty(DIRTY_POS)

    @property
    def sy(self) -> float:
        return self._scale[1]

    @sy.setter
    def sy(self, val: float) -> None:
        v = float(val)
        if v != self._scale[1]:
            self._scale[1] = v
            self._mark_dirty(DIRTY_POS)

    @property
    def sz(self) -> float:
        return self._scale[2]

    @sz.setter
    def sz(self, val: float) -> None:
        v = float(val)
        if v != self._scale[2]:
            self._scale[2] = v
            self._mark_dirty(DIRTY_POS)

    @property
    def scale(self) -> tuple[float, float, float]:
        return (self._scale[0], self._scale[1], self._scale[2])

    def set_scale(self, sx: float, sy: float, sz: float = 1.0) -> None:
        fsx, fsy, fsz = float(sx), float(sy), float(sz)
        if self._scale[0] != fsx or self._scale[1] != fsy or self._scale[2] != fsz:
            self._scale[0] = fsx
            self._scale[1] = fsy
            self._scale[2] = fsz
            self._mark_dirty(DIRTY_POS)

    # ------------------------------------------------------------------ #
    # Методы перемещения и вращения
    # ------------------------------------------------------------------ #

    def set_pos(self, x: float, y: float, z: float = 0.0) -> None:
        fx, fy, fz = float(x), float(y), float(z)
        if self._translation[0] != fx or self._translation[1] != fy or self._translation[2] != fz:
            self._translation[0] = fx
            self._translation[1] = fy
            self._translation[2] = fz
            self._mark_dirty(DIRTY_POS)

    def add_translation(self, x: float, y: float, z: float = 0.0) -> None:
        if x == 0.0 and y == 0.0 and z == 0.0:
            return
        self._translation[0] += float(x)
        self._translation[1] += float(y)
        self._translation[2] += float(z)
        self._mark_dirty(DIRTY_POS)

    def set_rotation(self, rx: float, ry: float, rz: float = 0.0) -> None:
        nrx, nry, nrz = float(rx) % 360.0, float(ry) % 360.0, float(rz) % 360.0
        if self._rotation[0] != nrx or self._rotation[1] != nry or self._rotation[2] != nrz:
            self._rotation[0] = nrx
            self._rotation[1] = nry
            self._rotation[2] = nrz
            self._mark_dirty(DIRTY_TRANSFORM)

    def add_rotation(self, x: float, y: float, z: float = 0.0) -> None:
        if x == 0.0 and y == 0.0 and z == 0.0:
            return
        self._rotation[0] = (self._rotation[0] + float(x)) % 360.0
        self._rotation[1] = (self._rotation[1] + float(y)) % 360.0
        self._rotation[2] = (self._rotation[2] + float(z)) % 360.0
        self._mark_dirty(DIRTY_TRANSFORM)


    def move_along_axis(
        self,
        axis_x: float,
        axis_y: float,
        axis_z: float,
        distance: float,
        *,
        normalize: bool = True,
    ) -> None:
        """Сдвигает объект вдоль произвольного вектора (axis_x, axis_y, axis_z) на distance."""
        if distance == 0.0:
            return
        ax, ay, az = float(axis_x), float(axis_y), float(axis_z)
        if normalize:
            length = math.sqrt(ax * ax + ay * ay + az * az)
            if length < 1e-8:
                return
            inv = float(distance) / length
            self.add_translation(ax * inv, ay * inv, az * inv)
        else:
            d = float(distance)
            self.add_translation(ax * d, ay * d, az * d)

    def step_towards_2d(self, target_x: float, target_y: float, max_step: float) -> bool:
        """Делает шаг к (target_x, target_y) длиной не более max_step. Возвращает True, если цель достигнута."""
        dx = float(target_x) - self._translation[0]
        dy = float(target_y) - self._translation[1]
        dist = math.hypot(dx, dy)
        if dist <= max_step or dist < 1e-6:
            self.set_pos(target_x, target_y, self._translation[2])
            return True
        ratio = max_step / dist
        self.add_translation(dx * ratio, dy * ratio, 0.0)
        return False

    def step_towards_3d(
        self,
        target_x: float,
        target_y: float,
        target_z: float,
        max_step: float,
    ) -> bool:
        """Делает шаг к (target_x, target_y, target_z) длиной не более max_step. Возвращает True, если цель достигнута."""
        dx = float(target_x) - self._translation[0]
        dy = float(target_y) - self._translation[1]
        dz = float(target_z) - self._translation[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist <= max_step or dist < 1e-6:
            self.set_pos(target_x, target_y, target_z)
            return True
        ratio = max_step / dist
        self.add_translation(dx * ratio, dy * ratio, dz * ratio)
        return False

    # ------------------------------------------------------------------ #
    # Векторы направления и относительное движение (2D и 3D)
    # ------------------------------------------------------------------ #

    def get_forward_vector2d(self) -> tuple[float, float]:
        if self._is_dirty:
            self._compose_matrix()
        return self._cached_cos_z, self._cached_sin_z

    def get_right_vector2d(self) -> tuple[float, float]:
        if self._is_dirty:
            self._compose_matrix()
        return self._cached_sin_z, -self._cached_cos_z

    def move_forward_backward2d(self, distance: float) -> None:
        if distance == 0.0:
            return
        fx, fy = self.get_forward_vector2d()
        self.add_translation(fx * distance, fy * distance, 0.0)

    def strafe2d(self, distance: float) -> None:
        if distance == 0.0:
            return
        rx, ry = self.get_right_vector2d()
        self.add_translation(rx * distance, ry * distance, 0.0)

    def get_forward_vector3d(self) -> tuple[float, float, float]:
        """Возвращает 3D-вектор взгляда с учётом тангажа (rx) и рысканья (ry)."""
        rad_x = math.radians(self._rotation[0])
        rad_y = math.radians(self._rotation[1])
        cos_x = math.cos(rad_x)
        fx = math.sin(rad_y) * cos_x
        fy = -math.sin(rad_x)
        fz = math.cos(rad_y) * cos_x
        return fx, fy, fz

    def get_right_vector3d(self) -> tuple[float, float, float]:
        """Вектор 'вправо' для стрейфа в 3D."""
        rad_y = math.radians(self._rotation[1] + 90.0)
        return math.sin(rad_y), 0.0, math.cos(rad_y)

    def move_forward_backward(self, distance: float) -> None:
        if distance == 0.0:
            return
        fx, fy, fz = self.get_forward_vector3d()
        self.add_translation(fx * distance, fy * distance, fz * distance)

    def strafe(self, distance: float) -> None:
        if distance == 0.0:
            return
        rx, ry, rz = self.get_right_vector3d()
        self.add_translation(rx * distance, ry * distance, rz * distance)

    def reverse_orientation2d(self) -> None:
        self.rz += 180.0

    def reverse_orientation3d(self) -> None:
        self.ry += 180.0

    # ------------------------------------------------------------------ #
    # Матрицы 4x4 (OpenGL Column-Major) и трансформация вершин
    # ------------------------------------------------------------------ #

    def reset(self) -> None:
        self._translation[0:3] = (0.0, 0.0, 0.0)
        self._rotation[0:3] = (0.0, 0.0, 0.0)
        self._scale[0:3] = (1.0, 1.0, 1.0)
        self._mark_dirty(DIRTY_POS | DIRTY_TRANSFORM)

    def _compose_matrix(self) -> None:
        if not self._is_dirty:
            return

        rad_x = math.radians(self._rotation[0])
        rad_y = math.radians(self._rotation[1])
        rad_z = math.radians(self._rotation[2])
        cx, sx = math.cos(rad_x), math.sin(rad_x)
        cy, sy = math.cos(rad_y), math.sin(rad_y)
        cz, sz = math.cos(rad_z), math.sin(rad_z)
        self._cached_cos_z = cz
        self._cached_sin_z = sz

        s_x, s_y, s_z = self._scale[0], self._scale[1], self._scale[2]

        m00 = (cy * cz) * s_x
        m01 = (sx * sy * cz - cx * sz) * s_x
        m02 = (-cx * sy * cz + sx * sz) * s_x

        m10 = (cy * sz) * s_y
        m11 = (-sx * sy * sz + cx * cz) * s_y
        m12 = (cx * sy * sz + sx * cz) * s_y

        m20 = sy * s_z
        m21 = (-sx * cy) * s_z
        m22 = (cx * cy) * s_z

        self._matrix[0, 0] = m00
        self._matrix[0, 1] = m01
        self._matrix[0, 2] = m02
        self._matrix[1, 0] = m10
        self._matrix[1, 1] = m11
        self._matrix[1, 2] = m12
        self._matrix[2, 0] = m20
        self._matrix[2, 1] = m21
        self._matrix[2, 2] = m22

        self._matrix[0, 3] = self._translation[0]
        self._matrix[1, 3] = self._translation[1]
        self._matrix[2, 3] = self._translation[2]

        self._is_dirty = False

    def _compose_inverse_matrix(self) -> None:
        if not self._is_inverse_dirty:
            return

        inv_sx = 1.0 / self._scale[0] if self._scale[0] != 0.0 else 1.0
        inv_sy = 1.0 / self._scale[1] if self._scale[1] != 0.0 else 1.0
        inv_sz = 1.0 / self._scale[2] if self._scale[2] != 0.0 else 1.0

        rad_x = math.radians(self._rotation[0])
        rad_y = math.radians(self._rotation[1])
        rad_z = math.radians(self._rotation[2])

        cx, sx = math.cos(rad_x), -math.sin(rad_x)
        cy, sy = math.cos(rad_y), -math.sin(rad_y)
        cz, sz = math.cos(rad_z), -math.sin(rad_z)

        m00 = (cy * cz) * inv_sx
        m01 = (cy * sz) * inv_sy
        m02 = (-sy) * inv_sz

        m10 = (sx * sy * cz - cx * sz) * inv_sx
        m11 = (sx * sy * sz + cx * cz) * inv_sy
        m12 = (sx * cy) * inv_sz

        m20 = (cx * sy * cz + sx * sz) * inv_sx
        m21 = (cx * sy * sz - sx * cz) * inv_sy
        m22 = (cx * cy) * inv_sz

        tx = -self._translation[0]
        ty = -self._translation[1]
        tz = -self._translation[2]

        inv_pos_x = (cy * cz) * tx + (cx * sz + sx * sy * cz) * ty + (sx * sz - cx * sy * cz) * tz
        inv_pos_y = (-cy * sz) * tx + (cx * cz - sx * sy * sz) * ty + (sx * cz + cx * sy * sz) * tz
        inv_pos_z = (sy) * tx + (-sx * cy) * ty + (cx * cy) * tz

        inv_pos_x *= inv_sx
        inv_pos_y *= inv_sy
        inv_pos_z *= inv_sz

        self._inv_matrix[0, 0] = m00
        self._inv_matrix[1, 0] = m10
        self._inv_matrix[2, 0] = m20
        self._inv_matrix[3, 0] = 0.0

        self._inv_matrix[0, 1] = m01
        self._inv_matrix[1, 1] = m11
        self._inv_matrix[2, 1] = m21
        self._inv_matrix[3, 1] = 0.0

        self._inv_matrix[0, 2] = m02
        self._inv_matrix[1, 2] = m12
        self._inv_matrix[2, 2] = m22
        self._inv_matrix[3, 2] = 0.0

        self._inv_matrix[0, 3] = inv_pos_x
        self._inv_matrix[1, 3] = inv_pos_y
        self._inv_matrix[2, 3] = inv_pos_z
        self._inv_matrix[3, 3] = 1.0

        self._is_inverse_dirty = False

    @property
    def matrix(self) -> np.ndarray:
        if self._is_dirty:
            self._compose_matrix()
        return self._matrix

    @property
    def inverted_matrix(self) -> np.ndarray:
        if self._is_inverse_dirty:
            self._compose_inverse_matrix()
        return self._inv_matrix

    def transform_mesh_inplace(
        self,
        source_mesh: Any,
        target_mesh: Any,
        coords_dim: int = 2,
        stride: int = 4,
    ) -> None:
        """Трансформирует вершины source_mesh в target_mesh in-place под любой stride."""
        np.copyto(target_mesh.vertices, source_mesh.vertices)

        num_vertices = len(source_mesh.vertices) // stride
        if num_vertices == 0:
            return

        xyzw = np.empty((num_vertices, 4), dtype=np.float32)
        xyzw[:, 2] = 0.0
        xyzw[:, 3] = 1.0

        xyzw[:, 0] = source_mesh.vertices[0 : num_vertices * stride : stride]
        xyzw[:, 1] = source_mesh.vertices[1 : num_vertices * stride : stride]

        if coords_dim == 3 and stride > 2:
            xyzw[:, 2] = source_mesh.vertices[2 : num_vertices * stride : stride]

        result_4d = (self.matrix @ xyzw.T).T

        target_mesh.vertices[0 : num_vertices * stride : stride] = result_4d[:, 0]
        target_mesh.vertices[1 : num_vertices * stride : stride] = result_4d[:, 1]

        if coords_dim == 3 and stride > 2:
            target_mesh.vertices[2 : num_vertices * stride : stride] = result_4d[:, 2]
