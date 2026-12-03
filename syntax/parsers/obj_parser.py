from __future__ import annotations

import math
from dataclasses import dataclass, field


DEFAULT_VERTEX_FORMAT: list[tuple[bytes, int, str]] = [
    (b'vPosition', 3, 'float'),
    (b'vNormal', 3, 'float'),
    (b'vTexCoords0', 2, 'float'),
]


@dataclass
class ObjMaterialData:
    """Данные материала из .mtl файла."""
    name: str = 'default'
    diffuse_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    diffuse_map: str | None = None


@dataclass
class ObjSubMesh:
    """Готовый к передаче в Kivy Mesh фрагмент модели для одного материала."""
    material_name: str
    material: ObjMaterialData
    vertices: list[float] = field(default_factory=list)
    indices: list[int] = field(default_factory=list)
    fmt: list[tuple[bytes, int, str]] = field(
        default_factory=lambda: list(DEFAULT_VERTEX_FORMAT)
    )


@dataclass
class ParsedObjModel:
    """Результат разбора .obj (и опционально .mtl)."""
    name: str = 'Model'
    mtl_lib: str | None = None
    materials: dict[str, ObjMaterialData] = field(default_factory=dict)
    submeshes: list[ObjSubMesh] = field(default_factory=list)


class ObjParser:
    """Stateless-парсер Wavefront .obj и .mtl в формат, готовый для Kivy Mesh."""

    @classmethod
    def parse_mtl(
        cls,
        mtl_text: str | None,
        file_label: str = 'String Stream',
    ) -> dict[str, ObjMaterialData]:
        materials: dict[str, ObjMaterialData] = {}
        if not mtl_text or not mtl_text.strip():
            return materials

        current: ObjMaterialData | None = None

        for line_num, raw_line in enumerate(mtl_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue

            parts = line.split(None, 1)
            tag = parts[0]
            arg = parts[1].strip() if len(parts) > 1 else ''

            if tag == 'newmtl':
                mat_name = arg or f'material_{line_num}'
                current = ObjMaterialData(name=mat_name)
                materials[mat_name] = current
                continue

            if current is None:
                continue

            if tag == 'Kd':
                rgb = [float(x) for x in arg.split()[:3]]
                if len(rgb) == 3:
                    a = current.diffuse_color[3]
                    current.diffuse_color = (rgb[0], rgb[1], rgb[2], a)
            elif tag == 'd':
                try:
                    alpha = max(0.0, min(1.0, float(arg.split()[0])))
                    r, g, b, _ = current.diffuse_color
                    current.diffuse_color = (r, g, b, alpha)
                except ValueError:
                    pass
            elif tag == 'Tr':
                try:
                    alpha = max(0.0, min(1.0, 1.0 - float(arg.split()[0])))
                    r, g, b, _ = current.diffuse_color
                    current.diffuse_color = (r, g, b, alpha)
                except ValueError:
                    pass
            elif tag == 'map_Kd' and arg:
                # Берём последний токен на случай флагов вроде "-s 1 1 1 texture.png"
                current.diffuse_map = arg.split()[-1]

        return materials


    @classmethod
    def parse(
        cls,
        obj_text: str,
        mtl_text: str | None = None,
        file_label: str = 'String Stream',
        flip_v: bool = True,
    ) -> ParsedObjModel:
        materials = cls.parse_mtl(mtl_text, file_label=file_label)
        model = ParsedObjModel(materials=materials)

        if not obj_text or not obj_text.strip():
            return model

        positions: list[tuple[float, float, float]] = []
        texcoords: list[tuple[float, float]] = []
        normals: list[tuple[float, float, float]] = []

        # Активный материал и буферы саб-мешей
        current_mat_name = 'default'
        submesh_map: dict[str, ObjSubMesh] = {}
        vertex_lookup: dict[str, dict[tuple[int, int, int], int]] = {}

        def _get_submesh(mat_name: str) -> tuple[ObjSubMesh, dict[tuple[int, int, int], int]]:
            if mat_name not in submesh_map:
                mat = materials.get(mat_name) or ObjMaterialData(name=mat_name)
                sub = ObjSubMesh(material_name=mat_name, material=mat)
                submesh_map[mat_name] = sub
                vertex_lookup[mat_name] = {}
                model.submeshes.append(sub)
            return submesh_map[mat_name], vertex_lookup[mat_name]

        for line_num, raw_line in enumerate(obj_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue

            parts = line.split()
            tag = parts[0]

            if tag == 'v' and len(parts) >= 4:
                positions.append((float(parts[1]), float(parts[2]), float(parts[3])))

            elif tag == 'vt' and len(parts) >= 3:
                u = float(parts[1])
                v = float(parts[2])
                texcoords.append((u, 1.0 - v if flip_v else v))

            elif tag == 'vn' and len(parts) >= 4:
                normals.append((float(parts[1]), float(parts[2]), float(parts[3])))

            elif tag == 'mtllib' and len(parts) >= 2:
                model.mtl_lib = ' '.join(parts[1:])

            elif tag in ('o', 'g') and len(parts) >= 2 and model.name == 'Model':
                model.name = ' '.join(parts[1:])

            elif tag == 'usemtl':
                current_mat_name = ' '.join(parts[1:]) if len(parts) >= 2 else 'default'

            elif tag == 'f' and len(parts) >= 4:
                face_refs = [
                    cls._parse_face_vertex(tok, len(positions), len(texcoords), len(normals), file_label, line_num)
                    for tok in parts[1:]
                ]
                sub, lookup = _get_submesh(current_mat_name)

                # Веерная триангуляция (работает и для треугольников, и для N-угольников)
                for i in range(1, len(face_refs) - 1):
                    tri = (face_refs[0], face_refs[i], face_refs[i + 1])

                    # Если хотя бы у одной вершины нет нормали в .obj — считаем плоскую нормаль треугольника
                    fallback_normal: tuple[float, float, float] | None = None
                    if any(ref[2] < 0 for ref in tri):
                        p0 = positions[tri[0][0]]
                        p1 = positions[tri[1][0]]
                        p2 = positions[tri[2][0]]
                        fallback_normal = cls._compute_face_normal(p0, p1, p2)

                    for v_idx, vt_idx, vn_idx in tri:
                        key = (v_idx, vt_idx, vn_idx)
                        # Если нормали не было в файле, не склеиваем вершины с разными плоскими нормалями
                        if vn_idx < 0:
                            out_idx = len(sub.vertices) // 8
                        else:
                            out_idx = lookup.get(key, -1)

                        if out_idx < 0:
                            px, py, pz = positions[v_idx]
                            tu, tv = texcoords[vt_idx] if vt_idx >= 0 else (0.0, 0.0)
                            if vn_idx >= 0:
                                nx, ny, nz = normals[vn_idx]
                            else:
                                nx, ny, nz = fallback_normal or (0.0, 1.0, 0.0)

                            out_idx = len(sub.vertices) // 8
                            sub.vertices.extend([px, py, pz, nx, ny, nz, tu, tv])
                            if vn_idx >= 0:
                                lookup[key] = out_idx

                        sub.indices.append(out_idx)

        return model

    @staticmethod
    def _parse_face_vertex(
        token: str,
        pos_count: int,
        tex_count: int,
        norm_count: int,
        file_label: str,
        line_num: int,
    ) -> tuple[int, int, int]:
        """Разбирает 'v', 'v/vt', 'v//vn' или 'v/vt/vn' в 0-based индексы (-1 если отсутствует)."""
        comps = token.split('/')

        def _resolve(raw_idx: str, total: int) -> int:
            if not raw_idx:
                return -1
            idx = int(raw_idx)
            return (idx - 1) if idx > 0 else (total + idx)

        v_idx = _resolve(comps[0], pos_count)
        if v_idx < 0 or v_idx >= pos_count:
            raise ValueError(f'Vertex index out of range on line {line_num} in {file_label}: {token!r}')

        vt_idx = _resolve(comps[1], tex_count) if len(comps) >= 2 else -1
        vn_idx = _resolve(comps[2], norm_count) if len(comps) >= 3 else -1
        return v_idx, vt_idx, vn_idx

    @staticmethod
    def _compute_face_normal(
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        p2: tuple[float, float, float],
    ) -> tuple[float, float, float]:
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        length = math.hypot(nx, ny, nz)
        if length > 1e-8:
            return nx / length, ny / length, nz / length
        return 0.0, 1.0, 0.0
