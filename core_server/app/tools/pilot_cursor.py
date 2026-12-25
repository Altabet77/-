"""Floating visible Pilot cursor overlay for Samir AI.

Uses a lightweight, DPI-aware, click-through topmost Win32/Tk window that moves
via direct ``SetWindowPos`` calls (only when coordinates actually change) so it
is always visible on top of browsers/apps with zero Tkinter geometry lag.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import logging
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from app.tools import freefall_drop_bridge, freefall_engine

logger = logging.getLogger("samir.tools.pilot_cursor")

_LOCK = threading.Lock()
_READY = threading.Event()
_THREAD: Optional[threading.Thread] = None
_STATE = {
    "visible": False,
    "x": 640.0,
    "y": 400.0,
    "target_x": 640.0,
    "target_y": 400.0,
    "label": "سمير • Pilot",
    "color": "#ff3b2e",
    "pulse": 0.0,
}

# Win32 constants
_GWL_EXSTYLE = -20
_WS_EX_LAYERED = 0x00080000
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_NOACTIVATE = 0x08000000
_HWND_TOPMOST = -1
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_SWP_HIDEWINDOW = 0x0080
_KEY_COLOR = "#010203"

# Hotspot offset inside the 260x100 canvas (arrow tip is at (24, 24))
_TIP_X = 24
_TIP_Y = 24
_WIN_W = 260
_WIN_H = 100


def _ensure_tcl_paths() -> None:
    """Fix Tcl/Tk library env vars if launched from a wrapper or invalid path."""
    tcl_root = Path(sys.base_prefix) / "tcl"
    tcl_lib = os.environ.get("TCL_LIBRARY", "")
    if not tcl_lib or not (Path(tcl_lib) / "init.tcl").exists():
        cand = tcl_root / "tcl8.6"
        if cand.exists():
            os.environ["TCL_LIBRARY"] = str(cand)
        else:
            os.environ.pop("TCL_LIBRARY", None)
    tk_lib = os.environ.get("TK_LIBRARY", "")
    if not tk_lib or not (Path(tk_lib) / "tk.tcl").exists():
        cand_tk = tcl_root / "tk8.6"
        if cand_tk.exists():
            os.environ["TK_LIBRARY"] = str(cand_tk)
        else:
            os.environ.pop("TK_LIBRARY", None)


def _cursor_pos() -> tuple[int, int]:
    """Fast Win32 cursor position lookup (no pyautogui overhead)."""
    pt = wintypes.POINT()
    if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
        return int(pt.x), int(pt.y)
    return 640, 400


def _screen_size() -> tuple[int, int]:
    u32 = ctypes.windll.user32
    return int(u32.GetSystemMetrics(0)) or 1920, int(u32.GetSystemMetrics(1)) or 1080


def _top_hwnd(tk_root) -> int:
    user32 = ctypes.windll.user32
    wid = int(tk_root.winfo_id())
    # GA_ROOT = 2 returns the real top-level HWND for overrideredirect windows on Windows
    anc = int(user32.GetAncestor(wid, 2))
    return anc or int(user32.GetParent(wid)) or wid


def _configure_hwnd(hwnd: int) -> None:
    try:
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        user32.SetWindowLongW(
            hwnd,
            _GWL_EXSTYLE,
            style | _WS_EX_LAYERED | _WS_EX_TRANSPARENT | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE,
        )
        # Explicitly apply LWA_COLORKEY (0x01) for #010203 (BGR: 0x00030201) so Windows 10/11
        # never leaves the layered window at alpha=0 after SetWindowLongW/deiconify.
        user32.SetLayeredWindowAttributes(hwnd, 0x00030201, 255, 0x01)
        user32.SetWindowPos(
            hwnd,
            _HWND_TOPMOST,
            0,
            0,
            0,
            0,
            _SWP_NOSIZE | _SWP_NOMOVE | _SWP_NOACTIVATE,
        )
    except Exception as exc:
        logger.debug("configure_hwnd failed: %s", exc)


def _overlay_loop() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    _ensure_tcl_paths()
    import tkinter as tk

    try:
        root = tk.Tk()
    except Exception as exc:
        logger.error("Pilot cursor Tk init failed: %s", exc)
        _READY.set()
        return

    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", _KEY_COLOR)
    root.configure(bg=_KEY_COLOR)
    root.geometry(f"{_WIN_W}x{_WIN_H}+600+360")
    root.withdraw()

    canvas = tk.Canvas(
        root, width=_WIN_W, height=_WIN_H, bg=_KEY_COLOR, highlightthickness=0, bd=0
    )
    canvas.pack()

    # Outer glowing Freefall halo + click pulse ring centered at tip (_TIP_X, _TIP_Y)
    halo = canvas.create_oval(
        _TIP_X - 16, _TIP_Y - 16, _TIP_X + 16, _TIP_Y + 16, outline="#00d4ff", width=2
    )
    ring = canvas.create_oval(
        _TIP_X - 20, _TIP_Y - 20, _TIP_X + 20, _TIP_Y + 20,
        outline="#00d4ff", width=3, state="hidden",
    )

    # Sleek high-contrast Freefall companion arrow whose tip sits exactly at (_TIP_X, _TIP_Y)
    arrow = canvas.create_polygon(
        _TIP_X, _TIP_Y,
        _TIP_X, _TIP_Y + 34,
        _TIP_X + 9, _TIP_Y + 25,
        _TIP_X + 17, _TIP_Y + 40,
        _TIP_X + 23, _TIP_Y + 37,
        _TIP_X + 15, _TIP_Y + 22,
        _TIP_X + 27, _TIP_Y + 22,
        fill="#00d4ff", outline="#ffffff", width=2,
    )

    # Floating label pill next to the arrow
    pill = canvas.create_rectangle(
        _TIP_X + 30, _TIP_Y + 6, _WIN_W - 6, _TIP_Y + 36,
        fill="#0b1220", outline="#00d4ff", width=2,
    )
    txt = canvas.create_text(
        (_TIP_X + 30 + _WIN_W - 6) // 2, _TIP_Y + 21,
        text="Freefall • سمير", fill="#ffffff", font=("Segoe UI", 10, "bold"),
    )

    root.update_idletasks()
    hwnd = _top_hwnd(root)
    _configure_hwnd(hwnd)
    _READY.set()

    user32 = ctypes.windll.user32
    showing = False
    last_gx = -9999
    last_gy = -9999
    last_label = ""
    last_color = ""
    last_pulse_visible = False
    topmost_tick = 0

    def tick() -> None:
        nonlocal showing, hwnd, last_gx, last_gy, last_label, last_color, last_pulse_visible, topmost_tick
        with _LOCK:
            vis = _STATE["visible"]
            tx, ty = _STATE["target_x"], _STATE["target_y"]
            x, y = _STATE["x"], _STATE["y"]
            dx, dy = tx - x, ty - y
            if abs(dx) > 0.5 or abs(dy) > 0.5:
                x += dx * 0.65
                y += dy * 0.65
                if abs(tx - x) < 1.0 and abs(ty - y) < 1.0:
                    x, y = tx, ty
                _STATE["x"], _STATE["y"] = x, y
            label = _STATE["label"]
            color = _STATE["color"]
            p = _STATE["pulse"]
            if p > 0:
                _STATE["pulse"] = max(0.0, p - 0.12)

        if vis and not showing:
            root.deiconify()
            root.update_idletasks()
            hwnd = _top_hwnd(root)
            _configure_hwnd(hwnd)
            gx = max(-_TIP_X, int(x) - _TIP_X)
            gy = max(-_TIP_Y, int(y) - _TIP_Y)
            user32.SetWindowPos(
                hwnd, _HWND_TOPMOST, gx, gy, 0, 0,
                _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
            )
            last_gx, last_gy = gx, gy
            showing = True
            topmost_tick = 0
        elif not vis and showing:
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                _SWP_NOSIZE | _SWP_NOMOVE | _SWP_NOACTIVATE | _SWP_HIDEWINDOW,
            )
            root.withdraw()
            showing = False
            last_gx, last_gy = -9999, -9999

        if vis:
            gx = max(-_TIP_X, int(x) - _TIP_X)
            gy = max(-_TIP_Y, int(y) - _TIP_Y)
            topmost_tick += 1
            # Move via direct Win32 SetWindowPos ONLY when position actually changed (zero Tk geometry lag)
            if gx != last_gx or gy != last_gy or topmost_tick >= 60:
                user32.SetWindowPos(
                    hwnd, _HWND_TOPMOST, gx, gy, 0, 0,
                    _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
                )
                last_gx, last_gy = gx, gy
                if topmost_tick >= 60:
                    topmost_tick = 0

            # Update canvas attributes ONLY when changed to eliminate Tk redraw lag
            if color != last_color:
                canvas.itemconfig(arrow, fill=color)
                canvas.itemconfig(halo, outline=color)
                canvas.itemconfig(pill, outline=color)
                last_color = color
            short_lbl = (label or "سمير • Pilot")[:24]
            if short_lbl != last_label:
                canvas.itemconfig(txt, text=short_lbl)
                last_label = short_lbl

            if p > 0:
                r = 10 + (1.0 - p) * 22
                canvas.coords(ring, _TIP_X - r, _TIP_Y - r, _TIP_X + r, _TIP_Y + r)
                canvas.itemconfig(ring, state="normal", outline=color)
                last_pulse_visible = True
            elif last_pulse_visible:
                canvas.itemconfig(ring, state="hidden")
                last_pulse_visible = False

        # Fast 16ms tick when visible (~60fps), relaxed 100ms when hidden (0% CPU)
        root.after(16 if vis else 100, tick)

    root.after(16, tick)
    try:
        root.mainloop()
    except Exception as exc:
        logger.error("Pilot cursor mainloop exited: %s", exc)


def ensure_started() -> None:
    global _THREAD
    if _THREAD is None or not _THREAD.is_alive():
        _READY.clear()
        _THREAD = threading.Thread(
            target=_overlay_loop, name="samir-pilot-cursor", daemon=True
        )
        _THREAD.start()
        _READY.wait(timeout=2.5)


def _color_to_drop_state(color: str, label: str = "") -> str:
    low = (label or "").lower()
    if "استماع" in low or "listen" in low:
        return "listening"
    if "تفكير" in low or "think" in low:
        return "thinking"
    if "جاهز" in low or "تم" in low or "done" in low or color == "#2ecc71":
        return "done"
    if "توقف" in low or "موقف" in low or "pause" in low or "انتظار" in low or color == "#f5b041":
        return "waiting"
    if "خطأ" in low or "error" in low:
        return "error"
    return "working"


def show(label: str = "سمير • وضع الطيار", color: str = "#ff3b2e") -> None:
    """Show Samir's OWN virtual cursor (prefers native Rust Freefall Drop when built)."""
    if freefall_drop_bridge.is_available():
        if freefall_drop_bridge.show(_color_to_drop_state(color, label)):
            return
    ensure_started()
    w, h = _screen_size()
    with _LOCK:
        if not _STATE["visible"]:
            # Start near center-right if first show (independent of user's pointer)
            if _STATE["x"] <= 10 or _STATE["x"] >= w - 10:
                _STATE["x"] = _STATE["target_x"] = float(w * 0.55)
            if _STATE["y"] <= 10 or _STATE["y"] >= h - 10:
                _STATE["y"] = _STATE["target_y"] = float(h * 0.45)
        _STATE["visible"] = True
        _STATE["label"] = label
        _STATE["color"] = color


def hide() -> None:
    if freefall_drop_bridge.is_available():
        freefall_drop_bridge.hide()
    with _LOCK:
        _STATE["visible"] = False


def move_to(
    x: float,
    y: float,
    label: str = "",
    color: str = "#ff3b2e",
    wait_s: float = 0.05,
) -> None:
    if freefall_drop_bridge.is_available():
        if freefall_drop_bridge.fly(x, y, _color_to_drop_state(color, label)):
            if wait_s > 0:
                time.sleep(wait_s)
            return
    ensure_started()
    with _LOCK:
        _STATE["visible"] = True
        _STATE["target_x"] = float(x)
        _STATE["target_y"] = float(y)
        _STATE["color"] = color
        if label:
            _STATE["label"] = label
    if wait_s > 0:
        time.sleep(wait_s)


def pulse(label: str = "", color: str = "#00d4ff") -> None:
    if freefall_drop_bridge.is_available():
        if freefall_drop_bridge.set_state(_color_to_drop_state(color, label)):
            return
    ensure_started()
    with _LOCK:
        _STATE["visible"] = True
        _STATE["pulse"] = 1.0
        _STATE["color"] = color
        if label:
            _STATE["label"] = label


def glide_mouse(
    x: int,
    y: int,
    label: str = "سمير • يتحرك",
    color: str = "#ff3b2e",
) -> None:
    """Visibly glide ONLY Samir's own companion (native Rust Freefall Drop preferred)."""
    if freefall_drop_bridge.is_available():
        if freefall_drop_bridge.fly(x, y, _color_to_drop_state(color, label)):
            time.sleep(0.28)
            return
    ensure_started()
    with _LOCK:
        cur_x, cur_y = float(_STATE["x"]), float(_STATE["y"])
        _STATE["visible"] = True
        _STATE["color"] = color
        _STATE["label"] = label

    dist = math.hypot(x - cur_x, y - cur_y)
    steps = max(8, min(16, int(dist / 65)))
    duration = max(0.12, min(0.28, dist / 2800.0))
    dt = duration / steps

    for i in range(1, steps + 1):
        t = i / steps
        e = 1.0 - (1.0 - t) ** 3
        nx = cur_x + (x - cur_x) * e
        ny = cur_y + (y - cur_y) * e
        with _LOCK:
            _STATE["visible"] = True
            _STATE["x"], _STATE["y"] = nx, ny
            _STATE["target_x"], _STATE["target_y"] = nx, ny
        time.sleep(dt)


def _send_mouse_event(flags: int) -> None:
    """Legacy shim kept for compatibility; prefers Freefall tagged SendInput."""
    backend = freefall_engine.get_backend()
    if backend.available:
        backend._dispatch([backend._mouse_input(flags)])


def start_interrupt_monitor() -> bool:
    """Start Freefall's double-Esc kill switch & user-yield hooks."""
    return freefall_engine.get_interrupt_monitor().start()


def is_killed() -> bool:
    return freefall_engine.get_interrupt_monitor().killed


def reset_kill_switch() -> None:
    freefall_engine.get_interrupt_monitor().reset_kill()


def virtual_click(x: int, y: int, button: str = "left", double: bool = False, label: str = "سمير • نقر") -> None:
    """Glide Samir's companion indicator and click via Freefall's tagged DPI-aware SendInput backend."""
    if is_killed():
        logger.info("Freefall kill switch active — skipping virtual_click.")
        return
    color = "#f5b041" if button == "right" else "#ff3b2e"
    glide_mouse(x, y, label=label, color=color)
    pulse(label=label, color="#00d4ff" if button != "right" else "#f5b041")
    freefall_engine.get_backend().click(x, y, button=button, double=double, restore_cursor=True)


def virtual_drag(sx: int, sy: int, ex: int, ey: int) -> None:
    """Glide Samir's companion indicator and drag via Freefall's tagged DPI-aware SendInput backend."""
    if is_killed():
        logger.info("Freefall kill switch active — skipping virtual_drag.")
        return
    glide_mouse(sx, sy, label="سمير • سحب", color="#f5b041")
    pulse(label="سحب", color="#f5b041")
    glide_mouse(ex, ey, label="سمير • إفلات", color="#2ecc71")
    freefall_engine.get_backend().drag(sx, sy, ex, ey, steps=12, restore_cursor=True)
    pulse(label="تم الإفلات", color="#2ecc71")


def virtual_scroll(dy: int = -3, dx: int = 0, x: Optional[int] = None, y: Optional[int] = None) -> None:
    """Scroll via Freefall's tagged SendInput wheel events."""
    if is_killed():
        return
    pulse(label="سمير • تمرير", color="#00d4ff")
    freefall_engine.get_backend().scroll(dy=dy, dx=dx, x=x, y=y)


def freefall_status() -> dict:
    return freefall_engine.get_status()


def demo_glide() -> None:
    """Visible demo of Samir's Freefall companion cursor — the user's real mouse never moves."""
    w, h = _screen_size()
    cx, cy = w // 2, h // 2
    show("Freefall • سمير", "#00d4ff")
    glide_mouse(cx - 240, cy - 110, label="Freefall • يتحرك", color="#00d4ff")
    pulse("نقر SendInput", "#38bdf8")
    time.sleep(0.35)
    glide_mouse(cx + 240, cy - 60, label="Freefall • مستقل", color="#6366f1")
    time.sleep(0.28)
    glide_mouse(cx, cy + 120, label="جاهز ✓", color="#2ecc71")
    pulse("جاهز ✓", "#2ecc71")
    time.sleep(0.55)
