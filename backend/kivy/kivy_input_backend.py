# kivy_input_backend.py
from __future__ import annotations

import sys
from kivy.core.window import Keyboard, Window
from input_kit.input_backend import InputBackend
from input_kit.state import InputState, Pointer

# Win32 Raw Input constants & structures (Windows only)
_IS_WIN32 = sys.platform == 'win32'
if _IS_WIN32:
    import ctypes
    from ctypes import wintypes

    _WM_INPUT = 0x00FF
    _RID_INPUT = 0x10000003
    _RIM_TYPEMOUSE = 0
    _RIDEV_INPUTSINK = 0x00000100
    _RIDEV_REMOVE = 0x00000001
    _MOUSE_MOVE_ABSOLUTE = 0x0001
    _GWLP_WNDPROC = -4

    _user32 = ctypes.windll.user32
    _WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )

    class _RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [
            ('usUsagePage', wintypes.USHORT),
            ('usUsage', wintypes.USHORT),
            ('dwFlags', wintypes.DWORD),
            ('hwndTarget', wintypes.HWND),
        ]

    class _RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [
            ('dwType', wintypes.DWORD),
            ('dwSize', wintypes.DWORD),
            ('hDevice', wintypes.HANDLE),
            ('wParam', wintypes.WPARAM),
        ]

    class _RAWMOUSE_BUTTONS(ctypes.Structure):
        _fields_ = [
            ('usButtonFlags', wintypes.USHORT),
            ('usButtonData', wintypes.USHORT),
        ]

    class _RAWMOUSE_UNION(ctypes.Union):
        _fields_ = [
            ('ulButtons', wintypes.ULONG),
            ('buttons', _RAWMOUSE_BUTTONS),
        ]

    class _RAWMOUSE(ctypes.Structure):
        _anonymous_ = ('u',)
        _fields_ = [
            ('usFlags', wintypes.USHORT),
            ('u', _RAWMOUSE_UNION),
            ('ulRawButtons', wintypes.ULONG),
            ('lLastX', wintypes.LONG),
            ('lLastY', wintypes.LONG),
            ('ulExtraInformation', wintypes.ULONG),
        ]

    class _RAWINPUT(ctypes.Structure):
        _fields_ = [
            ('header', _RAWINPUTHEADER),
            ('mouse', _RAWMOUSE),
        ]

    _user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.DefWindowProcW.restype = ctypes.c_ssize_t
    _user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.CallWindowProcW.restype = ctypes.c_ssize_t
    _user32.GetRawInputData.argtypes = [
        ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT
    ]
    _user32.GetRawInputData.restype = wintypes.UINT
    _user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
    _user32.RegisterRawInputDevices.restype = wintypes.BOOL

class KivyInputBackend(InputBackend):
    """Kivy platform input backend supporting buffered keys, pointer pooling,
    and CS-style zero-jitter relative mouse look via Win32 Raw Input (`WM_INPUT`).
    """

    _SCANCODE_MAP: dict[int, str] = {
        4: 'a',        # A / Ф
        7: 'd',        # D / В
        22: 's',       # S / Ы
        26: 'w',       # W / Ц
        44: 'space',   # Spacebar
        225: 'shift',  # Left Shift (SDL_SCANCODE_LSHIFT)
        229: 'shift',  # Right Shift (SDL_SCANCODE_RSHIFT)
        224: 'ctrl',   # Left Ctrl
        228: 'ctrl',   # Right Ctrl
        226: 'alt',    # Left Alt
        230: 'alt',    # Right Alt
    }

    def __init__(self, max_pointers: int = 10) -> None:
        self._state = InputState()
        self._pointer_pool: list[Pointer] = [Pointer() for _ in range(max_pointers)]

        # Event buffers accumulated between simulation ticks
        self._buf_just_pressed_keys: set[str] = set()
        self._buf_just_released_keys: set[str] = set()
        self._buf_scroll_y: float = 0.0

        # Relative mouse mode (free-look) state
        self._relative_mode: bool = False
        self._raw_input_active: bool = False
        self._raw_hwnd: int | None = None
        self._orig_wndproc: int | None = None
        self._wndproc_cb: object | None = None  # Keep reference alive against GC

        # Fallback state for non-Windows platforms
        self._last_mouse_pos: tuple[float, float] | None = None
        self._accum_dx: float = 0.0
        self._accum_dy: float = 0.0

        Window.bind(
            on_key_down=self._on_key_down,
            on_key_up=self._on_key_up,
            on_focus=self._on_window_focus,
            mouse_pos=self._on_mouse_pos,
        )

    # ------------------------------------------------------------------ #
    #  Keyboard
    # ------------------------------------------------------------------ #

    def _normalize_key(self, key: int, scancode: int = 0) -> str:
        """Normalize Kivy keycodes and physical scancodes to layout-independent names."""
        if scancode in self._SCANCODE_MAP:
            return self._SCANCODE_MAP[scancode]

        name = Keyboard.keycode_to_string(Window, key) or str(key)
        mapping = {
            'spacebar': 'space',
            'shift_l': 'shift',
            'shift_r': 'shift',
            'lctrl': 'ctrl',
            'rctrl': 'ctrl',
            'alt-gr': 'alt',
            'lalt': 'alt',
        }
        return mapping.get(name, name)

    def _on_key_down(self, _window, key: int, scancode: int = 0, *_args) -> None:
        k = self._normalize_key(key, scancode)
        if k not in self._state.pressed_keys:
            self._buf_just_pressed_keys.add(k)
        self._state.pressed_keys.add(k)

    def _on_key_up(self, _window, key: int, scancode: int = 0, *_args) -> None:
        k = self._normalize_key(key, scancode)
        self._state.pressed_keys.discard(k)
        self._buf_just_released_keys.add(k)


    # ------------------------------------------------------------------ #
    #  Win32 Raw Input (`WM_INPUT`) for jitter-free mouse deltas
    # ------------------------------------------------------------------ #

    def _install_win32_raw_input(self) -> bool:
        """Register raw mouse device and subclass window proc to read `lLastX`/`lLastY`."""
        if not _IS_WIN32:
            return False
        try:
            hwnd = _user32.GetActiveWindow() or _user32.GetForegroundWindow()
            if not hwnd:
                return False

            rid = _RAWINPUTDEVICE(
                usUsagePage=0x01,  # HID_USAGE_PAGE_GENERIC
                usUsage=0x02,      # HID_USAGE_GENERIC_MOUSE
                dwFlags=0,
                hwndTarget=hwnd,
            )
            if not _user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(_RAWINPUTDEVICE)):
                return False

            # Subclass WndProc once to intercept WM_INPUT directly from the driver
            if self._orig_wndproc is None or self._raw_hwnd != hwnd:
                set_wndproc = getattr(_user32, 'SetWindowLongPtrW', None) or _user32.SetWindowLongW
                set_wndproc.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
                set_wndproc.restype = ctypes.c_void_p

                def _wnd_proc(h_wnd, msg, w_param, l_param):
                    if msg == _WM_INPUT and self._relative_mode:
                        self._handle_win32_raw_input(l_param)
                    if self._orig_wndproc:
                        return _user32.CallWindowProcW(self._orig_wndproc, h_wnd, msg, w_param, l_param)
                    return _user32.DefWindowProcW(h_wnd, msg, w_param, l_param)

                self._wndproc_cb = _WNDPROC(_wnd_proc)
                cb_ptr = ctypes.cast(self._wndproc_cb, ctypes.c_void_p).value
                self._orig_wndproc = set_wndproc(hwnd, _GWLP_WNDPROC, cb_ptr)
                self._raw_hwnd = hwnd

            return True
        except Exception:
            return False

    def _uninstall_win32_raw_input(self) -> None:
        """Unregister raw mouse device and restore original WndProc."""
        if not _IS_WIN32:
            return
        try:
            rid = _RAWINPUTDEVICE(
                usUsagePage=0x01,
                usUsage=0x02,
                dwFlags=_RIDEV_REMOVE,
                hwndTarget=None,
            )
            _user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(_RAWINPUTDEVICE))
        except Exception:
            pass

        try:
            if self._raw_hwnd and self._orig_wndproc:
                set_wndproc = getattr(_user32, 'SetWindowLongPtrW', None) or _user32.SetWindowLongW
                set_wndproc.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
                set_wndproc.restype = ctypes.c_void_p
                set_wndproc(self._raw_hwnd, _GWLP_WNDPROC, self._orig_wndproc)
        except Exception:
            pass
        finally:
            self._orig_wndproc = None
            self._raw_hwnd = None
            self._wndproc_cb = None

    def _handle_win32_raw_input(self, l_param: int) -> None:
        """Extract raw relative sensor counts (`lLastX`, `lLastY`) from `WM_INPUT`."""
        size = wintypes.UINT(ctypes.sizeof(_RAWINPUT))
        raw = _RAWINPUT()
        copied = _user32.GetRawInputData(
            ctypes.c_void_p(l_param),
            _RID_INPUT,
            ctypes.byref(raw),
            ctypes.byref(size),
            ctypes.sizeof(_RAWINPUTHEADER),
        )
        if copied == 0xFFFFFFFF or raw.header.dwType != _RIM_TYPEMOUSE:
            return

        # Ignore absolute tablet/touch digitizers; accumulate pure relative sensor motion
        if (raw.mouse.usFlags & _MOUSE_MOVE_ABSOLUTE) == 0:
            dx = float(raw.mouse.lLastX)
            # RawInput Y grows downward (like screen Y), whereas Kivy mouse_pos Y grows upward
            dy = float(-raw.mouse.lLastY)
            self._accum_dx += dx
            self._accum_dy += dy

    # ------------------------------------------------------------------ #
    #  OS Cursor confinement (prevents Windows taskbar popup)
    # ------------------------------------------------------------------ #

    @staticmethod
    def _win32_confine_and_center_cursor(confine: bool) -> None:
        """Confine OS cursor to a central box inside the window and snap to center."""
        if not _IS_WIN32:
            return
        try:
            if not confine:
                _user32.ClipCursor(None)
                return

            class RECT(ctypes.Structure):
                _fields_ = [
                    ('left', ctypes.c_long),
                    ('top', ctypes.c_long),
                    ('right', ctypes.c_long),
                    ('bottom', ctypes.c_long),
                ]

            class POINT(ctypes.Structure):
                _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]

            hwnd = _user32.GetActiveWindow() or _user32.GetForegroundWindow()
            if not hwnd:
                return
            rect = RECT()
            if not _user32.GetClientRect(hwnd, ctypes.byref(rect)):
                return

            w = rect.right - rect.left
            h = rect.bottom - rect.top
            cx = rect.left + w // 2
            cy = rect.top + h // 2
            half_w = max(20, min(120, w // 2 - 80))
            half_h = max(20, min(120, h // 2 - 80))

            tl = POINT(cx - half_w, cy - half_h)
            br = POINT(cx + half_w, cy + half_h)
            center_pt = POINT(cx, cy)
            _user32.ClientToScreen(hwnd, ctypes.byref(tl))
            _user32.ClientToScreen(hwnd, ctypes.byref(br))
            _user32.ClientToScreen(hwnd, ctypes.byref(center_pt))

            screen_rect = RECT(tl.x, tl.y, br.x, br.y)
            _user32.ClipCursor(ctypes.byref(screen_rect))
            _user32.SetCursorPos(center_pt.x, center_pt.y)
        except Exception:
            pass

    def set_relative_mouse_mode(self, enabled: bool) -> None:
        """Enable or disable continuous relative mouse look.

        Idempotent: safe to call every frame.
        """
        if self._relative_mode == enabled:
            return
        self._relative_mode = enabled
        self._last_mouse_pos = None
        self._accum_dx = 0.0
        self._accum_dy = 0.0

        if enabled:
            Window.show_cursor = False
            try:
                if hasattr(Window, 'grab_mouse'):
                    Window.grab_mouse()
            except Exception:
                pass
            self._raw_input_active = self._install_win32_raw_input()
            self._win32_confine_and_center_cursor(True)
        else:
            self._uninstall_win32_raw_input()
            self._raw_input_active = False
            self._win32_confine_and_center_cursor(False)
            Window.show_cursor = True
            try:
                if hasattr(Window, 'ungrab_mouse'):
                    Window.ungrab_mouse()
            except Exception:
                pass

    def is_relative_mouse_mode(self) -> bool:
        """Return True if relative mouse mode is currently active."""
        return self._relative_mode

    def _on_mouse_pos(self, _window, pos: tuple[float, float]) -> None:
        """Update UI mouse position and act as relative fallback when Raw Input is inactive."""
        px, py = float(pos[0]), float(pos[1])
        self._state.mouse_pos = (px, float(Window.height) - py)

        # When Win32 Raw Input is active, deltas come directly from WM_INPUT (zero warp interference)
        if not self._relative_mode or self._raw_input_active:
            self._last_mouse_pos = None
            return

        if self._last_mouse_pos is None:
            self._last_mouse_pos = (px, py)
            return

        dx = px - self._last_mouse_pos[0]
        dy = py - self._last_mouse_pos[1]
        self._last_mouse_pos = (px, py)

        if abs(dx) <= 400.0 and abs(dy) <= 400.0:
            self._accum_dx += dx
            self._accum_dy += dy

    # ------------------------------------------------------------------ #
    #  Pointer pool (touches & mouse buttons)
    # ------------------------------------------------------------------ #

    def _acquire_pointer(self, uid: int) -> Pointer | None:
        """Retrieve an existing active pointer slot by uid or allocate a free one."""
        free_slot = None
        for ptr in self._pointer_pool:
            if ptr.active and ptr.id == uid:
                return ptr
            if not ptr.active and free_slot is None:
                free_slot = ptr
        return free_slot

    def feed_touch_down(self, touch) -> None:
        """Register a touch/mouse press or mouse wheel scroll event."""
        if touch.button in ('scrollup', 'scrolldown'):
            self._buf_scroll_y += 1.0 if touch.button == 'scrollup' else -1.0
            return

        ptr = self._acquire_pointer(touch.uid)
        if not ptr:
            return

        ptr.id = touch.uid
        ptr.x = float(touch.x)
        ptr.y = float(Window.height - touch.y)
        ptr.button = 1 if touch.button == 'right' else 0
        ptr.just_pressed = True
        ptr.just_released = False
        ptr.active = True

        self._state.pointers[touch.uid] = ptr

    def feed_touch_move(self, touch) -> None:
        """Update active pointer position for drag-look and UI interactions."""
        ptr = self._state.pointers.get(touch.uid)
        if ptr:
            ptr.x = float(touch.x)
            ptr.y = float(Window.height - touch.y)

    def feed_touch_up(self, touch) -> None:
        """Mark an active pointer as released for the current frame."""
        ptr = self._state.pointers.get(touch.uid)
        if ptr:
            ptr.x = float(touch.x)
            ptr.y = float(Window.height - touch.y)
            ptr.just_released = True

    # ------------------------------------------------------------------ #
    #  Per-frame snapshot
    # ------------------------------------------------------------------ #

    def poll_state(self) -> InputState:
        """Advance input frame flags and return the current `InputState` snapshot."""
        # 1. Clear single-frame edge flags from the previous tick
        self._state.just_pressed_keys.clear()
        self._state.just_released_keys.clear()

        to_remove: list[int] = []
        for uid, ptr in self._state.pointers.items():
            if ptr.just_released and not getattr(ptr, '_pending_release_consumed', False):
                ptr._pending_release_consumed = True
            elif ptr.just_released:
                to_remove.append(uid)

            if ptr.just_pressed and getattr(ptr, '_pressed_consumed', False):
                ptr.just_pressed = False
                ptr._pressed_consumed = False
            elif ptr.just_pressed:
                ptr._pressed_consumed = True

        for uid in to_remove:
            ptr = self._state.pointers.pop(uid)
            ptr.active = False
            ptr.just_released = False
            ptr._pending_release_consumed = False

        # Синхронизация физического Shift в Win32 (защита от потери WM_KEYUP в SDL2 при комбинациях клавиш)
        if _IS_WIN32:
            shift_phys_down = bool(_user32.GetAsyncKeyState(0x10) & 0x8000)
            if shift_phys_down and 'shift' not in self._state.pressed_keys:
                self._state.pressed_keys.add('shift')
                self._buf_just_pressed_keys.add('shift')
            elif not shift_phys_down and 'shift' in self._state.pressed_keys:
                self._state.pressed_keys.discard('shift')
                self._buf_just_released_keys.add('shift')

        # 2. Flush buffered events into the active state snapshot
        self._state.just_pressed_keys.update(self._buf_just_pressed_keys)
        self._state.just_released_keys.update(self._buf_just_released_keys)
        self._state.scroll_y = self._buf_scroll_y

        # 3. Output accumulated raw sensor delta and keep OS cursor centered
        self._state.mouse_delta = (self._accum_dx, self._accum_dy)
        self._accum_dx = 0.0
        self._accum_dy = 0.0

        if self._relative_mode and self._raw_input_active:
            # Re-applying ClipCursor + SetCursorPos each frame has ZERO effect on WM_INPUT
            # counts while guaranteeing the cursor never touches the Windows taskbar.
            self._win32_confine_and_center_cursor(True)

        self._buf_just_pressed_keys.clear()
        self._buf_just_released_keys.clear()
        self._buf_scroll_y = 0.0

        return self._state


    def _on_window_focus(self, _window, focus: bool) -> None:
        if not focus:
            self._state.pressed_keys.clear()
            self._buf_just_pressed_keys.clear()
            self._buf_just_released_keys.clear()
            self._accum_dx = 0.0
            self._accum_dy = 0.0
            self._last_mouse_pos = None
