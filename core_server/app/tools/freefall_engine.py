"""
Freefall Windows Input Engine integrated into Samir AI.
Ported cleanly from https://github.com/walidboulanouar/freefall (MIT License):
- Per-monitor DPI awareness v2 (zero coordinate drift on 125%/150%/175% scaling)
- Win32 SendInput mouse/keyboard injection with OUR_TAG = 0x05C7D1FE in dwExtraInfo
- Multi-monitor virtual screen normalization (0..65535)
- Listen-only WH_KEYBOARD_LL + WH_MOUSE_LL interrupt hooks:
  * Ignores Samir's own tagged events
  * Double-Esc kill switch (2x Esc within 1.0s stops automation immediately)
  * Detects real user mouse/keyboard input so Samir yields to the user
- Instant ~1ms command grammar (Arabic & English) before any LLM call

Zero extra Python dependencies (pure ctypes Win32).
"""
from __future__ import annotations

import ctypes
import logging
import re
import sys
import threading
import time
from ctypes import wintypes
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("samir.tools.freefall")

# Matches Freefall's src/freefall/_win32.py tag constant
OUR_TAG = 0x05C7D1FE

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

WHEEL_DELTA = 120
TYPE_GAP_S = 0.015

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
WM_QUIT = 0x0012
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_RBUTTONDOWN = 0x0204
WM_MBUTTONDOWN = 0x0207
WM_MOUSEWHEEL = 0x020A
WM_XBUTTONDOWN = 0x020B
WM_MOUSEHWHEEL = 0x020E
VK_ESCAPE = 0x1B

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t

_DPI_AWARE = False


def ensure_dpi_aware() -> bool:
    """Put the process in per-monitor DPI-aware v2 mode once (Windows only)."""
    global _DPI_AWARE
    if _DPI_AWARE:
        return True
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        set_ctx = getattr(user32, "SetProcessDpiAwarenessContext", None)
        if set_ctx and set_ctx(ctypes.c_void_p(-4)):
            _DPI_AWARE = True
            return True
    except Exception:
        pass
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        if shcore.SetProcessDpiAwareness(2) == 0:
            _DPI_AWARE = True
            return True
        current = ctypes.c_int()
        if shcore.GetProcessDpiAwareness(None, ctypes.byref(current)) == 0 and current.value in (1, 2):
            _DPI_AWARE = True
            return True
    except Exception:
        pass
    return _DPI_AWARE


if sys.platform == "win32":
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("vkCode", wintypes.DWORD),
            ("scanCode", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("pt", wintypes.POINT),
            ("mouseData", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


VK_NAMES: Dict[str, int] = {ch: ord(ch.upper()) for ch in "abcdefghijklmnopqrstuvwxyz"}
VK_NAMES.update({ch: ord(ch) for ch in "0123456789"})
VK_NAMES.update({
    "=": 0xBB, "+": 0xBB, "-": 0xBD, "[": 0xDB, "]": 0xDD, "'": 0xDE,
    ";": 0xBA, "\\": 0xDC, ",": 0xBC, "/": 0xBF, ".": 0xBE, "`": 0xC0,
    "return": 0x0D, "enter": 0x0D, "tab": 0x09, "space": 0x20,
    "delete": 0x08, "backspace": 0x08, "escape": 0x1B, "esc": 0x1B,
    "forwarddelete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "capslock": 0x14,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "volumeup": 0xAF, "volumedown": 0xAE, "mute": 0xAD,
    "cmd": 0x5B, "win": 0x5B, "shift": 0xA0, "option": 0xA4, "alt": 0xA4,
    "control": 0xA2, "ctrl": 0xA2,
    "rightcmd": 0x5C, "rightshift": 0xA1, "rightoption": 0xA5, "rightcontrol": 0xA3,
})

EXTENDED_VKS = frozenset({
    0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28,
    0x90, 0x2C, 0x91, 0x5B, 0x5C, 0xA3, 0xA5,
})

BUTTON_DOWN = {"left": MOUSEEVENTF_LEFTDOWN, "right": MOUSEEVENTF_RIGHTDOWN, "middle": MOUSEEVENTF_MIDDLEDOWN}
BUTTON_UP = {"left": MOUSEEVENTF_LEFTUP, "right": MOUSEEVENTF_RIGHTUP, "middle": MOUSEEVENTF_MIDDLEUP}


def normalize_absolute(x: float, y: float, left: int, top: int, width: int, height: int) -> Tuple[int, int]:
    """Convert virtual-screen pixel coordinates to SendInput ABSOLUTE 0..65535."""
    def _axis(val: float, origin: int, span: int) -> int:
        if span <= 1:
            return 0
        return max(0, min(65535, int(round((val - origin) * 65535 / (span - 1)))))
    return _axis(x, left, width), _axis(y, top, height)


class FreefallWindowsBackend:
    """Freefall's tagged Win32 SendInput mouse & keyboard backend."""
    name = "freefall-sendinput"
    max_type_chars = 1_000

    def __init__(self) -> None:
        self.available = sys.platform == "win32"
        self.dpi_aware = ensure_dpi_aware()
        self._user32 = None
        if self.available:
            self._user32 = ctypes.WinDLL("user32", use_last_error=True)
            self._user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
            self._user32.SendInput.restype = wintypes.UINT

    def _mouse_input(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> "INPUT":
        inp = INPUT()
        inp.type = INPUT_MOUSE
        inp.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, OUR_TAG)
        return inp

    def _key_input(self, vk: int = 0, scan: int = 0, flags: int = 0) -> "INPUT":
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.ki = KEYBDINPUT(vk, scan, flags, 0, OUR_TAG)
        return inp

    def _dispatch(self, inputs: list) -> None:
        if not self.available or not inputs:
            return
        arr = (INPUT * len(inputs))(*inputs)
        sent = self._user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        if sent != len(inputs):
            err = ctypes.get_last_error()
            raise OSError(
                err or 1,
                f"Freefall SendInput failed ({sent}/{len(inputs)} events); target window may be elevated (UIPI).",
            )

    def virtual_screen(self) -> Tuple[int, int, int, int]:
        if not self.available:
            return (0, 0, 1920, 1080)
        m = self._user32.GetSystemMetrics
        return (m(SM_XVIRTUALSCREEN), m(SM_YVIRTUALSCREEN), m(SM_CXVIRTUALSCREEN), m(SM_CYVIRTUALSCREEN))

    def cursor_pos(self) -> Tuple[int, int]:
        if not self.available:
            return (640, 400)
        pt = wintypes.POINT()
        if self._user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
        return (640, 400)

    def _move_inputs(self, x: float, y: float) -> list:
        left, top, width, height = self.virtual_screen()
        nx, ny = normalize_absolute(x, y, left, top, width, height)
        return [self._mouse_input(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny)]

    def _vk_inputs(self, vk: int, up: bool) -> list:
        scan = int(self._user32.MapVirtualKeyW(vk, 0)) & 0xFF
        flags = KEYEVENTF_KEYUP if up else 0
        if vk in EXTENDED_VKS:
            flags |= KEYEVENTF_EXTENDEDKEY
        return [self._key_input(vk=vk, scan=scan, flags=flags)]

    def move(self, x: float, y: float) -> None:
        self._dispatch(self._move_inputs(x, y))

    def click(
        self,
        x: float,
        y: float,
        button: str = "left",
        double: bool = False,
        restore_cursor: bool = True,
    ) -> None:
        if not self.available:
            return
        btn = (button or "left").lower()
        if btn not in BUTTON_DOWN:
            raise ValueError(f"Unknown mouse button: {button!r}")
        orig_x, orig_y = self.cursor_pos()
        try:
            seq = self._move_inputs(x, y)
            seq.append(self._mouse_input(BUTTON_DOWN[btn]))
            seq.append(self._mouse_input(BUTTON_UP[btn]))
            self._dispatch(seq)
            if double:
                time.sleep(0.05)
                self._dispatch([
                    self._mouse_input(BUTTON_DOWN[btn]),
                    self._mouse_input(BUTTON_UP[btn]),
                ])
        finally:
            if restore_cursor:
                self._dispatch(self._move_inputs(orig_x, orig_y))

    def drag(
        self,
        sx: float,
        sy: float,
        ex: float,
        ey: float,
        steps: int = 12,
        restore_cursor: bool = True,
    ) -> None:
        if not self.available:
            return
        orig_x, orig_y = self.cursor_pos()
        try:
            self._dispatch(self._move_inputs(sx, sy) + [self._mouse_input(MOUSEEVENTF_LEFTDOWN)])
            time.sleep(0.04)
            n = max(2, int(steps))
            for i in range(1, n + 1):
                t = i / n
                ix = sx + (ex - sx) * t
                iy = sy + (ey - sy) * t
                self._dispatch(self._move_inputs(ix, iy))
                time.sleep(0.012)
            self._dispatch([self._mouse_input(MOUSEEVENTF_LEFTUP)])
        finally:
            if restore_cursor:
                self._dispatch(self._move_inputs(orig_x, orig_y))

    def scroll(
        self,
        dy: int = 0,
        dx: int = 0,
        x: Optional[float] = None,
        y: Optional[float] = None,
    ) -> None:
        if not self.available:
            return
        inputs: list = []
        if x is not None and y is not None:
            inputs.extend(self._move_inputs(x, y))
        if dy:
            inputs.append(self._mouse_input(MOUSEEVENTF_WHEEL, data=int(dy) * WHEEL_DELTA))
        if dx:
            inputs.append(self._mouse_input(MOUSEEVENTF_HWHEEL, data=-int(dx) * WHEEL_DELTA))
        self._dispatch(inputs)

    def press_combo(self, keys: List[str]) -> None:
        if not self.available or not keys:
            return
        vks: List[int] = []
        for k in keys:
            vk = VK_NAMES.get(str(k).strip().lower())
            if vk is None:
                raise ValueError(f"Unsupported key on Windows: {k!r}")
            vks.append(vk)
        seq: list = []
        for vk in vks:
            seq.extend(self._vk_inputs(vk, up=False))
        for vk in reversed(vks):
            seq.extend(self._vk_inputs(vk, up=True))
        self._dispatch(seq)

    def type_text(self, text: str) -> None:
        if not self.available or not text:
            return
        clean = str(text).replace("\r\n", "\n")[: self.max_type_chars]
        for idx, ch in enumerate(clean):
            if idx:
                time.sleep(TYPE_GAP_S)
            if ch in ("\n", "\r"):
                self._dispatch(self._vk_inputs(VK_NAMES["return"], False) + self._vk_inputs(VK_NAMES["return"], True))
            elif ch == "\t":
                self._dispatch(self._vk_inputs(VK_NAMES["tab"], False) + self._vk_inputs(VK_NAMES["tab"], True))
            else:
                units = ch.encode("utf-16-le")
                seq: list = []
                for i in range(0, len(units), 2):
                    cu = units[i] | (units[i + 1] << 8)
                    seq.append(self._key_input(scan=cu, flags=KEYEVENTF_UNICODE))
                    seq.append(self._key_input(scan=cu, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
                self._dispatch(seq)


class FreefallInterruptMonitor:
    """
    Listen-only WH_KEYBOARD_LL + WH_MOUSE_LL monitor (Freefall interrupt_win.py):
    - Ignores Samir's own events stamped with OUR_TAG
    - Double-Esc within 1.0s triggers killed=True
    - Real user mouse/keyboard input records last_user_input_at so Samir yields cleanly
    """

    def __init__(self, on_kill: Optional[Callable[[], None]] = None) -> None:
        self._on_kill = on_kill
        self._thread: Optional[threading.Thread] = None
        self._hook_thread_id: Optional[int] = None
        self._ready = threading.Event()
        self.error: str = ""
        self.killed: bool = False
        self.last_user_input_at: float = 0.0
        self._last_esc_at: float = 0.0

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._hook_thread_id)

    def reset_kill(self) -> None:
        self.killed = False
        self._last_esc_at = 0.0

    def handle(self, kind: str, keycode: Optional[int], tagged: bool) -> None:
        if tagged:
            return
        now = time.time()
        self.last_user_input_at = now
        if kind == "key_down" and keycode == VK_ESCAPE:
            if (now - self._last_esc_at) <= 1.0:
                self.killed = True
                logger.warning("Freefall double-Esc kill switch triggered by user!")
                if self._on_kill:
                    try:
                        self._on_kill()
                    except Exception:
                        pass
            self._last_esc_at = now

    def start(self) -> bool:
        if sys.platform != "win32" or self.is_running():
            return self.is_running()
        self.error = ""
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="FreefallInterruptHook")
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self.is_running()

    def stop(self) -> None:
        if sys.platform != "win32" or not self._hook_thread_id:
            return
        try:
            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.PostThreadMessageW(int(self._hook_thread_id), WM_QUIT, 0, 0)
            if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread():
                self._thread.join(timeout=1.5)
        except Exception:
            pass
        self._hook_thread_id = None

    def _run_loop(self) -> None:
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
        u32.SetWindowsHookExW.restype = wintypes.HANDLE
        u32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
        u32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u32.CallNextHookEx.restype = LRESULT
        u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        k32.GetCurrentThreadId.restype = wintypes.DWORD
        k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k32.GetModuleHandleW.restype = wintypes.HANDLE

        msg = wintypes.MSG()
        u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        mouse_msgs = {
            WM_MOUSEMOVE: "mouse_move", WM_LBUTTONDOWN: "mouse_down",
            WM_RBUTTONDOWN: "mouse_down", WM_MBUTTONDOWN: "mouse_down",
            WM_MOUSEWHEEL: "scroll", WM_MOUSEHWHEEL: "scroll", WM_XBUTTONDOWN: "mouse_down",
        }

        def _kb(n_code, wparam, lparam):
            if n_code >= 0 and int(wparam) in (WM_KEYDOWN, WM_SYSKEYDOWN):
                try:
                    info = KBDLLHOOKSTRUCT.from_address(int(lparam))
                    self.handle("key_down", int(info.vkCode), int(info.dwExtraInfo) == OUR_TAG)
                except Exception:
                    pass
            return u32.CallNextHookEx(None, n_code, wparam, lparam)

        def _ms(n_code, wparam, lparam):
            if n_code >= 0:
                kind = mouse_msgs.get(int(wparam))
                if kind:
                    try:
                        info = MSLLHOOKSTRUCT.from_address(int(lparam))
                        self.handle(kind, None, int(info.dwExtraInfo) == OUR_TAG)
                    except Exception:
                        pass
            return u32.CallNextHookEx(None, n_code, wparam, lparam)

        kb_cb = HOOKPROC(_kb)
        ms_cb = HOOKPROC(_ms)
        hmod = k32.GetModuleHandleW(None)
        h_kb = u32.SetWindowsHookExW(WH_KEYBOARD_LL, kb_cb, hmod, 0)
        if not h_kb:
            self.error = f"WH_KEYBOARD_LL failed ({ctypes.get_last_error()})"
            self._ready.set()
            return
        h_ms = u32.SetWindowsHookExW(WH_MOUSE_LL, ms_cb, hmod, 0)
        if not h_ms:
            u32.UnhookWindowsHookEx(h_kb)
            self.error = f"WH_MOUSE_LL failed ({ctypes.get_last_error()})"
            self._ready.set()
            return

        self._hook_thread_id = int(k32.GetCurrentThreadId())
        self._ready.set()
        try:
            while True:
                ret = u32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
        finally:
            u32.UnhookWindowsHookEx(h_kb)
            u32.UnhookWindowsHookEx(h_ms)
            self._hook_thread_id = None


def match_instant_command(text: str) -> Optional[Dict[str, Any]]:
    """
    Freefall-style instant command matcher (~1ms, zero LLM call).
    Supports English & Arabic quick desktop commands.
    """
    s = re.sub(r"\s+", " ", (text or "").strip()).lower()
    if not s:
        return None
    if re.match(r"^(scroll down|انزل تحت|انزل|نزل تحت|مرر لتحت|مرر لاسفل|مرر لأسفل)$", s):
        return {"action": "scroll", "dy": -3}
    if re.match(r"^(scroll up|اطلع فوق|اطلع|ارفع فوق|مرر لفوق|مرر لاعلى|مرر لأعلى)$", s):
        return {"action": "scroll", "dy": 3}
    if re.match(r"^(page down|صفحة لتحت|الصفحة اللي بعدها)$", s):
        return {"action": "press", "keys": ["pagedown"]}
    if re.match(r"^(page up|صفحة لفوق|الصفحة اللي قبلها)$", s):
        return {"action": "press", "keys": ["pageup"]}
    if re.match(r"^(next tab|التبويب اللي بعده|التبويب التالي|تاب جديد)$", s):
        return {"action": "press", "keys": ["control", "tab"]}
    if re.match(r"^(previous tab|prev tab|التبويب اللي قبله|التبويب السابق)$", s):
        return {"action": "press", "keys": ["control", "shift", "tab"]}
    if re.match(r"^(new tab|افتح تبويب جديد|تبويب جديد)$", s):
        return {"action": "press", "keys": ["control", "t"]}
    if re.match(r"^(zoom in|كبر|كبّر|تكبير)$", s):
        return {"action": "press", "keys": ["control", "="]}
    if re.match(r"^(zoom out|صغر|صغّر|تصغير)$", s):
        return {"action": "press", "keys": ["control", "-"]}
    if re.match(r"^(undo|تراجع|ارجع خطوة)$", s):
        return {"action": "press", "keys": ["control", "z"]}
    if re.match(r"^(reload|refresh|تحديث|حدث الصفحة|اعادة تحميل)$", s):
        return {"action": "press", "keys": ["control", "r"]}
    if re.match(r"^(go back|back|رجوع|ارجع)$", s):
        return {"action": "press", "keys": ["alt", "left"]}
    if re.match(r"^(go forward|forward|للأمام|تقدم)$", s):
        return {"action": "press", "keys": ["alt", "right"]}
    if re.match(r"^(double click|دبل كليك|نقرتين)$", s):
        return {"action": "click", "button": "left", "double": True}
    if re.match(r"^(right click|كليك يمين|زر يمين)$", s):
        return {"action": "click", "button": "right", "double": False}
    if re.match(r"^(click|اضغط|انقر|كليك)$", s):
        return {"action": "click", "button": "left", "double": False}
    return None


_BACKEND: Optional[FreefallWindowsBackend] = None
_MONITOR: Optional[FreefallInterruptMonitor] = None


def get_backend() -> FreefallWindowsBackend:
    global _BACKEND
    if _BACKEND is None:
        _BACKEND = FreefallWindowsBackend()
    return _BACKEND


def get_interrupt_monitor() -> FreefallInterruptMonitor:
    global _MONITOR
    if _MONITOR is None:
        _MONITOR = FreefallInterruptMonitor()
    return _MONITOR


def get_status() -> Dict[str, Any]:
    b = get_backend()
    m = get_interrupt_monitor()
    return {
        "engine": b.name,
        "available": b.available,
        "dpi_aware": b.dpi_aware,
        "event_tag": f"0x{OUR_TAG:08X}",
        "hook_running": m.is_running(),
        "hook_error": m.error,
        "kill_switch_active": m.killed,
        "last_user_input_at": m.last_user_input_at,
        "virtual_screen": b.virtual_screen(),
    }
