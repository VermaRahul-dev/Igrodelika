from __future__ import annotations

from typing import Any

from ..context import BundleContext
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture
from graphic_kit.shaders.shader import ShaderAsset


class ModelSectionHandler:
    """Parses 'model' or 'models' section into Model assets with skin & animations3d."""

    priority: int = 40
    kind: str = 'models'

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('model', 'models')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        if section_key == 'model':
            key = str(value.get('id') or value.get('name') or ctx.default_name).strip()
            items: dict[str, Any] = {key: value}
        else:
            items = value

        out: dict[str, Any] = {}
        side_textures: dict[str, Texture] = {}
        side_shaders: dict[str, ShaderAsset] = {}
        side_anims3d: dict[str, Any] = {}

        for model_id, cfg in items.items():
            if not isinstance(cfg, dict):
                continue
            name = str(model_id).strip()
            model = self._build_model(name, cfg, ctx, side_textures, side_shaders, side_anims3d)
            out[name] = model

        if side_textures:
            out['__textures__'] = side_textures
        if side_shaders:
            out['__shaders__'] = side_shaders
        if side_anims3d:
            out['__animations3d__'] = side_anims3d

        return out


    def _build_model(
        self,
        name: str,
        cfg: dict[str, Any],
        ctx: BundleContext,
        side_textures: dict[str, Texture],
        side_shaders: dict[str, ShaderAsset],
        side_anims3d: dict[str, Any],
    ) -> Model:
        mesh_ref = str(cfg.get('mesh') or cfg.get('source') or name).strip()
        flip_v = bool(cfg.get('flip_v', True))
        auto_bounds = bool(cfg.get('auto_bounds', True))
        load_lods = bool(cfg.get('load_lods', True))

        raw_model, _ = ctx.io.load_model(
            mesh_ref,
            flip_v=flip_v,
            auto_bounds=auto_bounds,
            load_lods=load_lods,
            texture_loader=ctx.resolve_texture,
        )
        model = raw_model.clone(deep_mesh=True)
        model.name = name

        skin_ref = cfg.get('skin') or cfg.get('texture')
        if skin_ref:
            skin_key = str(skin_ref).strip()
            skin_tex = ctx.resolve_texture(skin_key)
            if skin_tex is None and ctx.io.textures is not None:
                skin_tex, _ = ctx.io.load_texture(skin_key)
                side_textures[skin_key] = skin_tex
            if skin_tex is not None:
                for part in model.iter_parts():
                    if part.texture is None:
                        part.texture = skin_tex
                        part.color = (1.0, 1.0, 1.0, 1.0)

        shader_ref = cfg.get('shader')
        if shader_ref:
            shader_key = str(shader_ref).strip()
            shader_obj, _ = ctx.io.load_shader(shader_key)
            side_shaders[shader_key] = shader_obj
            if shader_obj.name and shader_obj.name != shader_key:
                side_shaders[shader_obj.name] = shader_obj
            for part in model.iter_parts():
                if part.shader is None:
                    part.shader = shader_obj
                    part.shader_name = shader_obj.name or shader_key

        model_wrap = cfg.get('wrap')
        if model_wrap:
            wrap_str = str(model_wrap)
            for part in model.iter_parts():
                if part.texture is not None:
                    part.texture.set_wrap(wrap_str)

        anims_cfg = cfg.get('animations3d')
        if isinstance(anims_cfg, dict):
            if not bool(cfg.get('keep_embedded_animations', False)):
                model.animations.clear()

            for clip_alias, entry in anims_cfg.items():
                alias = str(clip_alias).strip().lower()
                if isinstance(entry, str):
                    file_ref = entry.strip()
                    anim_opts: dict[str, Any] = {}
                elif isinstance(entry, dict):
                    file_ref = str(entry.get('file') or entry.get('source') or alias).strip()
                    anim_opts = entry
                else:
                    continue

                loaded_clips, _ = ctx.io.load_animation3d(file_ref)
                if not loaded_clips:
                    continue

                lower_map = {k.strip().lower(): v for k, v in loaded_clips.items()}
                clip = lower_map.get(alias) or lower_map.get(file_ref.lower()) or next(iter(loaded_clips.values()))

                if 'loop_count' in anim_opts and anim_opts['loop_count'] is not None:
                    loop_count = int(anim_opts['loop_count'])
                else:
                    loop_count = 0 if bool(anim_opts.get('loop', True)) else 1

                on_complete = str(anim_opts.get('on_complete', 'last')).strip().lower()
                clip.name = alias
                clip.loop_count = loop_count
                clip.on_complete = on_complete

                model.animations[alias] = clip
                side_anims3d[f'{name}:{alias}'] = clip

        default_anim = cfg.get('default_animation')
        if default_anim:
            def_key = str(default_anim).strip().lower()
            if def_key in model.animations:
                ordered = {def_key: model.animations[def_key]}
                for k, v in model.animations.items():
                    if k not in ordered:
                        ordered[k] = v
                model.animations = ordered

        return model


    @staticmethod
    def normalize_root(raw: dict[str, Any]) -> dict[str, Any]:
        if ('mesh' in raw or 'animations3d' in raw) and 'model' not in raw and 'models' not in raw:
            return {'model': raw}
        return raw
