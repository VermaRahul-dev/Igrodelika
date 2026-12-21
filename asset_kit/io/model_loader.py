from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from graphic_kit.g3d.m3d.model import Model
    from graphic_kit.textures.texture import Texture


class ModelLoader:
    """Stateless loader for 3D models (.obj, .glb), *_lodN levels, and standalone .glb animations."""

    @classmethod
    def load(
        cls,
        file_path: str | Path,
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        load_lods: bool = True,
        lod_distances: tuple[float, ...] = (15.0, 35.0, 70.0),
        max_draw_distance: float | None = None,
        texture_loader: Callable[[str | Path], Texture | None] | None = None,
    ) -> Model:
        model_path = Path(file_path)
        if not model_path.is_file():
            raise FileNotFoundError(f'Model file not found: {file_path}')

        model = cls._load_single_file(
            model_path,
            flip_v=flip_v,
            auto_bounds=auto_bounds,
            texture_loader=texture_loader,
        )
        model.max_draw_distance = max_draw_distance

        if load_lods:
            lods: list[tuple[float, Model]] = []
            for idx, dist in enumerate(lod_distances, start=1):
                lod_path = model_path.with_name(f'{model_path.stem}_lod{idx}{model_path.suffix}')
                if not lod_path.is_file():
                    break
                lod_model = cls._load_single_file(
                    lod_path,
                    flip_v=flip_v,
                    auto_bounds=False,
                    texture_loader=texture_loader,
                )
                lods.append((float(dist), lod_model))
            model.lods = lods

        return model

    @classmethod
    def load_animations(cls, file_path: str | Path) -> dict[str, Any]:
        """Load animation clips from a standalone animation .glb file (e.g. idle.glb, run.glb)."""
        from graphic_kit.g3d.m3d.animation3d import AnimationChannel3D, AnimationClip3D
        from syntax.parsers.glb_parser import GlbParser

        glb_path = Path(file_path)
        if not glb_path.is_file():
            raise FileNotFoundError(f'Animation file not found: {file_path}')

        parsed = GlbParser.parse_bytes(glb_path.read_bytes(), file_label=glb_path.name)
        clips: dict[str, AnimationClip3D] = {}

        for clip_name, clip_data in parsed.clips.items():
            final_name = glb_path.stem if len(parsed.clips) == 1 else clip_name
            channels = [
                AnimationChannel3D(
                    joint_index=ch.joint_index,
                    path=ch.path,
                    timestamps=ch.timestamps,
                    values=ch.values,
                    interpolation=ch.interpolation,
                    joint_name=ch.joint_name,
                )
                for ch in clip_data.channels
            ]
            clips[final_name] = AnimationClip3D(
                name=final_name,
                duration=clip_data.duration,
                channels=channels,
            )
        return clips

    @classmethod
    def _load_single_file(
        cls,
        file_path: Path,
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        texture_loader: Callable[[str | Path], Texture | None] | None = None,
    ) -> Model:
        if file_path.suffix.lower() == '.glb':
            return cls._load_single_glb(
                file_path,
                flip_v=flip_v,
                auto_bounds=auto_bounds,
                texture_loader=texture_loader,
            )
        return cls._load_single_obj(
            file_path,
            flip_v=flip_v,
            auto_bounds=auto_bounds,
            texture_loader=texture_loader,
        )

    @classmethod
    def _load_single_obj(
        cls,
        obj_path: Path,
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        texture_loader: Callable[[str | Path], Texture | None] | None = None,
    ) -> Model:
        import numpy as np
        from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
        from graphic_kit.g3d.m3d.model import Model, ModelPart
        from syntax.parsers.obj_parser import ObjParser

        obj_text = obj_path.read_text(encoding='utf-8')
        parsed = ObjParser.parse(obj_text, mtl_text=None, file_label=obj_path.name, flip_v=flip_v)

        mtl_path: Path | None = None
        if parsed.mtl_lib:
            candidate = obj_path.parent / parsed.mtl_lib
            if candidate.is_file():
                mtl_path = candidate
        if mtl_path is None:
            sibling_mtl = obj_path.with_suffix('.mtl')
            if sibling_mtl.is_file():
                mtl_path = sibling_mtl

        if mtl_path is not None:
            mtl_text = mtl_path.read_text(encoding='utf-8')
            parsed = ObjParser.parse(obj_text, mtl_text=mtl_text, file_label=obj_path.name, flip_v=flip_v)

        parts: list[ModelPart] = []
        for sub in parsed.submeshes:
            vertices = np.asarray(sub.vertices, dtype=np.float32)
            indices = np.asarray(sub.indices, dtype=np.uint16)
            mesh = Mesh(
                vertices=vertices,
                indices=indices,
                format=VertexFormat.POS3_NORM_UV,
            )

            tex: Texture | None = None
            tex_name = sub.material.diffuse_map
            if tex_name and texture_loader is not None:
                local_tex = obj_path.parent / tex_name
                tex = texture_loader(local_tex if local_tex.is_file() else tex_name)

            parts.append(
                ModelPart(
                    name=sub.material_name,
                    mesh=mesh,
                    texture=tex,
                    texture_name=tex_name,
                    color=sub.material.diffuse_color,
                    draw_mode='triangles',
                )
            )

        model_name = parsed.name if parsed.name != 'Model' else obj_path.stem
        model = Model(name=model_name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def _load_single_glb(
        cls,
        glb_path: Path,
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        texture_loader: Callable[[str | Path], Texture | None] | None = None,
    ) -> Model:
        from graphic_kit.g3d.m3d.animation3d import AnimationChannel3D, AnimationClip3D, Skeleton3D
        from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
        from graphic_kit.g3d.m3d.model import Model, ModelPart
        from syntax.parsers.glb_parser import GlbParser

        parsed = GlbParser.parse_bytes(glb_path.read_bytes(), file_label=glb_path.name, flip_v=flip_v)

        parts: list[ModelPart] = []
        for sub in parsed.submeshes:
            fmt = VertexFormat.POS3_NORM_UV_SKIN if sub.has_skin else VertexFormat.POS3_NORM_UV
            mesh = Mesh(vertices=sub.vertices, indices=sub.indices, format=fmt)

            tex: Texture | None = None
            tex_name = sub.material.texture_name
            if sub.material.texture_bytes is not None:
                from io import BytesIO
                from kivy.core.image import Image as CoreImage
                from graphic_kit.textures.texture import Texture

                ext_hint = 'jpg' if (sub.material.texture_mime or '').endswith('jpeg') else 'png'
                ci = CoreImage(BytesIO(sub.material.texture_bytes), ext=ext_hint)
                kivy_tex = ci.texture
                tex = Texture(
                    name=tex_name or f'{glb_path.stem}_tex',
                    width=int(kivy_tex.width),
                    height=int(kivy_tex.height),
                    native=kivy_tex,
                )
            elif tex_name and texture_loader is not None:
                local_tex = glb_path.parent / tex_name
                tex = texture_loader(local_tex if local_tex.is_file() else tex_name)

            parts.append(
                ModelPart(
                    name=sub.name,
                    mesh=mesh,
                    texture=tex,
                    texture_name=tex_name,
                    color=sub.material.base_color,
                    draw_mode='triangles',
                    double_sided=sub.material.double_sided,
                )
            )

        skeleton: Skeleton3D | None = None
        if parsed.joint_names and parsed.parent_indices is not None and parsed.inverse_bind_matrices is not None:
            skeleton = Skeleton3D(
                joint_names=parsed.joint_names,
                parent_indices=parsed.parent_indices,
                inverse_bind_matrices=parsed.inverse_bind_matrices,
                rest_pos=parsed.rest_pos,
                rest_rot=parsed.rest_rot,
                rest_scale=parsed.rest_scale,
            )

        animations: dict[str, AnimationClip3D] = {}
        for clip_name, clip_data in parsed.clips.items():
            channels = [
                AnimationChannel3D(
                    joint_index=ch.joint_index,
                    path=ch.path,
                    timestamps=ch.timestamps,
                    values=ch.values,
                    interpolation=ch.interpolation,
                )
                for ch in clip_data.channels
            ]
            animations[clip_name] = AnimationClip3D(
                name=clip_name,
                duration=clip_data.duration,
                channels=channels,
            )

        model_name = parsed.name if parsed.name != 'Model' else glb_path.stem
        model = Model(
            name=model_name,
            parts=parts,
            skeleton=skeleton,
            animations=animations,
        )
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model
