# input_kit/input_backend.py
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from input_kit.state import InputState


class InputBackend(ABC):
    """Abstract base class for platform input backends (Kivy, SDL, pyglet, ...).

    A backend is responsible for:
      - collecting raw OS events (keyboard, mouse, touch, scroll) between frames;
      - producing an immutable-ish `InputState` snapshot once per frame via
        `poll_state()`;
      - owning platform-specific cursor behaviour (relative mouse mode for
        free-look, cursor capture, edge warp fallback) behind a single
        `set_relative_mouse_mode()` method.

    Hosts (e.g. `Scene3dView`) never touch `Window`, SDL, or cursor APIs
    directly — they only call `set_relative_mouse_mode()` and read
    `InputState.mouse_delta`.
    """

    # ------------------------------------------------------------------ #
    #  Per-frame snapshot
    # ------------------------------------------------------------------ #

    @abstractmethod
    def poll_state(self) -> InputState:
        """Return the current input snapshot.

        Called exactly once per simulation tick. The returned `InputState`
        must have:
          - `just_pressed_keys` / `just_released_keys` containing only events
            from the current frame;
          - `mouse_delta` containing the relative mouse delta (pixels)
            accumulated since the previous `poll_state()` call;
          - `pointers` reflecting active touches / mouse buttons.
        """
        raise NotImplementedError

    # ------------------------------------------------------------------ #
    #  Touch / pointer feeding (called from host's on_touch_* handlers)
    # ------------------------------------------------------------------ #

    def feed_touch_down(self, touch: Any) -> None:
        """Feed a raw down event from the host's touch/mouse handler.

        Default: no-op. Backends that receive raw touches (Kivy) override this.
        """
        pass

    def feed_touch_move(self, touch: Any) -> None:
        """Feed a raw move event from the host's touch/mouse handler."""
        pass

    def feed_touch_up(self, touch: Any) -> None:
        """Feed a raw up event from the host's touch/mouse handler."""
        pass

    # ------------------------------------------------------------------ #
    #  Relative mouse mode (free-look)
    # ------------------------------------------------------------------ #

    def set_relative_mouse_mode(self, enabled: bool) -> None:
        """Enable/disable relative mouse mode for free-look camera rotation.

        When enabled, the backend should:
          - hide the cursor (or grab it);
          - make mouse motion produce relative deltas indefinitely
            (no screen-edge stop);
          - accumulate those deltas into `InputState.mouse_delta` for the
            next `poll_state()` call.

        When disabled, the backend should restore normal absolute cursor
        behaviour (drag-look in third-person/orbit modes uses `state.pointers`).

        Default: no-op. Hosts call this idempotently every frame; backends
        that support relative mode (Kivy, SDL, ...) override it.
        """
        pass

    def is_relative_mouse_mode(self) -> bool:
        """Return True if relative mouse mode is currently active.

        Default: False. Override in backends that track the state.
        """
        return False