from __future__ import annotations

import math
from .geometry2d import reflect_vector
from .geometry3d import reflect_vector3d
from .transform import Transform


class RigidBody:
    """Компонент кинематики и динамической физики для 2D и 3D объектов."""

    __slots__ = (
        'mass',
        'gravity',
        'drag',
        'angular_drag',
        'restitution',
        'max_speed',
        
        'speed_x',
        'speed_y',
        'speed_z',
        'speed_rx',
        'speed_ry',
        'speed_rz',
        'speed_sx',
        'speed_sy',
        'speed_sz',
        '_force_x',
        '_force_y',
        '_force_z',
    )

    def __init__(
        self,
        mass: float = 1.0,
        gravity: float = 0.0,
        drag: float = 0.0,
        angular_drag: float = 0.0,
        max_speed: float | None = None,
        restitution: float = 0.0,
    ) -> None:
        self.restitution = restitution
        self.mass: float = max(1e-5, float(mass))
        self.gravity: float = float(gravity)
        self.drag: float = max(0.0, float(drag))
        self.angular_drag: float = max(0.0, float(angular_drag))
        self.max_speed: float | None = float(max_speed) if max_speed is not None else None

        self.speed_x: float = 0.0
        self.speed_y: float = 0.0
        self.speed_z: float = 0.0

        self.speed_rx: float = 0.0
        self.speed_ry: float = 0.0
        self.speed_rz: float = 0.0

        self.speed_sx: float = 0.0
        self.speed_sy: float = 0.0
        self.speed_sz: float = 0.0

        self._force_x: float = 0.0
        self._force_y: float = 0.0
        self._force_z: float = 0.0

    def add_force(self, fx: float, fy: float, fz: float = 0.0) -> None:
        self._force_x += float(fx)
        self._force_y += float(fy)
        self._force_z += float(fz)

    def add_impulse(self, ix: float, iy: float, iz: float = 0.0) -> None:
        self.speed_x += float(ix) / self.mass
        self.speed_y += float(iy) / self.mass
        self.speed_z += float(iz) / self.mass

    def clear_forces(self) -> None:
        self._force_x = 0.0
        self._force_y = 0.0
        self._force_z = 0.0

    def set_velocity_along_axis(
        self,
        axis_x: float,
        axis_y: float,
        axis_z: float,
        speed: float,
        *,
        normalize: bool = True,
    ) -> None:
        """Задаёт вектор скорости вдоль произвольной оси."""
        ax, ay, az = float(axis_x), float(axis_y), float(axis_z)
        spd = float(speed)
        if normalize:
            length = math.sqrt(ax * ax + ay * ay + az * az)
            if length < 1e-8:
                self.speed_x = self.speed_y = self.speed_z = 0.0
                return
            inv = spd / length
            self.speed_x = ax * inv
            self.speed_y = ay * inv
            self.speed_z = az * inv
        else:
            self.speed_x = ax * spd
            self.speed_y = ay * spd
            self.speed_z = az * spd

    def set_move_velocity_2d(
        self,
        transform: Transform,
        forward_speed: float,
        strafe_speed: float = 0.0,
    ) -> None:
        """Мгновенно задаёт скорость в 2D относительно взгляда (Top-Down / аркада)."""
        fx, fy = transform.get_forward_vector2d()
        rx, ry = transform.get_right_vector2d()
        self.speed_x = (fx * forward_speed) + (rx * strafe_speed)
        self.speed_y = (fy * forward_speed) + (ry * strafe_speed)

    def add_relative_force_2d(
        self,
        transform: Transform,
        forward_force: float,
        strafe_force: float = 0.0,
    ) -> None:
        """Прикладывает силу в 2D относительно взгляда (гонки / инерция / дрифт)."""
        fx, fy = transform.get_forward_vector2d()
        rx, ry = transform.get_right_vector2d()
        world_fx = (fx * forward_force) + (rx * strafe_force)
        world_fy = (fy * forward_force) + (ry * strafe_force)
        self.add_force(world_fx, world_fy, 0.0)

    def _apply_damping_and_clamp_2d(self, dt: float) -> None:
        """Apply linear/angular drag and clamp 2D linear speed to max_speed."""
        if self.drag > 0.0:
            factor = max(0.0, 1.0 - self.drag * dt)
            self.speed_x *= factor
            self.speed_y *= factor
        if self.angular_drag > 0.0:
            ang_factor = max(0.0, 1.0 - self.angular_drag * dt)
            self.speed_rz *= ang_factor
        if self.max_speed is not None:
            spd_sq = self.speed_x * self.speed_x + self.speed_y * self.speed_y
            max_sq = self.max_speed * self.max_speed
            if spd_sq > max_sq and spd_sq > 1e-12:
                scale = self.max_speed / math.sqrt(spd_sq)
                self.speed_x *= scale
                self.speed_y *= scale

    def _apply_damping_and_clamp_3d(self, dt: float) -> None:
        """Apply linear/angular drag (ground friction on XZ when grounded) and clamp 3D linear speed."""
        if self.drag > 0.0 and abs(self.speed_y) <= 0.05:
            factor = max(0.0, 1.0 - self.drag * dt)
            self.speed_x *= factor
            self.speed_z *= factor
        if self.angular_drag > 0.0:
            ang_factor = max(0.0, 1.0 - self.angular_drag * dt)
            self.speed_rx *= ang_factor
            self.speed_ry *= ang_factor
            self.speed_rz *= ang_factor
        if self.max_speed is not None:
            spd_sq = (
                self.speed_x * self.speed_x
                + self.speed_y * self.speed_y
                + self.speed_z * self.speed_z
            )
            max_sq = self.max_speed * self.max_speed
            if spd_sq > max_sq and spd_sq > 1e-12:
                scale = self.max_speed / math.sqrt(spd_sq)
                self.speed_x *= scale
                self.speed_y *= scale
                self.speed_z *= scale


    def update_physics(self, transform: Transform, dt: float) -> bool:
        """Integrate full 3D forces, gravity, drag, and velocities into Transform."""
        dt_f = float(dt)
        if dt_f <= 0.0:
            return False

        inv_mass = 1.0 / self.mass
        acc_x = self._force_x * inv_mass
        acc_y = self._force_y * inv_mass + self.gravity
        acc_z = self._force_z * inv_mass

        self.speed_x += acc_x * dt_f
        self.speed_y += acc_y * dt_f
        self.speed_z += acc_z * dt_f

        self._apply_damping_and_clamp_3d(dt_f)

        dx = self.speed_x * dt_f
        dy = self.speed_y * dt_f
        dz = self.speed_z * dt_f
        moved = abs(dx) > 1e-7 or abs(dy) > 1e-7 or abs(dz) > 1e-7
        if moved:
            transform.add_translation(dx, dy, dz)

        drx = self.speed_rx * dt_f
        dry = self.speed_ry * dt_f
        drz = self.speed_rz * dt_f
        rotated = abs(drx) > 1e-7 or abs(dry) > 1e-7 or abs(drz) > 1e-7
        if rotated:
            transform.add_rotation(drx, dry, drz)

        if abs(self.speed_sx) > 1e-7 or abs(self.speed_sy) > 1e-7 or abs(self.speed_sz) > 1e-7:
            transform.set_scale(
                transform.sx + self.speed_sx * dt_f,
                transform.sy + self.speed_sy * dt_f,
                transform.sz + self.speed_sz * dt_f,
            )

        self.clear_forces()
        return moved or rotated

    def update_physics_2d(self, transform: Transform, dt: float) -> bool:
        """Fast 2D physics integration (X, Y translation and RZ rotation)."""
        dt_f = float(dt)
        if dt_f <= 0.0:
            return False

        inv_mass = 1.0 / self.mass
        acc_x = self._force_x * inv_mass
        acc_y = self._force_y * inv_mass + self.gravity

        self.speed_x += acc_x * dt_f
        self.speed_y += acc_y * dt_f

        self._apply_damping_and_clamp_2d(dt_f)

        dx = self.speed_x * dt_f
        dy = self.speed_y * dt_f
        drz = self.speed_rz * dt_f

        moved = abs(dx) > 1e-7 or abs(dy) > 1e-7
        rotated = abs(drz) > 1e-7

        if moved:
            transform.add_translation(dx, dy, 0.0)
        if rotated:
            transform.add_rotation(0.0, 0.0, drz)

        self._force_x = 0.0
        self._force_y = 0.0
        return moved or rotated

    def reflect_velocity(
        self,
        nx: float,
        ny: float,
        restitution: float | None = None,
    ) -> None:
        """Reflect 2D velocity vector across unit normal (nx, ny) if moving toward surface."""
        e = self.restitution if restitution is None else float(restitution)
        if self.speed_x * nx + self.speed_y * ny < 0.0:
            rx, ry = reflect_vector(self.speed_x, self.speed_y, nx, ny)
            self.speed_x = rx * e
            self.speed_y = ry * e

    def reflect_velocity_3d(
        self,
        nx: float,
        ny: float,
        nz: float,
        restitution: float | None = None,
    ) -> None:
        """Reflect 3D velocity vector across unit normal (nx, ny, nz) if moving toward surface."""
        e = self.restitution if restitution is None else float(restitution)
        if self.speed_x * nx + self.speed_y * ny + self.speed_z * nz < 0.0:
            rx, ry, rz = reflect_vector3d(self.speed_x, self.speed_y, self.speed_z, nx, ny, nz)
            self.speed_x = rx * e
            self.speed_y = ry * e
            self.speed_z = rz * e
