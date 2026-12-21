from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
from typing import Any, Callable


def extract_layered_boxes(
    points: np.ndarray,
    *,
    slices: int = 12,
    tolerance: float = 0.08,
    clamp_arm_span: bool = False,
) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    """Slice a (N, 3) vertex cloud along Y and merge adjacent layers whose XZ profile delta is within tolerance."""
    if points is None or len(points) == 0:
        return []

    pts = np.asarray(points, dtype=np.float32)
    min_v = pts.min(axis=0)
    max_v = pts.max(axis=0)
    total_h = float(max_v[1] - min_v[1])
    if total_h < 1e-4:
        sz = np.maximum(max_v - min_v, 0.05)
        ctr = 0.5 * (min_v + max_v)
        return [((float(sz[0]), float(sz[1]), float(sz[2])), (float(ctr[0]), float(ctr[1]), float(ctr[2])))]

    num_slices = max(2, int(slices))
    step_y = total_h / num_slices
    raw_layers: list[tuple[float, float, float, float, float, float]] = []

    for i in range(num_slices):
        y0 = float(min_v[1]) + i * step_y
        y1 = float(max_v[1]) if i == num_slices - 1 else (y0 + step_y)
        mask = (pts[:, 1] >= y0 - 1e-5) & (pts[:, 1] <= y1 + 1e-5)
        sub = points[mask]
        if len(sub) == 0:
            if raw_layers:
                prev = raw_layers[-1]
                raw_layers.append((prev[0], y0, prev[2], prev[3], y1, prev[5]))
            continue

        lx0, lz0 = float(sub[:, 0].min()), float(sub[:, 2].min())
        lx1, lz1 = float(sub[:, 0].max()), float(sub[:, 2].max())

        if clamp_arm_span:
            w = lx1 - lx0
            d = max(0.05, lz1 - lz0)
            max_w = max(d * 1.45, total_h * 0.34)
            if w > max_w:
                cx = 0.5 * (lx0 + lx1)
                lx0, lx1 = cx - max_w * 0.5, cx + max_w * 0.5

        raw_layers.append((lx0, y0, lz0, lx1, y1, lz1))

    if not raw_layers:
        return []

    max_dim = max(float(max_v[0] - min_v[0]), total_h, float(max_v[2] - min_v[2]), 0.1)
    eps = max(1e-4, float(tolerance)) * max_dim

    merged: list[list[float]] = [list(raw_layers[0])]
    for lx0, y0, lz0, lx1, y1, lz1 in raw_layers[1:]:
        cur = merged[-1]
        cur_w, cur_d = cur[3] - cur[0], cur[5] - cur[2]
        new_w, new_d = lx1 - lx0, lz1 - lz0
        cur_cx, cur_cz = 0.5 * (cur[0] + cur[3]), 0.5 * (cur[2] + cur[5])
        new_cx, new_cz = 0.5 * (lx0 + lx1), 0.5 * (lz0 + lz1)

        if (
            abs(new_w - cur_w) <= eps
            and abs(new_d - cur_d) <= eps
            and abs(new_cx - cur_cx) <= eps
            and abs(new_cz - cur_cz) <= eps
        ):
            cur[0] = min(cur[0], lx0)
            cur[1] = min(cur[1], y0)
            cur[2] = min(cur[2], lz0)
            cur[3] = max(cur[3], lx1)
            cur[4] = max(cur[4], y1)
            cur[5] = max(cur[5], lz1)
        else:
            merged.append([lx0, y0, lz0, lx1, y1, lz1])

    result: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    for x0, y0, z0, x1, y1, z1 in merged:
        sx = max(0.04, x1 - x0)
        sy = max(0.04, y1 - y0)
        sz = max(0.04, z1 - z0)
        cx = 0.5 * (x0 + x1)
        cy = 0.5 * (y0 + y1)
        cz = 0.5 * (z0 + z1)
        result.append(((sx, sy, sz), (cx, cy, cz)))
    return result


def compute_model_profile_boxes(
    model: Any,
    *,
    clip_name: str | None = None,
    slices: int = 12,
    tolerance: float = 0.08,
    samples: int = 5,
    clamp_arm_span: bool = False,
) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    """Compute (and cache on `model`) layered (size_xyz, center_xyz) boxes for static or skeletal clips."""
    cache = getattr(model, '_profile_cache', None)
    if cache is None:
        cache = {}
        try:
            model._profile_cache = cache
        except AttributeError:
            pass

    cache_key = (clip_name, int(slices), round(float(tolerance), 4), int(samples), bool(clamp_arm_span))
    if cache_key in cache:
        return cache[cache_key]

    skel = getattr(model, 'skeleton', None)
    anims = getattr(model, 'animations', None) or {}
    clip = anims.get(clip_name) if clip_name else None

    all_points: list[np.ndarray] = []

    if skel is not None and clip is not None:
        n_samples = max(1, int(samples)) if clip.duration > 1e-6 else 1
        times = np.linspace(0.0, float(clip.duration), n_samples)
        for t in times:
            skin_mats = clip.evaluate_skin_matrices(skel, float(t), loop=False)
            for part in model.iter_parts():
                mesh = part.mesh
                if mesh is None or mesh.vertices is None:
                    continue
                stride = getattr(mesh.format, 'stride_floats', 16)
                verts = mesh.vertices.reshape(-1, stride) if mesh.vertices.ndim == 1 else mesh.vertices
                if getattr(mesh.format, 'has_skin', False) and verts.shape[1] >= 16:
                    joints = verts[:, 8:12].astype(np.int32)
                    weights = verts[:, 12:16]
                    blended = (
                        weights[:, 0, None, None] * skin_mats[joints[:, 0]]
                        + weights[:, 1, None, None] * skin_mats[joints[:, 1]]
                        + weights[:, 2, None, None] * skin_mats[joints[:, 2]]
                        + weights[:, 3, None, None] * skin_mats[joints[:, 3]]
                    )
                    pos_h = np.concatenate(
                        [verts[:, 0:3], np.ones((len(verts), 1), dtype=np.float32)],
                        axis=1,
                    )
                    deformed = np.einsum('vij,vj->vi', blended, pos_h)[:, 0:3]
                    all_points.append(deformed)
                else:
                    all_points.append(verts[:, 0:3])
    else:
        for part in model.iter_parts():
            mesh = part.mesh
            if mesh is None or mesh.vertices is None:
                continue
            stride = getattr(mesh.format, 'stride_floats', 8)
            verts = mesh.vertices.reshape(-1, stride) if mesh.vertices.ndim == 1 else mesh.vertices
            all_points.append(verts[:, 0:3])

    pts = np.concatenate(all_points, axis=0) if all_points else np.empty((0, 3), dtype=np.float32)
    boxes = extract_layered_boxes(
        pts,
        slices=slices,
        tolerance=tolerance,
        clamp_arm_span=clamp_arm_span,
    )
    cache[cache_key] = boxes
    return boxes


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

def _apply_skin_matrices_to_model(
    source_model,
    posed_model,
    skin_mats: np.ndarray,
) -> None:
    """Деформирует вершины и нормали `posed_model` на CPU по готовым матрицам скиннинга."""
    for src_part, dst_part in zip(source_model.iter_parts(), posed_model.iter_parts()):
        src_mesh = src_part.mesh
        dst_mesh = dst_part.mesh
        if src_mesh is None or dst_mesh is None or not src_mesh.format.has_skin:
            continue

        # Вычисляем количество float на вершину (для скиннинга стандартно 16: pos3+norm3+uv2+joints4+weights4)
        stride = getattr(src_mesh.format, 'stride_floats', 16)
        src_v = src_mesh.vertices.reshape(-1, stride) if src_mesh.vertices.ndim == 1 else src_mesh.vertices
        dst_v = dst_mesh.vertices.reshape(-1, stride) if dst_mesh.vertices.ndim == 1 else dst_mesh.vertices

        joints = src_v[:, 8:12].astype(np.int32)
        weights = src_v[:, 12:16]

        m0 = skin_mats[joints[:, 0]]
        m1 = skin_mats[joints[:, 1]]
        m2 = skin_mats[joints[:, 2]]
        m3 = skin_mats[joints[:, 3]]

        blended = (
            weights[:, 0, None, None] * m0
            + weights[:, 1, None, None] * m1
            + weights[:, 2, None, None] * m2
            + weights[:, 3, None, None] * m3
        )

        pos_h = np.concatenate(
            [src_v[:, 0:3], np.ones((len(src_v), 1), dtype=np.float32)],
            axis=1,
        )
        dst_v[:, 0:3] = np.einsum('vij,vj->vi', blended, pos_h)[:, 0:3]

        norm_transformed = np.einsum('vij,vj->vi', blended[:, 0:3, 0:3], src_v[:, 3:6])
        n_len = np.linalg.norm(norm_transformed, axis=1, keepdims=True)
        dst_v[:, 3:6] = np.where(n_len > 1e-8, norm_transformed / n_len, src_v[:, 3:6])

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
    name: str
    duration: float
    channels: list[AnimationChannel3D] = field(default_factory=list)
    loop_count: int = 0
    on_complete: str = 'last'

    def sample_pose(
        self,
        skeleton: Skeleton3D,
        time: float,
        loop: bool = True,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Вычисляет локальные (pos, rot, scale) для всех костей в момент времени `time`."""
        t = float(time)
        if self.duration > 1e-8:
            if loop:
                t = t % self.duration
            else:
                t = max(0.0, min(t, self.duration))
        else:
            t = 0.0

        pos = skeleton.rest_pos.copy()
        rot = skeleton.rest_rot.copy()
        scale = skeleton.rest_scale.copy()

        for ch in self.channels:
            j = ch.joint_index
            if j < 0 or j >= skeleton.joint_count:
                continue
            val = ch.sample(t)
            if ch.path == 'translation':
                pos[j] = val
            elif ch.path == 'rotation':
                rot[j] = val
            elif ch.path == 'scale':
                scale[j] = val

        return pos, rot, scale

    def evaluate_skin_matrices(
        self,
        skeleton: Skeleton3D,
        time: float,
        loop: bool = True,
    ) -> np.ndarray:
        """Возвращает матрицы скиннинга (J, 4, 4) для всех костей в момент времени `time`."""
        pos, rot, scale = self.sample_pose(skeleton, time, loop=loop)
        return skeleton.compute_skin_matrices(pos, rot, scale)

    def apply_to_model(
        self,
        source_model,
        posed_model,
        time: float,
        loop: bool = True,
    ) -> None:
        """Применяет позу клипа к `posed_model` на основе исходной геометрии `source_model` (CPU-скиннинг)."""
        src_skel = source_model.skeleton
        if src_skel is None:
            return
        skin_mats = self.evaluate_skin_matrices(src_skel, time, loop=loop)
        _apply_skin_matrices_to_model(source_model, posed_model, skin_mats)


MAX_SKIN_BONES = 64

class ModelAnimator:
    """Playback controller for skeletal 3D models with crossfade blending, GPU/CPU skinning, loop_count & on_complete."""

    def __init__(
        self,
        source_model,
        posed_model=None,
        *,
        gpu_skinning: bool = True,
        max_bones: int = MAX_SKIN_BONES,
        default_blend: float = 0.15,
    ) -> None:
        self.source = source_model
        self.gpu_skinning = bool(gpu_skinning and source_model.skeleton is not None)
        self.max_bones = max(1, int(max_bones))
        self.default_blend: float = max(0.0, float(default_blend))

        if self.gpu_skinning:
            self.posed = posed_model if posed_model is not None else source_model
        else:
            self.posed = posed_model if posed_model is not None else source_model.clone(deep_mesh=True)

        self.clip_names: list[str] = list(source_model.animations.keys())
        self.current_clip: str | None = None
        self.time: float = 0.0
        self.speed: float = 1.0
        self.loops_done: int = 0
        self.finished: bool = False
        self.paused: bool = False
        self._loop_count: int = 0
        self._on_complete: str | Callable[[], None] = 'last'

        # Состояние плавного смешивания (crossfade)
        self._last_pose: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
        self._blend_from: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
        self._blend_elapsed: float = 0.0
        self._blend_duration: float = 0.0

        self.skin_matrices: np.ndarray = np.broadcast_to(
            np.eye(4, dtype=np.float32), (self.max_bones, 4, 4)
        ).copy()

    def _evaluate_blended_matrices(self, clip: AnimationClip3D, t: float) -> np.ndarray:
        skel = self.source.skeleton
        pos, rot, scale = clip.sample_pose(skel, t, loop=False)

        if self._blend_from is not None and self._blend_duration > 1e-6:
            alpha = min(1.0, self._blend_elapsed / self._blend_duration)
            prev_pos, prev_rot, prev_scale = self._blend_from
            pos = prev_pos * (1.0 - alpha) + pos * alpha
            scale = prev_scale * (1.0 - alpha) + scale * alpha
            for j in range(skel.joint_count):
                rot[j] = _quat_slerp(prev_rot[j], rot[j], alpha)

            if alpha >= 1.0:
                self._blend_from = None

        self._last_pose = (pos, rot, scale)
        return skel.compute_skin_matrices(pos, rot, scale)

    def _apply_pose(self, clip: AnimationClip3D, t: float) -> None:
        if self.source.skeleton is None:
            return
        mats = self._evaluate_blended_matrices(clip, t)
        if self.gpu_skinning:
            count = min(len(mats), self.max_bones)
            self.skin_matrices[:count] = mats[:count].transpose(0, 2, 1)
            if count < self.max_bones:
                self.skin_matrices[count:] = np.eye(4, dtype=np.float32)
        else:
            _apply_skin_matrices_to_model(self.source, self.posed, mats)

    def get_bone_uniforms(self) -> list[list[float]]:
        return self.skin_matrices.reshape(self.max_bones, 16).tolist()

    def play(
        self,
        name: str,
        *,
        loop: bool | None = None,
        loop_count: int | None = None,
        on_complete: str | Callable[[], None] | None = None,
        blend_duration: float | None = None,
        restart: bool = True,
    ) -> bool:
        key = name.strip().lower()
        clip = self.source.animations.get(key) or self.source.animations.get(name)
        if clip is None:
            return False
        if not restart and self.current_clip == clip.name and not self.finished:
            return True

        dur_blend = self.default_blend if blend_duration is None else max(0.0, float(blend_duration))
        if self._last_pose is not None and dur_blend > 1e-6 and self.current_clip is not None:
            p_pos, p_rot, p_scale = self._last_pose
            self._blend_from = (p_pos.copy(), p_rot.copy(), p_scale.copy())
            self._blend_elapsed = 0.0
            self._blend_duration = dur_blend
        else:
            self._blend_from = None
            self._blend_elapsed = 0.0
            self._blend_duration = 0.0

        self.current_clip = clip.name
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
        self._apply_pose(clip, 0.0)
        return True

    def update(self, dt: float) -> bool:
        """Advance animation by `dt` seconds. Returns True if pose changed."""
        if self.paused or not self.current_clip:
            return False

        if self.finished and self._blend_from is None:
            return False

        clip = self.source.animations.get(self.current_clip)
        if clip is None:
            return False

        if self._blend_from is not None:
            self._blend_elapsed += dt

        if self.finished:
            self._apply_pose(clip, self.time)
            return True

        dur = float(clip.duration)
        if dur <= 1e-8:
            self._apply_pose(clip, 0.0)
            self.finished = True
            self._fire_complete()
            return True

        self.time += dt * self.speed
        if self.time < dur:
            self._apply_pose(clip, self.time)
            return True

        self.loops_done += int(self.time // dur)
        if self._loop_count == 0 or self.loops_done < self._loop_count:
            self.time %= dur
            self._apply_pose(clip, self.time)
            return True

        self.finished = True
        if callable(self._on_complete):
            self.time = dur
            self._apply_pose(clip, dur)
            self._on_complete()
        elif self._on_complete == 'first':
            self.time = 0.0
            self._apply_pose(clip, 0.0)
        elif self._on_complete in self.source.animations:
            self.play(self._on_complete)
        else:
            self.time = dur
            self._apply_pose(clip, dur)
        return True

    def _fire_complete(self) -> None:
        if callable(self._on_complete):
            self._on_complete()
        elif self._on_complete in self.source.animations:
            self.play(self._on_complete)

    def build_clip_profile_boxes(
        self,
        clip_name: str | None = None,
        *,
        slices: int = 12,
        tolerance: float = 0.08,
        samples: int = 5,
        clamp_arm_span: bool = False,
    ) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
        return compute_model_profile_boxes(
            self.source,
            clip_name=clip_name,
            slices=slices,
            tolerance=tolerance,
            samples=samples,
            clamp_arm_span=clamp_arm_span,
        )



__all__ = [
    'Skeleton3D',
    'AnimationChannel3D',
    'AnimationClip3D',
    'ModelAnimator',
    'MAX_SKIN_BONES',
    'extract_layered_boxes',
    'compute_model_profile_boxes'
]