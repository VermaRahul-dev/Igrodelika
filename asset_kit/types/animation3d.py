from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
from typing import Any, Callable

def _quat_to_mat4(q: np.ndarray) -> np.ndarray:
    """Convert unit quaternion [x, y, z, w] to 4x4 rotation matrix."""
    x, y, z, w = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z

    return np.array([
        [1.0 - 2.0 * (yy + zz), 2.0 * (xy - wz),       2.0 * (xz + wy),       0.0],
        [2.0 * (xy + wz),       1.0 - 2.0 * (xx + zz), 2.0 * (yz - wx),       0.0],
        [2.0 * (xz - wy),       2.0 * (yz + wx),       1.0 - 2.0 * (xx + yy), 0.0],
        [0.0,                   0.0,                   0.0,                   1.0],
    ], dtype=np.float32)


def _trs_to_mat4(t: np.ndarray, r: np.ndarray, s: np.ndarray) -> np.ndarray:
    """Compose Translation (3,), Rotation quat xyzw (4,), Scale (3,) into 4x4 matrix."""
    m = _quat_to_mat4(r)
    m[0, :3] *= s[0]
    m[1, :3] *= s[1]
    m[2, :3] *= s[2]
    m[0, 3] = t[0]
    m[1, 3] = t[1]
    m[2, 3] = t[2]
    return m


def _quat_slerp(q0: np.ndarray, q1: np.ndarray, alpha: float) -> np.ndarray:
    """Spherical linear interpolation between two quaternions [x, y, z, w]."""
    dot = float(np.dot(q0, q1))
    if dot < 0.0:
        q1 = -q1
        dot = -dot
    if dot > 0.9995:
        res = q0 + alpha * (q1 - q0)
        norm = float(np.linalg.norm(res))
        return res / norm if norm > 1e-8 else q0
    theta_0 = np.arccos(np.clip(dot, -1.0, 1.0))
    sin_theta_0 = np.sin(theta_0)
    theta = theta_0 * alpha
    s0 = np.sin(theta_0 - theta) / sin_theta_0
    s1 = np.sin(theta) / sin_theta_0
    return (s0 * q0 + s1 * q1).astype(np.float32)


@dataclass(slots=True)
class Skeleton3D:
    """Skeletal armature hierarchy and bind-pose matrices."""
    joint_names: list[str]
    parent_indices: np.ndarray          # int32 shape (J,), -1 for root joints
    inverse_bind_matrices: np.ndarray   # float32 shape (J, 4, 4)
    rest_pos: np.ndarray                # float32 shape (J, 3)
    rest_rot: np.ndarray                # float32 shape (J, 4) xyzw
    rest_scale: np.ndarray              # float32 shape (J, 3)

    @property
    def joint_count(self) -> int:
        return len(self.joint_names)

    def compute_skin_matrices(
        self,
        pos: np.ndarray,
        rot: np.ndarray,
        scale: np.ndarray,
    ) -> np.ndarray:
        """Compute final (J, 4, 4) skinning matrices from local joint TRS."""
        j_count = self.joint_count
        global_mats = np.empty((j_count, 4, 4), dtype=np.float32)

        for j in range(j_count):
            local_m = _trs_to_mat4(pos[j], rot[j], scale[j])
            parent = int(self.parent_indices[j])
            if parent >= 0:
                global_mats[j] = global_mats[parent] @ local_m
            else:
                global_mats[j] = local_m

        return global_mats @ self.inverse_bind_matrices


@dataclass(slots=True)
class AnimationChannel3D:
    """Keyframe track for a single joint property ('translation', 'rotation', 'scale')."""
    joint_index: int
    path: str                           # 'translation' | 'rotation' | 'scale'
    timestamps: np.ndarray              # float32 shape (K,)
    values: np.ndarray                  # float32 shape (K, 3) or (K, 4)
    interpolation: str = 'LINEAR'       # 'LINEAR' | 'STEP'
    joint_name: str = ''

    def sample(self, time: float) -> np.ndarray:
        ts = self.timestamps
        vals = self.values
        if len(ts) == 1 or time <= float(ts[0]):
            return vals[0]
        if time >= float(ts[-1]):
            return vals[-1]

        idx = int(np.searchsorted(ts, time, side='right')) - 1
        idx = max(0, min(idx, len(ts) - 2))
        if self.interpolation == 'STEP':
            return vals[idx]

        t0 = float(ts[idx])
        t1 = float(ts[idx + 1])
        dt = t1 - t0
        alpha = (time - t0) / dt if dt > 1e-8 else 0.0

        if self.path == 'rotation':
            return _quat_slerp(vals[idx], vals[idx + 1], alpha)
        return (vals[idx] * (1.0 - alpha) + vals[idx + 1] * alpha).astype(np.float32)


@dataclass(slots=True)
class AnimationClip3D:
    """Named skeletal animation clip (e.g. 'idle', 'walk', 'run', 'death')."""
    name: str
    duration: float
    channels: list[AnimationChannel3D] = field(default_factory=list)
    loop_count: int = 0             # 0 = бесконечно, 1 = один раз, N = N повторов
    on_complete: str = 'last'       # 'last' | 'first' | '<next_clip_name>'


    def evaluate_skin_matrices(self, skeleton: Skeleton3D, time: float, loop: bool = True) -> np.ndarray:
        if self.duration > 1e-8:
            t = (time % self.duration) if loop else min(max(time, 0.0), self.duration)
        else:
            t = 0.0

        pos = skeleton.rest_pos.copy()
        rot = skeleton.rest_rot.copy()
        scale = skeleton.rest_scale.copy()
        name_to_idx = {name: idx for idx, name in enumerate(skeleton.joint_names)}

        for ch in self.channels:
            j = name_to_idx.get(ch.joint_name, -1) if ch.joint_name else ch.joint_index
            if j < 0 or j >= skeleton.joint_count:
                continue
            sample = ch.sample(t)
            if ch.path == 'translation':
                pos[j] = sample
            elif ch.path == 'rotation':
                rot[j] = sample
            elif ch.path == 'scale':
                scale[j] = sample

        return skeleton.compute_skin_matrices(pos, rot, scale)

    def apply_to_model(self, source_model, target_model, time: float, loop: bool = True) -> None:
        """Deform `target_model` vertices in-place from `source_model` using skeletal skinning."""
        skeleton = source_model.skeleton
        if skeleton is None:
            return

        skin_mats = self.evaluate_skin_matrices(skeleton, time, loop=loop)  # (J, 4, 4)

        for src_part, dst_part in zip(source_model.iter_parts(), target_model.iter_parts()):
            src_m = src_part.mesh
            dst_m = dst_part.mesh
            if src_m is None or dst_m is None:
                continue
            if not (src_m.format.has_skin or 'skin' in src_m.format.code):
                continue

            src_v = src_m.vertices.reshape(-1, 16)
            dst_v = dst_m.vertices.reshape(-1, 16)

            pos = src_v[:, 0:3]
            norm = src_v[:, 3:6]
            joints = src_v[:, 8:12].astype(np.int32)
            weights = src_v[:, 12:16]

            # Взвешенная сумма матриц 4 костей для каждой вершины: (V, 4, 4)
            m0 = skin_mats[joints[:, 0]] * weights[:, 0:1, None]
            m1 = skin_mats[joints[:, 1]] * weights[:, 1:2, None]
            m2 = skin_mats[joints[:, 2]] * weights[:, 2:3, None]
            m3 = skin_mats[joints[:, 3]] * weights[:, 3:4, None]
            blended = m0 + m1 + m2 + m3

            # Трансформация позиций (однородные координаты) и нормалей
            pos_h = np.concatenate([pos, np.ones((len(pos), 1), dtype=np.float32)], axis=1)
            new_pos = np.einsum('vij,vj->vi', blended, pos_h)[:, :3]
            new_norm = np.einsum('vij,vj->vi', blended[:, :3, :3], norm)
            n_len = np.linalg.norm(new_norm, axis=1, keepdims=True)
            new_norm = np.where(n_len > 1e-8, new_norm / n_len, norm)

            dst_v[:, 0:3] = new_pos
            dst_v[:, 3:6] = new_norm

class ModelAnimator:
    def __init__(self, source_model, posed_model=None) -> None:
        self.source = source_model
        self.posed = posed_model if posed_model is not None else source_model.clone(deep_mesh=True)
        self.clip_names: list[str] = list(source_model.animations.keys())
        self.current_clip: str | None = None
        self.time: float = 0.0
        self.loops_done: int = 0
        self.finished: bool = False
        self.paused: bool = False
        self._loop_count: int = 0
        self._on_complete: str | Callable[[], None] = 'last'

    def play(
        self,
        name: str,
        *,
        loop: bool | None = None,
        loop_count: int | None = None,
        on_complete: str | Callable[[], None] | None = None,
        restart: bool = True,
    ) -> bool:
        clip = self.source.animations.get(name)
        if clip is None:
            return False
        if not restart and self.current_clip == name and not self.finished:
            return True

        self.current_clip = name
        self.time = 0.0
        self.loops_done = 0
        self.finished = False
        self.paused = False

        if loop_count is not None:
            self._loop_count = int(loop_count)
        elif loop is not None:
            self._loop_count = 0 if loop else 1
        else:
            self._loop_count = getattr(clip, 'loop_count', 0)

        self._on_complete = (
            on_complete if on_complete is not None else getattr(clip, 'on_complete', 'last')
        )
        clip.apply_to_model(self.source, self.posed, 0.0, loop=False)
        return True

    def update(self, dt: float) -> bool:
        if self.paused or self.finished or not self.current_clip:
            return False

        clip = self.source.animations.get(self.current_clip)
        if clip is None:
            return False

        dur = float(clip.duration)
        if dur <= 1e-8:
            clip.apply_to_model(self.source, self.posed, 0.0, loop=False)
            self.finished = True
            self._fire_complete()
            return True

        self.time += dt
        if self.time < dur:
            clip.apply_to_model(self.source, self.posed, self.time, loop=False)
            return True

        self.loops_done += int(self.time // dur)
        if self._loop_count == 0 or self.loops_done < self._loop_count:
            self.time %= dur
            clip.apply_to_model(self.source, self.posed, self.time, loop=False)
            return True

        self.finished = True
        if callable(self._on_complete):
            self.time = dur
            clip.apply_to_model(self.source, self.posed, dur, loop=False)
            self._on_complete()
        elif self._on_complete == 'first':
            self.time = 0.0
            clip.apply_to_model(self.source, self.posed, 0.0, loop=False)
        elif self._on_complete in self.source.animations:
            self.play(self._on_complete)
        else:
            self.time = dur
            clip.apply_to_model(self.source, self.posed, dur, loop=False)
        return True

    def _fire_complete(self) -> None:
        if callable(self._on_complete):
            self._on_complete()
        elif self._on_complete in self.source.animations:
            self.play(self._on_complete)
