from __future__ import annotations

from dataclasses import dataclass, field
import json
import struct
from typing import Any

import numpy as np


_GLB_MAGIC = 0x46546C67        # b'glTF'
_CHUNK_JSON = 0x4E4F534A       # b'JSON'
_CHUNK_BIN = 0x004E4942        # b'BIN\x00'

_COMPONENT_DTYPES: dict[int, Any] = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}

_TYPE_COUNTS: dict[str, int] = {
    'SCALAR': 1,
    'VEC2': 2,
    'VEC3': 3,
    'VEC4': 4,
    'MAT2': 4,
    'MAT3': 9,
    'MAT4': 16,
}


@dataclass(slots=True)
class GlbMaterialData:
    name: str = 'default'
    base_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    texture_bytes: bytes | None = None
    texture_mime: str | None = None
    texture_name: str | None = None
    double_sided: bool = False


@dataclass(slots=True)
class GlbSubMesh:
    name: str = 'part'
    material: GlbMaterialData = field(default_factory=GlbMaterialData)
    vertices: np.ndarray | None = None   # float32 flat array (stride 8 or 16)
    indices: np.ndarray | None = None    # uint16 flat array
    has_skin: bool = False


@dataclass(slots=True)
class GlbChannelData:
    joint_index: int
    path: str                            # 'translation' | 'rotation' | 'scale'
    timestamps: np.ndarray               # float32 (K,)
    values: np.ndarray                   # float32 (K, 3) or (K, 4)
    interpolation: str = 'LINEAR'
    joint_name: str = ''

@dataclass(slots=True)
class GlbClipData:
    name: str
    duration: float
    channels: list[GlbChannelData] = field(default_factory=list)


@dataclass(slots=True)
class ParsedGlbModel:
    name: str = 'Model'
    submeshes: list[GlbSubMesh] = field(default_factory=list)
    joint_names: list[str] = field(default_factory=list)
    parent_indices: np.ndarray | None = None
    inverse_bind_matrices: np.ndarray | None = None
    rest_pos: np.ndarray | None = None
    rest_rot: np.ndarray | None = None
    rest_scale: np.ndarray | None = None
    clips: dict[str, GlbClipData] = field(default_factory=dict)


class GlbParser:
    """Stateless binary glTF 2.0 (.glb) parser using standard library + numpy."""

    @classmethod
    def parse_bytes(
        cls,
        data: bytes | bytearray | memoryview,
        file_label: str = 'Memory Stream',
        flip_v: bool = True,
    ) -> ParsedGlbModel:
        mv = memoryview(data)
        if len(mv) < 12:
            raise ValueError(f'Invalid GLB header in {file_label}: file too short.')

        magic, version, total_len = struct.unpack_from('<III', mv, 0)
        if magic != _GLB_MAGIC:
            raise ValueError(f'Invalid GLB magic in {file_label}: {magic:#x}')
        if version != 2:
            raise ValueError(f'Unsupported glTF version {version} in {file_label} (expected 2).')

        offset = 12
        gltf: dict[str, Any] | None = None
        bin_chunk: memoryview = memoryview(b'')

        while offset + 8 <= min(len(mv), total_len):
            chunk_len, chunk_type = struct.unpack_from('<II', mv, offset)
            offset += 8
            chunk_data = mv[offset:offset + chunk_len]
            offset += chunk_len

            if chunk_type == _CHUNK_JSON:
                gltf = json.loads(bytes(chunk_data).decode('utf-8'))
            elif chunk_type == _CHUNK_BIN:
                bin_chunk = chunk_data

        if gltf is None:
            raise ValueError(f'Missing JSON chunk in {file_label}.')

        return cls._parse_gltf_dict(gltf, bin_chunk, flip_v=flip_v)

    @staticmethod
    def _read_accessor(
        gltf: dict[str, Any],
        bin_chunk: memoryview,
        accessor_idx: int,
    ) -> np.ndarray:
        acc = gltf['accessors'][accessor_idx]
        comp_type = int(acc['componentType'])
        dtype = np.dtype(_COMPONENT_DTYPES[comp_type])
        count = int(acc['count'])
        num_comps = _TYPE_COUNTS[acc['type']]
        acc_offset = int(acc.get('byteOffset', 0))

        bv_idx = acc.get('bufferView')
        if bv_idx is None:
            shape = (count,) if num_comps == 1 else (count, num_comps)
            return np.zeros(shape, dtype=dtype)

        bv = gltf['bufferViews'][int(bv_idx)]
        bv_offset = int(bv.get('byteOffset', 0))
        byte_stride = bv.get('byteStride')
        elem_size = dtype.itemsize * num_comps
        start = bv_offset + acc_offset

        if byte_stride is None or int(byte_stride) == elem_size:
            raw = np.frombuffer(bin_chunk, dtype=dtype, count=count * num_comps, offset=start)
            arr = raw.copy()
        else:
            stride = int(byte_stride)
            arr = np.empty(count * num_comps, dtype=dtype)
            for i in range(count):
                pos = start + i * stride
                arr[i * num_comps:(i + 1) * num_comps] = np.frombuffer(
                    bin_chunk, dtype=dtype, count=num_comps, offset=pos
                )

        if num_comps == 1:
            return arr
        return arr.reshape((count, num_comps))

    @classmethod
    def _parse_gltf_dict(
        cls,
        gltf: dict[str, Any],
        bin_chunk: memoryview,
        *,
        flip_v: bool = True,
    ) -> ParsedGlbModel:
        nodes = gltf.get('nodes', [])
        meshes = gltf.get('meshes', [])
        skins = gltf.get('skins', [])
        materials_raw = gltf.get('materials', [])
        textures_raw = gltf.get('textures', [])
        images_raw = gltf.get('images', [])

        # 1. Parse materials & embedded images
        parsed_materials: list[GlbMaterialData] = []
        for idx, mat in enumerate(materials_raw):
            pbr = mat.get('pbrMetallicRoughness', {})
            base_col = pbr.get('baseColorFactor', [1.0, 1.0, 1.0, 1.0])
            color_tuple = (
                float(base_col[0]),
                float(base_col[1]),
                float(base_col[2]),
                float(base_col[3]) if len(base_col) > 3 else 1.0,
            )

            tex_bytes: bytes | None = None
            tex_mime: str | None = None
            tex_name: str | None = None
            base_tex_info = pbr.get('baseColorTexture')
            if isinstance(base_tex_info, dict) and 'index' in base_tex_info:
                tex_def = textures_raw[int(base_tex_info['index'])]
                img_idx = tex_def.get('source')
                if img_idx is not None:
                    img_def = images_raw[int(img_idx)]
                    tex_name = img_def.get('name') or img_def.get('uri') or f'glb_tex_{img_idx}'
                    tex_mime = img_def.get('mimeType', 'image/png')
                    if 'bufferView' in img_def:
                        bv = gltf['bufferViews'][int(img_def['bufferView'])]
                        off = int(bv.get('byteOffset', 0))
                        length = int(bv['byteLength'])
                        tex_bytes = bytes(bin_chunk[off:off + length])

            parsed_materials.append(
                GlbMaterialData(
                    name=mat.get('name') or f'material_{idx}',
                    base_color=color_tuple,
                    texture_bytes=tex_bytes,
                    texture_mime=tex_mime,
                    texture_name=tex_name,
                    double_sided=bool(mat.get('doubleSided', False)),
                )
            )

        # 2. Parse primary skeleton (skin 0) if present
        joint_names: list[str] = []
        parent_indices: np.ndarray | None = None
        ibm: np.ndarray | None = None
        rest_pos: np.ndarray | None = None
        rest_rot: np.ndarray | None = None
        rest_scale: np.ndarray | None = None
        node_to_joint: dict[int, int] = {}

        if skins:
            skin = skins[0]
            joint_nodes = [int(n) for n in skin.get('joints', [])]
            j_count = len(joint_nodes)
            node_to_joint = {node_idx: j_idx for j_idx, node_idx in enumerate(joint_nodes)}

            parent_map: dict[int, int] = {}
            for p_idx, node in enumerate(nodes):
                for child_idx in node.get('children', []):
                    parent_map[int(child_idx)] = p_idx

            parent_indices = np.full(j_count, -1, dtype=np.int32)
            rest_pos = np.zeros((j_count, 3), dtype=np.float32)
            rest_rot = np.zeros((j_count, 4), dtype=np.float32)
            rest_rot[:, 3] = 1.0
            rest_scale = np.ones((j_count, 3), dtype=np.float32)

            for j_idx, node_idx in enumerate(joint_nodes):
                node = nodes[node_idx]
                joint_names.append(node.get('name') or f'joint_{j_idx}')
                p_node = parent_map.get(node_idx)
                if p_node is not None and p_node in node_to_joint:
                    parent_indices[j_idx] = node_to_joint[p_node]

                if 'translation' in node:
                    rest_pos[j_idx] = np.asarray(node['translation'], dtype=np.float32)
                if 'rotation' in node:
                    rest_rot[j_idx] = np.asarray(node['rotation'], dtype=np.float32)
                if 'scale' in node:
                    rest_scale[j_idx] = np.asarray(node['scale'], dtype=np.float32)

            if 'ibm' in skin or 'inverseBindMatrices' in skin:
                ibm_acc = int(skin['inverseBindMatrices'])
                raw_ibm = cls._read_accessor(gltf, bin_chunk, ibm_acc).astype(np.float32)
                # glTF stores MAT4 in column-major order -> transpose each 4x4 to row-major
                ibm = raw_ibm.reshape((j_count, 4, 4)).transpose(0, 2, 1).copy()
            else:
                ibm = np.broadcast_to(np.eye(4, dtype=np.float32), (j_count, 4, 4)).copy()

        # 3. Parse animation clips
        clips: dict[str, GlbClipData] = {}
        for anim_idx, anim in enumerate(gltf.get('animations', [])):
            clip_name = anim.get('name') or f'anim_{anim_idx}'
            samplers = anim.get('samplers', [])
            channels: list[GlbChannelData] = []
            max_time = 0.0

            for ch in anim.get('channels', []):
                target = ch.get('target', {})
                node_idx = target.get('node')
                path = target.get('path')
                if node_idx is None or path not in ('translation', 'rotation', 'scale'):
                    continue
                node_idx_int = int(node_idx)
                j_name = nodes[node_idx_int].get('name', '') if 0 <= node_idx_int < len(nodes) else ''
                j_idx = node_to_joint.get(node_idx_int, -1)
                if j_idx < 0 and not j_name:
                    continue

                sampler = samplers[int(ch['sampler'])]
                ts = cls._read_accessor(gltf, bin_chunk, int(sampler['input'])).astype(np.float32).ravel()
                vals = cls._read_accessor(gltf, bin_chunk, int(sampler['output'])).astype(np.float32)
                if len(ts) > 0:
                    max_time = max(max_time, float(ts[-1]))

                channels.append(
                    GlbChannelData(
                        joint_index=j_idx,
                        path=path,
                        timestamps=ts,
                        values=vals,
                        interpolation=sampler.get('interpolation', 'LINEAR'),
                        joint_name=j_name,
                    )
                )

            clips[clip_name] = GlbClipData(name=clip_name, duration=max_time, channels=channels)

        # 4. Parse mesh primitives
        submeshes: list[GlbSubMesh] = []
        for m_idx, mesh_def in enumerate(meshes):
            mesh_name = mesh_def.get('name') or f'mesh_{m_idx}'
            for p_idx, prim in enumerate(mesh_def.get('primitives', [])):
                attrs = prim.get('attributes', {})
                if 'POSITION' not in attrs:
                    continue

                pos = cls._read_accessor(gltf, bin_chunk, int(attrs['POSITION'])).astype(np.float32)
                v_count = pos.shape[0]

                if 'NORMAL' in attrs:
                    norm = cls._read_accessor(gltf, bin_chunk, int(attrs['NORMAL'])).astype(np.float32)
                else:
                    norm = np.zeros((v_count, 3), dtype=np.float32)
                    norm[:, 1] = 1.0

                if 'TEXCOORD_0' in attrs:
                    uv = cls._read_accessor(gltf, bin_chunk, int(attrs['TEXCOORD_0'])).astype(np.float32)
                    if flip_v:
                        uv = uv.copy()
                        uv[:, 1] = 1.0 - uv[:, 1]
                else:
                    uv = np.zeros((v_count, 2), dtype=np.float32)

                has_skin = bool(skins) and ('JOINTS_0' in attrs) and ('WEIGHTS_0' in attrs)
                if has_skin:
                    joints = cls._read_accessor(gltf, bin_chunk, int(attrs['JOINTS_0'])).astype(np.float32)
                    weights = cls._read_accessor(gltf, bin_chunk, int(attrs['WEIGHTS_0'])).astype(np.float32)
                    w_sum = np.sum(weights, axis=1, keepdims=True)
                    weights = np.where(w_sum > 1e-8, weights / w_sum, weights)
                    packed = np.hstack([pos, norm, uv, joints, weights]).astype(np.float32).ravel()
                else:
                    packed = np.hstack([pos, norm, uv]).astype(np.float32).ravel()

                if 'indices' in prim:
                    raw_idx = cls._read_accessor(gltf, bin_chunk, int(prim['indices'])).ravel()
                    indices = raw_idx.astype(np.uint16)
                else:
                    indices = np.arange(v_count, dtype=np.uint16)

                mat_idx = prim.get('material')
                mat_data = (
                    parsed_materials[int(mat_idx)]
                    if (mat_idx is not None and 0 <= int(mat_idx) < len(parsed_materials))
                    else GlbMaterialData()
                )

                submeshes.append(
                    GlbSubMesh(
                        name=f'{mesh_name}_{p_idx}',
                        material=mat_data,
                        vertices=packed,
                        indices=indices,
                        has_skin=has_skin,
                    )
                )

        model_name = meshes[0].get('name', 'Model') if meshes else 'Model'
        return ParsedGlbModel(
            name=model_name,
            submeshes=submeshes,
            joint_names=joint_names,
            parent_indices=parent_indices,
            inverse_bind_matrices=ibm,
            rest_pos=rest_pos,
            rest_rot=rest_rot,
            rest_scale=rest_scale,
            clips=clips,
        )
