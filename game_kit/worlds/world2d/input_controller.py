"""Configurable 2D input controller supporting shooter, platformer, beat-'em-up, gallery (Duck Hunt), and spectator presets."""

from __future__ import annotations

from typing import Any

from input_kit.state import InputState

DEFAULT_BINDINGS_2D: dict[str, tuple[str, ...]] = {
    'move_up': ('w', 'up'),
    'move_down': ('s', 'down'),
    'move_left': ('a', 'left'),
    'move_right': ('d', 'right'),
    'jump': ('space', 'k'),
    'fire': ('j', 'z', 'enter'),
    'special': ('l', 'x'),
    'sprint': ('shift', 'lshift', 'rshift'),
    'zoom_in': ('=', '+'),
    'zoom_out': ('-', '_'),
}

CONTROL_PRESETS_2D: dict[str, dict[str, Any]] = {
    'shooter': {
        'mode': 'free_xy',
        'allow_move': True,
        'allow_jump': False,
        'allow_fire': True,
        'auto_flip_x': False,
    },
    'platformer': {
        'mode': 'platformer',
        'allow_move': True,
        'allow_jump': True,
        'allow_fire': True,
        'auto_flip_x': True,
    },
    'beatemup': {
        'mode': 'beatemup',
        'allow_move': True,
        'allow_jump': True,
        'allow_fire': True,
        'auto_flip_x': True,
    },
    'gallery': {  # Duck Hunt / тир
        'mode': 'gallery',
        'allow_move': False,
        'allow_jump': False,
        'allow_fire': True,
        'auto_flip_x': False,
    },
    'spectator': {
        'mode': 'spectator',
        'allow_move': False,
        'allow_jump': False,
        'allow_fire': False,
        'auto_flip_x': False,
    },
}


class Player2DInputController:
    """Translates `InputState` into 2D/2.5D actor movement, shooting/attacks, camera zoom, and entity possession."""

    def __init__(
        self,
        *,
        preset: str = 'shooter',
        bindings: dict[str, tuple[str, ...] | list[str] | str] | None = None,
        move_speed: float = 260.0,
        sprint_speed: float = 420.0,
        jump_impulse: float = 440.0,
        fire_cooldown: float = 0.16,
    ) -> None:
        self.bindings: dict[str, tuple[str, ...]] = dict(DEFAULT_BINDINGS_2D)
        if bindings:
            for act, keys in bindings.items():
                self.bindings[str(act)] = (keys.lower(),) if isinstance(keys, str) else tuple(str(k).lower() for k in keys)

        self.preset: str = 'shooter'
        self.rules: dict[str, Any] = dict(CONTROL_PRESETS_2D['shooter'])
        self.set_preset(preset)

        self.move_speed: float = float(move_speed)
        self.sprint_speed: float = float(sprint_speed)
        self.jump_impulse: float = float(jump_impulse)
        self.fire_cooldown: float = float(fire_cooldown)
        self._fire_timer: float = 0.0

        self.actor: Any = None
        self._possess_stack: list[tuple[Any, str]] = []
        self.on_fire: Any = None  # callback(world, actor, target_xy)

    def set_preset(self, preset_name: str) -> None:
        key = str(preset_name).strip().lower()
        self.preset = key if key in CONTROL_PRESETS_2D else 'shooter'
        self.rules = dict(CONTROL_PRESETS_2D[self.preset])

    def possess(self, world: Any, target: Any, *, preset: str | None = None, attach_camera: bool = True) -> None:
        """Take direct control over `target` entity (useful in gameplay and level editors)."""
        if target is None or getattr(target, 'destroyed', False):
            return
        if self.actor is not None and self.actor is not target:
            self._possess_stack.append((self.actor, self.preset))
        self.actor = target
        if preset is not None:
            self.set_preset(preset)
        elif self.preset == 'spectator':
            self.set_preset('shooter')

        cam = getattr(world, 'active_camera', None)
        if attach_camera and cam is not None and hasattr(cam, 'attach'):
            cam.attach(target, snap=False)

    def unpossess(self, world: Any, *, fallback_preset: str = 'spectator') -> Any:
        """Release control of current entity (keeping its updated coordinates) and restore previous actor or spectator."""
        prev_actor = self.actor
        if self._possess_stack:
            restored, prev_preset = self._possess_stack.pop()
            self.actor = restored
            self.set_preset(prev_preset)
        else:
            self.actor = None
            self.set_preset(fallback_preset)

        cam = getattr(world, 'active_camera', None)
        if cam is not None:
            if self.actor is not None and hasattr(cam, 'attach'):
                cam.attach(self.actor, snap=False)
            elif hasattr(cam, 'set_mode'):
                cam.set_mode('free')
        return prev_actor

    def is_action_down(self, state: InputState, action: str) -> bool:
        return any(state.is_key_down(k) for k in self.bindings.get(action, ()))

    def is_action_just_pressed(self, state: InputState, action: str) -> bool:
        return any(state.is_key_just_pressed(k) for k in self.bindings.get(action, ()))

    def update(self, dt: float, world: Any, state: InputState, actor: Any = None) -> None:
        if world is None:
            self._clear_pending_delta()
            return
        if actor is not None:
            self.actor = actor

        self._fire_timer = max(0.0, self._fire_timer - dt)
        cam = getattr(world, 'active_camera', None)

        # 1. Зум камеры (+/-)
        if cam is not None:
            if self.is_action_down(state, 'zoom_in'):
                cam.zoom = min(getattr(cam, 'max_zoom', 3.0), cam.zoom + 1.2 * dt)
            if self.is_action_down(state, 'zoom_out'):
                cam.zoom = max(getattr(cam, 'min_zoom', 0.3), cam.zoom - 1.2 * dt)

        # 2. Свободная камера редактора (ТОЛЬКО в пресете spectator!)
        if self.preset == 'spectator':
            if cam is not None:
                spd = self.sprint_speed * dt
                if self.is_action_down(state, 'move_left'):
                    cam.x -= spd
                if self.is_action_down(state, 'move_right'):
                    cam.x += spd
                if self.is_action_down(state, 'move_up'):
                    cam.y += spd
                if self.is_action_down(state, 'move_down'):
                    cam.y -= spd
            return

        if self.actor is None or getattr(self.actor, 'destroyed', False):
            return

        ent = self.actor
        rb = getattr(ent, 'rigid_body', None)
        speed = self.sprint_speed if self.is_action_down(state, 'sprint') else self.move_speed
        mode = self.rules.get('mode', 'free_xy')

        # 3. Движение по осям в зависимости от жанра
        if self.rules.get('allow_move', True):
            dx = (1.0 if self.is_action_down(state, 'move_right') else 0.0) - (1.0 if self.is_action_down(state, 'move_left') else 0.0)
            dy = (1.0 if self.is_action_down(state, 'move_up') else 0.0) - (1.0 if self.is_action_down(state, 'move_down') else 0.0)

            if self.rules.get('auto_flip_x', False) and dx != 0.0:
                ent.flip_x = dx < 0.0

            if mode == 'platformer':
                if rb is not None:
                    rb.speed_x = dx * speed
                else:
                    ent.transform.tx += dx * speed * dt
            else:
                if rb is not None:
                    rb.speed_x = dx * speed
                    rb.speed_y = dy * speed
                else:
                    ent.transform.tx += dx * speed * dt
                    ent.transform.ty += dy * speed * dt

        # 4. Прыжок (платформер по Y или 2.5D Beat 'em up по jump_z)
        if self.rules.get('allow_jump', False) and self.is_action_just_pressed(state, 'jump'):
            if mode == 'beatemup' and hasattr(ent, 'jump_25d'):
                ent.jump_25d(self.jump_impulse)
            elif rb is not None and ent.props.get('grounded', True):
                rb.speed_y = self.jump_impulse

        # 5. Стрельба / атака (клавиша fire или клик ЛКМ)
        lmb_ptr = next((p for p in state.pointers.values() if p.active and p.just_pressed and p.button == 0), None)
        fire_pressed = self.is_action_down(state, 'fire') or (lmb_ptr is not None)
        if self.rules.get('allow_fire', True) and fire_pressed and self._fire_timer <= 0.0:
            self._fire_timer = self.fire_cooldown
            target_xy = None
            if lmb_ptr is not None and cam is not None:
                target_xy = cam.screen_to_world(lmb_ptr.x, lmb_ptr.y)
            if callable(self.on_fire):
                self.on_fire(world, ent, target_xy)
