"""Configurable 3D input controller supporting spectator, character, combat/aim, grab-carry, and camera-view presets."""

from __future__ import annotations

import math
from typing import Any

from input_kit.state import InputState

DEFAULT_BINDINGS_3D: dict[str, tuple[str, ...]] = {
    'move_forward': ('w', 'up'),
    'move_backward': ('s', 'down'),
    'move_left': ('a', 'left'),
    'move_right': ('d', 'right'),
    'fly_up': ('e',),
    'fly_down': ('q',),
    'sprint': ('shift', 'lshift', 'rshift'),
    'crouch': ('space', 'c', 'lctrl', 'rctrl'),
    'jump': ('f',),
    'use': ('e',),
    'toggle_view': ('v',),
    'next_camera': ('tab',),
    'exit_camera': ('escape',),
    'zoom_in': ('=', '+'),
    'zoom_out': ('-', '_'),
    'slot_1': ('1',),
    'slot_2': ('2',),
    'slot_3': ('3',),
    'slot_4': ('4',),
    'slot_5': ('5',),
    'slot_6': ('6',),
    'slot_7': ('7',),
    'slot_8': ('8',),
    'slot_9': ('9',),
    'slot_0': ('0',),
}

CONTROL_PRESETS: dict[str, dict[str, Any]] = {
    'spectator': {
        'allow_move': False,
        'allow_fly': True,
        'allow_combat': False,
        'allow_use': False,
        'allow_slots': False,
        'allow_zoom': True,
    },
    'character': {
        'allow_move': True,
        'allow_fly': False,
        'allow_combat': True,
        'allow_use': True,
        'allow_slots': True,
        'allow_zoom': True,
    },
    'camera_view': {
        'allow_move': False,
        'allow_fly': False,
        'allow_combat': False,
        'allow_use': False,
        'allow_slots': False,
        'allow_zoom': True,
    },
    'locked': {
        'allow_move': False,
        'allow_fly': False,
        'allow_combat': False,
        'allow_use': False,
        'allow_slots': False,
        'allow_zoom': False,
    },
}


class Player3DInputController:
    """
    Translates `InputState` into 3D character movement (walk / sprint / crouch),
    free mouse-look in first-person & spectator modes (relative delta based),
    drag-look in third-person / orbit modes, object grabbing (`use`),
    combat/aim zoom, inventory slot selection, and camera observation modes.

    This class is the SINGLE SOURCE OF TRUTH for camera rotation (`cam.rotate`).
    Callers must push relative mouse deltas via `feed_mouse_delta(dx, dy)` when
    the cursor is captured / in SDL relative mode.
    """

    def __init__(
        self,
        *,
        preset: str = 'character',
        bindings: dict[str, tuple[str, ...] | list[str] | str] | None = None,
        walk_speed: float = 3.2,
        sprint_speed: float = 6.2,
        crouch_speed: float = 1.6,
        aim_speed: float = 1.8,
        fly_speed: float = 6.0,
        mouse_sensitivity: float = 0.25,
        fp_mouse_sensitivity: float = 0.05,
        mouse_look_fp: bool = True,
        invert_y: bool = False,
        invert_x: bool = False,
        grab_distance: float = 2.6,
        hold_distance: float = 1.7,
        throw_impulse: float = 9.5,
        default_fov: float = 65.0,
        aim_fov: float = 42.0,
    ) -> None:
        self.bindings: dict[str, tuple[str, ...]] = dict(DEFAULT_BINDINGS_3D)
        if bindings:
            self.set_bindings(bindings)

        self.preset: str = 'character'
        self.rules: dict[str, Any] = dict(CONTROL_PRESETS['character'])
        self.set_preset(preset)

        self.walk_speed: float = float(walk_speed)
        self.sprint_speed: float = float(sprint_speed)
        self.crouch_speed: float = float(crouch_speed)
        self.aim_speed: float = float(aim_speed)
        self.fly_speed: float = float(fly_speed)
        self.mouse_sensitivity: float = float(mouse_sensitivity)
        self.fp_mouse_sensitivity: float = float(fp_mouse_sensitivity)
        self.mouse_look_fp: bool = bool(mouse_look_fp)
        self.invert_y: bool = bool(invert_y)
        self.invert_x: bool = bool(invert_x)

        self.grab_distance: float = float(grab_distance)
        self.hold_distance: float = float(hold_distance)
        self.throw_impulse: float = float(throw_impulse)
        self.held_entity: Any = None
        self._held_had_gravity: bool = True

        self.combat_mode: bool = False
        self.aim_mode: bool = False
        self.default_fov: float = float(default_fov)
        self.aim_fov: float = float(aim_fov)
        self.zoom_offset: float = 0.0

        self.is_crouching: bool = False
        self.is_sprinting: bool = False
        self.active_slot: int = 0
        self.watch_targets: list[Any] = []

        # Drag-look state (third_person / orbit)
        self._look_ptr_id: int | None = None
        self._last_look_pos: tuple[float, float] | None = None

        # Relative free-look accumulator (fed from Scene3dView / any other host)
        self._pending_dx: float = 0.0
        self._pending_dy: float = 0.0

    def set_preset(self, preset_name: str) -> None:
        key = str(preset_name).strip().lower()
        self.preset = key if key in CONTROL_PRESETS else 'character'
        self.rules = dict(CONTROL_PRESETS[self.preset])
        if not self.rules.get('allow_use', True) and self.held_entity is not None:
            self.release_held_entity(throw=False)

    def set_bindings(self, custom: dict[str, tuple[str, ...] | list[str] | str]) -> None:
        for action, keys in custom.items():
            if isinstance(keys, str):
                self.bindings[str(action)] = (keys.lower(),)
            else:
                self.bindings[str(action)] = tuple(str(k).lower() for k in keys)

    # ------------------------------------------------------------------ #
    #  Relative mouse delta input (free-look)
    # ------------------------------------------------------------------ #

    def feed_mouse_delta(self, dx: float, dy: float) -> None:
        """Push a relative mouse delta (in pixels) accumulated since the last frame.

        Hosts (Kivy, SDL, custom engines) should call this when the cursor is
        captured / in relative mode. The controller applies it exactly once
        inside `update()`.
        """
        self._pending_dx += float(dx)
        self._pending_dy += float(dy)

    def _consume_pending_delta(self) -> tuple[float, float]:
        dx, dy = self._pending_dx, self._pending_dy
        self._pending_dx = 0.0
        self._pending_dy = 0.0
        return dx, dy

    def _clear_pending_delta(self) -> None:
        self._pending_dx = 0.0
        self._pending_dy = 0.0

    # ------------------------------------------------------------------ #
    #  Action helpers
    # ------------------------------------------------------------------ #

    def is_action_down(self, state: InputState, action: str) -> bool:
        return any(state.is_key_down(k) for k in self.bindings.get(action, ()))

    def is_action_just_pressed(self, state: InputState, action: str) -> bool:
        return any(state.is_key_just_pressed(k) for k in self.bindings.get(action, ()))

    # ------------------------------------------------------------------ #
    #  Half-Life Style Object Grabbing & Throwing
    # ------------------------------------------------------------------ #

    def try_grab_or_use(self, world: Any, actor: Any, cam: Any) -> bool:
        """Interact with nearest door or grab/release a physical prop in front of the camera."""
        if self.held_entity is not None:
            self.release_held_entity(throw=False)
            return True

        if actor is not None and hasattr(world, 'toggle_nearest_door'):
            door = world.toggle_nearest_door(actor, max_distance=self.grab_distance)
            if door is not None:
                return True

        if cam is None or not hasattr(world, 'raycast'):
            return False

        origin = (float(cam.x), float(cam.y), float(cam.z))
        direction = cam.forward_vector
        hit = world.raycast(origin, direction, max_distance=self.grab_distance, include_triggers=False)
        if hit is None:
            return False

        target_ent, _dist, _norm = hit
        if target_ent is None or target_ent is actor or getattr(target_ent, 'destroyed', False):
            return False

        is_grabbable = bool(
            target_ent.props.get('grabbable', False)
            or target_ent.props.get('pushable', False)
            or 'grabbable' in getattr(target_ent, 'tags', ())
            or 'prop' in getattr(target_ent, 'tags', ())
            or (getattr(target_ent, 'rigid_body', None) is not None and target_ent.entity_type == 'prop')
        )
        if not is_grabbable:
            return False

        self.held_entity = target_ent
        rb = getattr(target_ent, 'rigid_body', None)
        if rb is not None:
            self._held_had_gravity = bool(getattr(rb, 'use_gravity', True))
            if hasattr(rb, 'use_gravity'):
                rb.use_gravity = False
            rb.speed_x = 0.0
            rb.speed_y = 0.0
            rb.speed_z = 0.0
        return True

    def release_held_entity(self, *, throw: bool = False, cam: Any = None) -> None:
        ent = self.held_entity
        self.held_entity = None
        if ent is None or getattr(ent, 'destroyed', False):
            return

        rb = getattr(ent, 'rigid_body', None)
        if rb is not None:
            if hasattr(rb, 'use_gravity'):
                rb.use_gravity = self._held_had_gravity
            if throw and cam is not None:
                fx, fy, fz = cam.forward_vector
                rb.add_impulse(
                    fx * rb.mass * self.throw_impulse,
                    fy * rb.mass * self.throw_impulse,
                    fz * rb.mass * self.throw_impulse,
                )

    def _update_held_entity(self, dt: float, cam: Any) -> None:
        ent = self.held_entity
        if ent is None:
            return
        if getattr(ent, 'destroyed', False) or cam is None:
            self.held_entity = None
            return

        fx, fy, fz = cam.forward_vector
        tx = float(cam.x) + fx * self.hold_distance
        ty = float(cam.y) + fy * self.hold_distance - 0.15
        tz = float(cam.z) + fz * self.hold_distance

        dx = tx - float(ent.x)
        dy = ty - float(ent.y)
        dz = tz - float(ent.z)
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist > self.grab_distance * 1.6:
            self.release_held_entity(throw=False)
            return

        rb = getattr(ent, 'rigid_body', None)
        if rb is not None:
            pull = min(18.0, 1.0 / max(dt, 1e-3))
            rb.speed_x = dx * pull
            rb.speed_y = dy * pull
            rb.speed_z = dz * pull
        else:
            blend = min(1.0, 15.0 * dt)
            ent.x += dx * blend
            ent.y += dy * blend
            ent.z += dz * blend

    # ------------------------------------------------------------------ #
    #  Main Per-Tick Update
    # ------------------------------------------------------------------ #

    def update(
        self,
        dt: float,
        world: Any,
        state: InputState,
        actor: Any = None,
        *,
        in_focus: bool = True,
    ) -> None:
        """Process input for active camera & target actor according to current control preset."""
        if world is None:
            self._clear_pending_delta()
            return

        cam = getattr(world, 'active_camera', None)
        if cam is None:
            self._clear_pending_delta()
            return

        if not in_focus:
            self._look_ptr_id = None
            self._last_look_pos = None
            self._clear_pending_delta()
            self._update_held_entity(dt, cam)
            return

        # 1. Camera rotation — SINGLE SOURCE OF TRUTH
        cam_mode = getattr(cam, 'mode', 'third_person')
        is_fp = cam_mode == 'first_person'
        is_free_look = is_fp or cam_mode == 'free' or self.preset == 'spectator'

        sx = -1.0 if self.invert_x else 1.0
        sy = -1.0 if self.invert_y else 1.0

        if self.preset != 'locked' and is_free_look and self.mouse_look_fp:
            # --- Free-look via relative delta (fed by host) ---
            dx, dy = self._consume_pending_delta()
            if dx != 0.0 or dy != 0.0:
                sens = self.fp_mouse_sensitivity
                cam.rotate(dx * sens * sx, dy * sens * sy)

            # Free-look implies no drag-look
            self._look_ptr_id = None
            self._last_look_pos = None
        elif self.preset != 'locked':
            # --- Drag-look (third_person / orbit) via pointer state ---
            self._clear_pending_delta()
            for ptr in state.pointers.values():
                if ptr.active and ptr.just_pressed and ptr.button == 0:
                    self._look_ptr_id = ptr.id
                    self._last_look_pos = (ptr.x, ptr.y)
                    break

            if self._look_ptr_id is None:
                for ptr in state.pointers.values():
                    if ptr.active and ptr.button == 0:
                        self._look_ptr_id = ptr.id
                        self._last_look_pos = (ptr.x, ptr.y)
                        break
            else:
                ptr = state.pointers.get(self._look_ptr_id)
                if ptr is None or not ptr.active or ptr.just_released:
                    self._look_ptr_id = None
                    self._last_look_pos = None
                elif self._last_look_pos is not None:
                    dx = ptr.x - self._last_look_pos[0]
                    dy = ptr.y - self._last_look_pos[1]
                    if dx != 0.0 or dy != 0.0:
                        sens = self.mouse_sensitivity
                        cam.rotate(dx * sens * sx, dy * sens * sy)
                    self._last_look_pos = (ptr.x, ptr.y)
        else:
            # locked preset
            self._clear_pending_delta()

        # In first_person mode, keep actor yaw aligned horizontally with camera view (pitch stays camera-only)
        if is_fp and actor is not None and not getattr(actor, 'destroyed', False):
            actor.ry = (180.0 - float(getattr(cam, 'yaw', 0.0))) % 360.0

        # 2. Combat / Aim mode (RMB hold) & Throw held object (LMB click while carrying)
        rmb_down = any(p.active and p.button == 2 for p in state.pointers.values())
        lmb_just = any(p.just_pressed and p.button == 0 for p in state.pointers.values())

        if self.held_entity is not None and lmb_just:
            self.release_held_entity(throw=True, cam=cam)

        if self.rules.get('allow_combat', False):
            self.aim_mode = rmb_down
            if rmb_down:
                self.combat_mode = True
        else:
            self.aim_mode = False

        # 3. FOV Zoom (Aim FOV + manual +/- zoom offset)
        if self.rules.get('allow_zoom', True):
            if self.is_action_down(state, 'zoom_in'):
                self.zoom_offset = max(-35.0, self.zoom_offset - 35.0 * dt)
            if self.is_action_down(state, 'zoom_out'):
                self.zoom_offset = min(25.0, self.zoom_offset + 35.0 * dt)
            base_fov = self.aim_fov if self.aim_mode else self.default_fov
            if hasattr(cam, 'fov'):
                cam.fov = max(15.0, min(110.0, base_fov + self.zoom_offset))

        # 4. View mode toggle (first_person <-> third_person) & camera switching
        if self.is_action_just_pressed(state, 'toggle_view'):
            if getattr(cam, 'target', None) is None and actor is not None and hasattr(world, 'watch'):
                world.watch(actor, mode='first_person')
            elif getattr(cam, 'target', None) is not None:
                next_mode = 'first_person' if getattr(cam, 'mode', 'third_person') == 'third_person' else 'third_person'
                cam.set_mode(next_mode)

        if self.is_action_just_pressed(state, 'exit_camera') and self.preset == 'camera_view' and actor is not None:
            world.watch(actor)
            self.set_preset('character')

        if self.is_action_just_pressed(state, 'next_camera') and self.watch_targets:
            cur = getattr(cam, 'target', None)
            idx = 0
            for i, t in enumerate(self.watch_targets):
                if t is cur:
                    idx = (i + 1) % len(self.watch_targets)
                    break
            nxt = self.watch_targets[idx]
            world.watch(nxt)
            if nxt is None:
                self.set_preset('spectator')
            elif nxt is actor:
                self.set_preset('character')
            else:
                self.set_preset('camera_view')

        # 5. Inventory slots (1..0)
        if self.rules.get('allow_slots', False):
            for idx in range(10):
                action_name = f'slot_{(idx + 1) % 10}'
                if self.is_action_just_pressed(state, action_name):
                    self.active_slot = idx
                    if actor is not None:
                        actor.props['active_slot'] = idx
                        slots = getattr(actor, 'slots', None)
                        if slots is not None and hasattr(slots, 'select'):
                            slots.select(idx)
                    break

        # 6. Spectator free flight (when preset == 'spectator' or camera has no target)
        if self.rules.get('allow_fly', False) or (getattr(cam, 'mode', 'free') == 'free' and getattr(cam, 'target', None) is None):
            mult = 2.2 if self.is_action_down(state, 'sprint') else (0.35 if self.is_action_down(state, 'crouch') else 1.0)
            step = self.fly_speed * mult * dt
            fx, fz = cam.forward_xz
            rx, rz = cam.right_xz
            if self.is_action_down(state, 'move_forward'):
                cam.x += fx * step
                cam.z += fz * step
            if self.is_action_down(state, 'move_backward'):
                cam.x -= fx * step
                cam.z -= fz * step
            if self.is_action_down(state, 'move_left'):
                cam.x -= rx * step
                cam.z -= rz * step
            if self.is_action_down(state, 'move_right'):
                cam.x += rx * step
                cam.z += rz * step
            if self.is_action_down(state, 'fly_up'):
                cam.y += step
            if self.is_action_down(state, 'fly_down'):
                cam.y -= step
            self._update_held_entity(dt, cam)
            return

        # 7. Character movement, stances, jump & object interaction
        if not self.rules.get('allow_move', False) or actor is None or getattr(actor, 'destroyed', False):
            self._update_held_entity(dt, cam)
            return

        if self.rules.get('allow_use', False) and self.is_action_just_pressed(state, 'use'):
            self.try_grab_or_use(world, actor, cam)

        if self.is_action_just_pressed(state, 'crouch'):
            self.is_crouching = not self.is_crouching
            if self.is_crouching:
                self.is_sprinting = False

        sprint_held = self.is_action_down(state, 'sprint')
        self.is_sprinting = sprint_held and not self.is_crouching and not self.aim_mode

        fx, fz = cam.forward_xz
        rx, rz = cam.right_xz
        mx, mz = 0.0, 0.0
        if self.is_action_down(state, 'move_forward'):
            mx += fx
            mz += fz
        if self.is_action_down(state, 'move_backward'):
            mx -= fx
            mz -= fz
        if self.is_action_down(state, 'move_right'):
            mx += rx
            mz += rz
        if self.is_action_down(state, 'move_left'):
            mx -= rx
            mz -= rz

        moving = (mx != 0.0 or mz != 0.0)
        if self.is_crouching:
            speed = self.crouch_speed
        elif self.aim_mode:
            speed = self.aim_speed
        elif self.is_sprinting:
            speed = self.sprint_speed
        else:
            speed = self.walk_speed

        rb = getattr(actor, 'rigid_body', None)
        grounded = bool(actor.props.get('grounded', True))
        in_air = rb is not None and not grounded and abs(rb.speed_y) > 0.35

        if rb is not None:
            if moving:
                eff_speed = speed * (0.45 if in_air else 1.0)
                rb.set_velocity_along_axis(mx, 0.0, mz, eff_speed)
            elif not in_air:
                rb.speed_x = 0.0
                rb.speed_z = 0.0

        if self.is_action_just_pressed(state, 'jump') and rb is not None and not in_air:
            length = math.hypot(mx, mz) or 1.0
            nx = (mx / length) if moving else 0.0
            nz = (mz / length) if moving else 0.0
            if moving and self.is_sprinting:
                rb.add_impulse(nx * rb.mass * 2.2, rb.mass * 7.2, nz * rb.mass * 2.2)
            elif moving:
                rb.add_impulse(nx * rb.mass * 1.1, rb.mass * 7.8, nz * rb.mass * 1.1)
            else:
                rb.add_impulse(0.0, rb.mass * 8.4, 0.0)
            if hasattr(actor, 'play_clip'):
                actor.play_clip('jump')

        # Animation state sync
        anim = getattr(actor, 'animator', None)
        if anim is None or anim.current_clip != 'jump' or anim.finished:
            if self.is_crouching:
                desired_state = 'crouch'
            elif moving:
                desired_state = 'run' if self.is_sprinting else 'walk'
            else:
                desired_state = 'aim' if self.aim_mode else 'idle'
            if actor.state != desired_state:
                actor.state = desired_state

        self._update_held_entity(dt, cam)

    def possess(self, world: Any, target: Any, *, mode: str = 'first_person', preset: str = 'character') -> None:
        """Possess `target` 3D entity for gameplay or level-editor positioning."""
        if target is None or getattr(target, 'destroyed', False):
            return
        self.set_preset(preset)
        if hasattr(world, 'watch'):
            world.watch(target, mode=mode)

    def unpossess(self, world: Any, *, fallback_preset: str = 'spectator') -> None:
        """Release current 3D entity (preserving its new coordinates) and switch camera to free spectator."""
        self.set_preset(fallback_preset)
        if hasattr(world, 'watch'):
            world.watch(None)
