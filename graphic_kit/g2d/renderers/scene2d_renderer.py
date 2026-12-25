from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from asset_kit.manager.asset_manager import AssetManager
from graphic_kit.g2d.graphic2d import Graphic2D, GroupHandle, ShaderHandle
from graphic_kit.g2d.renderers.entity_renderer import EntityRenderer, _freeze_sig
from graphic_kit.g2d.renderers.render_utils import compute_visible_cell_rect
from graphic_kit.g2d.renderers.tilemap_renderer import TileMapRenderer
from graphic_kit.g2d.renderers.visual_compiler import CanvasLayerPlayer, compile_visual_stack


@dataclass(slots=True)
class ParallaxLayer2D:
    """Scrolling / parallax background or foreground layer for 2D scenes."""

    layer_id: str
    visual: Any
    z_layer: int = -10
    parallax_x: float = 1.0
    parallax_y: float = 1.0
    scroll_speed_x: float = 0.0
    scroll_speed_y: float = 0.0
    width: float | None = None
    height: float | None = None
    y: float = 0.0
    repeat_x: bool = True
    repeat_y: bool = False
    tint: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    shader: str | None = None
    visible: bool = True

    scroll_offset_x: float = 0.0
    scroll_offset_y: float = 0.0
    _players: list[CanvasLayerPlayer] = field(default_factory=list, repr=False)
    _compiled_sig: Any = field(default=None, repr=False)


@dataclass(slots=True)
class _Sprite2DRecord:
    """Cached animation players and visual signature for a continuous 2D world entity."""

    base_sig: Any = None
    base_stack: list[CanvasLayerPlayer] = field(default_factory=list)
    slot_sigs: dict[str, Any] = field(default_factory=dict)
    slot_stacks: dict[str, list[CanvasLayerPlayer]] = field(default_factory=dict)
    dirty: bool = True

    def iter_all_players(self) -> Iterable[CanvasLayerPlayer]:
        yield from self.base_stack
        for stack in self.slot_stacks.values():
            yield from stack


class Scene2DRenderer:
    """
    Pure rendering pipeline for continuous 2D scenes built on ``Graphic2D`` and ``CanvasLayerPlayer``.

    Handles only visual presentation (zero physics or collision logic):
    - Multi-layer parallax & auto-scrolling backdrops/foregrounds with optional 2D shaders.
    - Optional embedded ``TileMapRenderer`` (terrain below entities, roofs above entities).
    - Continuous 2D and 2.5D sprite rendering with ``z_layer`` and ``ground_y`` depth sorting,
      vertical ``jump_z`` offset with drop-shadows, and equipment/effect visual slots.
    - Neutral ``debug_rects`` overlay for wireframe rectangles supplied by ``game_kit``.
    """

    def __init__(
        self,
        g2d: Graphic2D,
        *,
        preferred_size: int = 64,
        attach_to_root: bool = True,
    ) -> None:
        self.g2d = g2d
        self._preferred_size = max(8, int(preferred_size))

        # Иерархия корневых групп в Graphic2D
        self.root_group: GroupHandle = g2d.create_group()
        self.background_group: GroupHandle = g2d.create_group()
        self.world_group: GroupHandle = g2d.create_group()
        self.tile_terrain_group: GroupHandle = g2d.create_group()
        self.entities_group: GroupHandle = g2d.create_group()
        self.tile_roof_group: GroupHandle = g2d.create_group()
        self.foreground_group: GroupHandle = g2d.create_group()
        self.overlay_group: GroupHandle = g2d.create_group()

        g2d.add_to_parent(self.world_group, self.tile_terrain_group)
        g2d.add_to_parent(self.world_group, self.entities_group)
        g2d.add_to_parent(self.world_group, self.tile_roof_group)
        g2d.add_to_parent(self.world_group, self.overlay_group)

        for layer_grp in (
            self.background_group,
            self.world_group,
            self.foreground_group,
        ):
            g2d.add_to_parent(self.root_group, layer_grp)

        if attach_to_root:
            g2d.attach_root(self.root_group)

        # Опциональный встроенный рендерер тайловой карты
        self._tile_renderer: TileMapRenderer | None = None

        # Параметры камеры и вьюпорта
        self.viewport_size: tuple[float, float] = (800.0, 600.0)
        self.camera_x: float = 0.0
        self.camera_y: float = 0.0
        self.camera_zoom: float = 1.0
        self.shake_offset: tuple[float, float] = (0.0, 0.0)

        # Параллакс-слои, кэши спрайтов и отладочные примитивы из game_kit
        self.parallax_layers: list[ParallaxLayer2D] = []
        self.debug_rects: list[tuple[float, float, float, float, tuple[float, float, float, float]]] = []
        self._records: dict[Any, _Sprite2DRecord] = {}
        self._layer_shaders: dict[str, ShaderHandle] = {}
        self._shader_time: float = 0.0

        # Визуальные настройки теней прыжка (для 2.5D Beat 'em up)
        self.draw_jump_shadows: bool = True
        self.shadow_color: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.35)

    def clear(self) -> None:
        self._records.clear()
        self.debug_rects.clear()
        self.g2d.clear_group(self.background_group)
        self.g2d.clear_group(self.tile_terrain_group)
        self.g2d.clear_group(self.entities_group)
        self.g2d.clear_group(self.tile_roof_group)
        self.g2d.clear_group(self.foreground_group)
        self.g2d.clear_group(self.overlay_group)

    def _ensure_tile_renderer(self) -> TileMapRenderer:
        if self._tile_renderer is None:
            tr = TileMapRenderer(self.g2d, attach_to_root=False)
            self.g2d.add_to_parent(self.tile_terrain_group, tr.terrain_group)
            self.g2d.add_to_parent(self.tile_terrain_group, tr.grid_group)
            self.g2d.add_to_parent(self.tile_roof_group, tr.roof_group)
            self.g2d.add_to_parent(self.tile_roof_group, tr.fog_group)
            self._tile_renderer = tr
        return self._tile_renderer

    @staticmethod
    def _entity_xy(entity: Any) -> tuple[float, float]:
        """Read world (x, ground_y) from entity.transform or direct x/y attributes."""
        tr = getattr(entity, 'transform', None)
        if tr is not None:
            ex = float(getattr(tr, 'tx', 0.0))
            ey = float(getattr(entity, 'ground_y', getattr(tr, 'ty', 0.0)))
            return ex, ey
        ex = float(getattr(entity, 'x', 0.0))
        ey = float(getattr(entity, 'ground_y', getattr(entity, 'y', 0.0)))
        return ex, ey

    def _sync_record(self, entity: Any) -> _Sprite2DRecord:
        eid = getattr(entity, 'entity_id', id(entity))
        rec = self._records.get(eid)
        if rec is None:
            rec = _Sprite2DRecord()
            self._records[eid] = rec

        auto_play = bool(getattr(entity, 'playing', True))
        pref_sz = int(getattr(entity, 'preferred_size', self._preferred_size))

        cur_sig = getattr(entity, 'current_visual', None)
        if rec.base_sig != cur_sig:
            rec.base_stack = compile_visual_stack(cur_sig, preferred_size=pref_sz, auto_play=auto_play)
            rec.base_sig = _freeze_sig(cur_sig)
            rec.dirty = True

        raw_slots = getattr(entity, 'slots', None)
        if raw_slots:
            active_keys = set(raw_slots.keys())
            for stale_key in list(rec.slot_stacks.keys()):
                if stale_key not in active_keys:
                    rec.slot_stacks.pop(stale_key, None)
                    rec.slot_sigs.pop(stale_key, None)
                    rec.dirty = True

            for slot_name, slot_spec in raw_slots.items():
                slot_vis = getattr(slot_spec, 'current_visual', slot_spec)
                if rec.slot_sigs.get(slot_name) != slot_vis:
                    rec.slot_stacks[slot_name] = compile_visual_stack(
                        slot_vis, preferred_size=pref_sz, auto_play=auto_play
                    )
                    rec.slot_sigs[slot_name] = _freeze_sig(slot_vis)
                    rec.dirty = True
        elif rec.slot_stacks:
            rec.slot_stacks.clear()
            rec.slot_sigs.clear()
            rec.dirty = True

        return rec

    def step(
        self,
        dt: float,
        world: Any = None,
        *,
        on_auto_remove: Callable[[Any], None] | None = None,
    ) -> bool:
        """Advance sprite animations, parallax auto-scroll, and layer shader uniforms."""
        dt_val = max(0.0, float(dt))
        any_changed = False

        # 1. Скроллинг параллакс-слоёв
        layers = getattr(world, 'parallax_layers', None) or self.parallax_layers
        for layer in layers:
            if not layer.visible:
                continue
            if layer._compiled_sig != layer.visual:
                layer._players = compile_visual_stack(layer.visual, auto_play=True)
                layer._compiled_sig = _freeze_sig(layer.visual)
                any_changed = True
            if layer.scroll_speed_x != 0.0 or layer.scroll_speed_y != 0.0:
                layer.scroll_offset_x += layer.scroll_speed_x * dt_val
                layer.scroll_offset_y += layer.scroll_speed_y * dt_val
                any_changed = True
            for pl in layer._players:
                if pl.is_animated and pl.playing:
                    changed, _ = pl.step(dt_val)
                    if changed:
                        any_changed = True

        # 2. Анимации 2D-сущностей мира
        raw_entities = getattr(world, 'entities', None) if world is not None else None
        entities_iter = raw_entities.values() if isinstance(raw_entities, dict) else (raw_entities or ())

        seen_ids: set[Any] = set()
        for entity in list(entities_iter):
            eid = getattr(entity, 'entity_id', id(entity))
            if getattr(entity, 'destroyed', False):
                if self._records.pop(eid, None) is not None:
                    any_changed = True
                continue

            seen_ids.add(eid)
            had_rec = eid in self._records
            rec = self._sync_record(entity)
            if not had_rec or rec.dirty:
                any_changed = True

            if not getattr(entity, 'playing', True):
                continue

            players = list(rec.iter_all_players())
            if not players:
                continue

            all_finished = True
            for pl in players:
                if pl.is_animated:
                    changed, _ = pl.step(dt_val)
                    if changed:
                        rec.dirty = True
                        any_changed = True
                    if pl.playing:
                        all_finished = False
                else:
                    all_finished = False

            if all_finished and getattr(entity, 'auto_remove', False):
                if callable(on_auto_remove):
                    on_auto_remove(entity)
                else:
                    try:
                        entity.destroyed = True
                    except AttributeError:
                        pass
                self._records.pop(eid, None)
                any_changed = True

        for stale_id in [eid for eid in self._records if eid not in seen_ids]:
            self._records.pop(stale_id, None)
            any_changed = True

        # 3. Обновление времени шейдеров слоёв
        if self._layer_shaders:
            self._shader_time += dt_val
            res = (float(self.viewport_size[0] or 1.0), float(self.viewport_size[1] or 1.0))
            for sh in self._layer_shaders.values():
                self.g2d.set_uniform(sh, 'u_time', self._shader_time)
                self.g2d.set_uniform(sh, 'u_resolution', res)
                self.g2d.request_shader_update(sh)
            any_changed = True

        return any_changed

    def _sync_camera(self, world: Any) -> None:
        cam = getattr(world, 'active_camera', None) or getattr(world, 'camera', None)
        if cam is not None:
            self.camera_x = float(getattr(cam, 'x', self.camera_x))
            self.camera_y = float(getattr(cam, 'y', self.camera_y))
            self.camera_zoom = max(0.05, float(getattr(cam, 'zoom', self.camera_zoom)))
            shake = getattr(cam, 'shake_offset', (0.0, 0.0))
            self.shake_offset = (float(shake[0]), float(shake[1]))

    def _get_layer_target(self, parent: GroupHandle, layer_id: str, shader_name: str | None) -> GroupHandle:
        key = str(shader_name or '').strip()
        if not key:
            return parent
        cache_key = f'{layer_id}:{key}'
        sh = self._layer_shaders.get(cache_key)
        if sh is None:
            try:
                asset = AssetManager.default().load_shader(key)
                sh = self.g2d.create_shader(asset)
            except Exception as exc:
                print(f'[Scene2DRenderer] Ошибка загрузки шейдера {key!r}: {exc}')
                return parent
            if sh is None:
                return parent
            self._layer_shaders[cache_key] = sh
        return self.g2d.begin_shader(parent, sh)

    def _render_parallax_bucket(self, target: GroupHandle, layers: list[ParallaxLayer2D]) -> None:
        vw, vh = float(self.viewport_size[0]), float(self.viewport_size[1])
        if vw <= 0.0 or vh <= 0.0:
            return

        for layer in sorted(layers, key=lambda l: l.z_layer):
            if not layer.visible:
                continue
            if layer._compiled_sig != layer.visual:
                layer._players = compile_visual_stack(layer.visual, auto_play=True)
                layer._compiled_sig = _freeze_sig(layer.visual)
            if not layer._players:
                continue

            ctx = self._get_layer_target(target, layer.layer_id, layer.shader)
            lw = float(layer.width) if layer.width is not None else vw
            lh = float(layer.height) if layer.height is not None else vh
            if lw <= 1.0 or lh <= 1.0:
                continue

            ox = (self.camera_x * layer.parallax_x + layer.scroll_offset_x) % lw
            raw_oy = (self.camera_y - layer.y) * layer.parallax_y + layer.scroll_offset_y
            oy = (raw_oy % lh) if layer.repeat_y else raw_oy

            start_x = -ox - lw if layer.repeat_x else -ox
            end_x = vw + lw if layer.repeat_x else (-ox + lw)
            start_y = (-oy - lh) if layer.repeat_y else (vh * 0.5 - oy)
            end_y = (vh + lh) if layer.repeat_y else (start_y + lh)

            x = start_x
            while x <= end_x:
                y = start_y
                while y <= end_y:
                    EntityRenderer.draw_player_stack(
                        self.g2d, ctx, layer._players, x, y, lw, lh, tint=layer.tint
                    )
                    y += lh
                    if not layer.repeat_y:
                        break
                x += lw
                if not layer.repeat_x:
                    break



    def render(self, world: Any = None, *, viewport_size: tuple[float, float] | None = None) -> None:
        """Render the complete 2D frame: parallax backgrounds, optional tilemap, 2D/2.5D entities, and foreground."""
        if viewport_size is not None:
            self.viewport_size = (float(viewport_size[0]), float(viewport_size[1]))
        if world is not None:
            self._sync_camera(world)

        vw, vh = float(self.viewport_size[0]), float(self.viewport_size[1])
        zoom = max(0.05, float(self.camera_zoom))
        eff_cam_x = self.camera_x + self.shake_offset[0]
        eff_cam_y = self.camera_y + self.shake_offset[1]

        # 1. Разделяем параллакс-слои на задний (< 0) и передний (>= 0) план
        all_parallax = list(getattr(world, 'parallax_layers', None) or self.parallax_layers)
        bg_layers = [l for l in all_parallax if l.z_layer < 0]
        fg_layers = [l for l in all_parallax if l.z_layer >= 0]

        self.g2d.clear_group(self.background_group)
        self._render_parallax_bucket(self.background_group, bg_layers)

        # 2. Мировой контейнер с трансформацией камеры (zoom + сдвиг центра экрана)
        self.g2d.clear_group(self.world_group)
        self.g2d.push_transform(self.world_group)
        if abs(zoom - 1.0) > 1e-4:
            self.g2d.scale(self.world_group, zoom, zoom, origin=(vw * 0.5, vh * 0.5))
        self.g2d.translate(self.world_group, vw * 0.5 - eff_cam_x, vh * 0.5 - eff_cam_y)

        self.g2d.add_to_parent(self.world_group, self.tile_terrain_group)
        self.g2d.add_to_parent(self.world_group, self.entities_group)
        self.g2d.add_to_parent(self.world_group, self.tile_roof_group)
        self.g2d.add_to_parent(self.world_group, self.overlay_group)

        # 3. Опциональная тайловая карта (для платформеров и 2.5D-улиц)
        tmap = getattr(world, 'tile_map', None) if world is not None else None
        if tmap is not None:
            tr = self._ensure_tile_renderer()
            step = tr.step_px()
            half_w = (vw * 0.5) / zoom
            half_h = (vh * 0.5) / zoom
            c_min = int((eff_cam_x - half_w) // step)
            c_max = int((eff_cam_x + half_w) // step)
            r_min = int(tmap.rows - 1 - ((eff_cam_y + half_h) // step))
            r_max = int(tmap.rows - 1 - ((eff_cam_y - half_h) // step))
            bounds = compute_visible_cell_rect(
                [(r_min, c_min), (r_max, c_max)],
                cull_margin=2,
                total_rows=tmap.rows,
                total_cols=tmap.cols,
            )
            tr.render(tmap, None, bounds, viewport_size=(vw, vh))
        else:
            self.g2d.clear_group(self.tile_terrain_group)
            self.g2d.clear_group(self.tile_roof_group)

        # 4. Рендер непрерывных 2D / 2.5D сущностей и отладочного оверлея
        self._render_entities(world, eff_cam_x, eff_cam_y, vw / zoom, vh / zoom)
        self._render_debug_overlay(world)

        self.g2d.pop_transform(self.world_group)

        # 5. Передний параллакс-план (кусты в Duck Hunt, дождь, виньетка)
        self.g2d.clear_group(self.foreground_group)
        self._render_parallax_bucket(self.foreground_group, fg_layers)

    def _render_entities(
        self,
        world: Any,
        cam_x: float,
        cam_y: float,
        view_w: float,
        view_h: float,
    ) -> None:
        self.g2d.clear_group(self.entities_group)
        if world is None:
            return

        raw_entities = getattr(world, 'entities', None)
        if not raw_entities:
            return
        entities = list(raw_entities.values()) if isinstance(raw_entities, dict) else list(raw_entities)

        # Отсечение невидимых за пределами камеры объектов (Frustum Culling 2D)
        margin = 160.0
        min_x = cam_x - view_w * 0.5 - margin
        max_x = cam_x + view_w * 0.5 + margin
        min_y = cam_y - view_h * 0.5 - margin
        max_y = cam_y + view_h * 0.5 + margin

        visible_entities: list[tuple[int, float, Any]] = []
        for ent in entities:
            if not getattr(ent, 'visible', True) or getattr(ent, 'destroyed', False):
                continue
            ex, ey = self._entity_xy(ent)
            ew = float(getattr(ent, 'width', 32.0)) * float(getattr(ent, 'scale_x', 1.0))
            eh = float(getattr(ent, 'height', 32.0)) * float(getattr(ent, 'scale_y', 1.0))
            if ex + ew < min_x or ex - ew > max_x or ey + eh < min_y or ey - eh > max_y:
                continue
            z_layer = int(getattr(ent, 'z_layer', 0))
            visible_entities.append((z_layer, -ey, ent))

        # Сортировка: сначала по z_layer, затем по ground_y (кто ниже на экране — рисуется позже/ближе)
        visible_entities.sort(key=lambda item: (item[0], item[1]))

        for _, _, ent in visible_entities:
            rec = self._sync_record(ent)
            if not rec.base_stack and not rec.slot_stacks:
                continue

            ex, ground_y = self._entity_xy(ent)
            jump_z = float(getattr(ent, 'jump_z', 0.0))
            draw_y = ground_y + jump_z

            w = float(getattr(ent, 'width', 32.0)) * float(getattr(ent, 'scale_x', 1.0))
            h = float(getattr(ent, 'height', 32.0)) * float(getattr(ent, 'scale_y', 1.0))

            anchor = str(getattr(ent, 'anchor', 'bottom_center'))
            if anchor == 'center':
                rx, ry = ex - w * 0.5, draw_y - h * 0.5
            elif anchor == 'bottom_left':
                rx, ry = ex, draw_y
            else:
                rx, ry = ex - w * 0.5, draw_y

            # 1. Тень на земле в 2.5D-режиме (когда персонаж в прыжке или задан has_shadow)
            if self.draw_jump_shadows and (jump_z > 0.5 or bool(getattr(ent, 'has_shadow', False))):
                sh_scale = max(0.35, 1.0 - jump_z / 280.0)
                sw = w * 0.65 * sh_scale
                sh = max(4.0, w * 0.16 * sh_scale)
                self.g2d.set_color(self.entities_group, self.shadow_color)
                self.g2d.draw_rect(self.entities_group, ex - sw * 0.5, ground_y - sh * 0.5, sw, sh)

            # 2. Отрисовка основного стека и слотов персонажа
            tint = getattr(ent, 'tint_color', (1.0, 1.0, 1.0, 1.0))
            flip_x = bool(getattr(ent, 'flip_x', False))
            flip_y = bool(getattr(ent, 'flip_y', False))
            angle = float(getattr(ent, 'angle', 0.0))

            EntityRenderer.draw_player_stack(
                self.g2d, self.entities_group, rec.base_stack, rx, ry, w, h,
                tint=tint, flip_x=flip_x, flip_y=flip_y, angle=angle,
            )
            for slot_stack in rec.slot_stacks.values():
                EntityRenderer.draw_player_stack(
                    self.g2d, self.entities_group, slot_stack, rx, ry, w, h,
                    tint=tint, flip_x=flip_x, flip_y=flip_y, angle=angle,
                )

            rec.dirty = False

    def _render_debug_overlay(self, world: Any) -> None:
        self.g2d.clear_group(self.overlay_group)
        rects = getattr(world, 'debug_rects', None) or self.debug_rects
        if not rects:
            return
        for bx, by, bw, bh, rgba in rects:
            self.g2d.set_color(self.overlay_group, rgba)
            self.g2d.draw_line(
                self.overlay_group,
                [bx, by, bx + bw, by, bx + bw, by + bh, bx, by + bh, bx, by],
                width=1.4,
            )
