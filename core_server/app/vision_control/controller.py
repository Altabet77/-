"""Unified Win32 computer controller for Samir Vision & Control.

Supports mouse move/click/double/right/drag, Arabic-safe UTF-16LE clipboard typing,
hardware virtual-key hotkeys, media/volume controls, scrolling, and window management.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import re
import subprocess
import time
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

from app.tools import pilot_cursor

_APP_ALIASES: Dict[str, str] = {
    "calculator": "calc.exe",
    "الآلة الحاسبة": "calc.exe",
    "حاسبة": "calc.exe",
    "notepad": "notepad.exe",
    "المفكرة": "notepad.exe",
    "مفكرة": "notepad.exe",
    "explorer": "explorer.exe",
    "المستكشف": "explorer.exe",
    "ملفات": "explorer.exe",
    "settings": "ms-settings:",
    "الإعدادات": "ms-settings:",
    "chrome": "chrome",
    "كروم": "chrome",
    "edge": "msedge",
    "ايدج": "msedge",
    "browser": "https://www.google.com",
    "المتصفح": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "يوتيوب": "https://www.youtube.com",
    "google": "https://www.google.com",
    "جوجل": "https://www.google.com",
    "discord": "discord://",
    "ديسكورد": "discord://",
    "دسكورد": "discord://",
}


def screen_size() -> tuple[int, int]:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    u32 = ctypes.windll.user32
    return int(u32.GetSystemMetrics(0)) or 1360, int(u32.GetSystemMetrics(1)) or 768


def set_clipboard_unicode(text: str) -> None:
    """Fast pure-Win32 UTF-16LE clipboard writer (100% Arabic-safe, no PowerShell)."""
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    k32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    k32.GlobalAlloc.restype = wt.HGLOBAL
    k32.GlobalLock.argtypes = [wt.HGLOBAL]
    k32.GlobalLock.restype = wt.LPVOID
    k32.GlobalUnlock.argtypes = [wt.HGLOBAL]
    u32.OpenClipboard.argtypes = [wt.HWND]
    u32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]

    data = (text + "\0").encode("utf-16-le")
    for _ in range(5):
        if u32.OpenClipboard(None):
            try:
                u32.EmptyClipboard()
                hmem = k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
                if not hmem:
                    raise MemoryError("GlobalAlloc failed")
                ptr = k32.GlobalLock(hmem)
                try:
                    ctypes.memmove(ptr, data, len(data))
                finally:
                    k32.GlobalUnlock(hmem)
                u32.SetClipboardData(CF_UNICODETEXT, hmem)
                return
            finally:
                u32.CloseClipboard()
        time.sleep(0.04)
    raise RuntimeError("تعذّر الوصول إلى حافظة Windows.")


def press_vk(vk: int, times: int = 1, gap: float = 0.04) -> None:
    u32 = ctypes.windll.user32
    for _ in range(max(1, min(20, int(times)))):
        u32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
        u32.keybd_event(vk, 0, 0x0002, 0)
        if times > 1:
            time.sleep(gap)


def send_hotkey_vk(*vks: int) -> None:
    u32 = ctypes.windll.user32
    for vk in vks:
        u32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
    for vk in reversed(vks):
        u32.keybd_event(vk, 0, 0x0002, 0)
        time.sleep(0.02)


def type_text(text: str) -> None:
    set_clipboard_unicode(text)
    time.sleep(0.06)
    send_hotkey_vk(0x11, 0x56)  # Hardware Ctrl+V (Arabic/English layout safe)
    time.sleep(0.05)


def open_target(target: str) -> str:
    t = (target or "").strip()
    mapped = _APP_ALIASES.get(t.lower()) or _APP_ALIASES.get(t)
    dest = mapped or t
    if dest.startswith(("http://", "https://")):
        webbrowser.open(dest)
        return f"فتح الموقع: {dest}"
    try:
        os.startfile(dest)  # type: ignore[attr-defined]
        return f"فتح: {dest}"
    except Exception:
        subprocess.Popen(["cmd", "/c", "start", "", dest], creationflags=0x08000000)
        return f"تشغيل: {dest}"


def list_windows(limit: int = 15) -> List[str]:
    try:
        import pygetwindow as gw

        titles = [w.title.strip() for w in gw.getAllWindows() if w.title and w.title.strip() and w.visible]
        return titles[:limit]
    except Exception:
        return []


def focus_window(query: str) -> bool:
    try:
        import pygetwindow as gw

        q = (query or "").strip().lower()
        for w in gw.getAllWindows():
            if w.title and q in w.title.lower():
                if w.isMinimized:
                    w.restore()
                w.activate()
                return True
    except Exception:
        pass
    return False


def execute_step(step: Dict[str, Any]) -> str:
    """Execute one normalized Vision & Control action with visible cursor feedback."""
    import pyautogui

    pyautogui.FAILSAFE = False
    rw, rh = screen_size()
    action = str(step.get("action") or "").strip().lower()
    x = step.get("x")
    y = step.get("y")
    text = str(step.get("text") or "")
    keys = str(step.get("keys") or "").strip().lower()
    amount = int(step.get("amount") or 5)
    label = str(step.get("target_name") or action)[:22]

    def _clamp(px: Any, py: Any) -> tuple[int, int]:
        return max(2, min(rw - 2, int(px or 0))), max(2, min(rh - 2, int(py or 0)))

    if action == "move":
        cx, cy = _clamp(x, y)
        pilot_cursor.glide_mouse(cx, cy, label=label or "تحريك")
        return f"تحريك المؤشر إلى ({cx}, {cy})"
    if action == "click":
        cx, cy = _clamp(x, y)
        pilot_cursor.virtual_click(cx, cy, button="left", label=label or "نقر")
        return f"نقر على {label or f'({cx}, {cy})'}"
    if action == "double_click":
        cx, cy = _clamp(x, y)
        pilot_cursor.virtual_click(cx, cy, button="left", double=True, label=label or "نقر مزدوج")
        return f"نقر مزدوج على {label or f'({cx}, {cy})'}"
    if action == "right_click":
        cx, cy = _clamp(x, y)
        pilot_cursor.virtual_click(cx, cy, button="right", label=label or "نقر يمين")
        return f"نقر يمين على {label or f'({cx}, {cy})'}"
    if action == "type":
        if x is not None and y is not None and (int(x) > 0 or int(y) > 0):
            cx, cy = _clamp(x, y)
            pilot_cursor.virtual_click(cx, cy, button="left", label=label or "كتابة")
            time.sleep(0.08)
        type_text(text)
        return f"كتابة: {text[:50]}"
    if action == "press":
        k = keys or text.lower() or "enter"
        pilot_cursor.pulse(label=f"مفتاح: {k}", color="#00d4ff")
        if k == "enter":
            press_vk(0x0D, 1)
        elif k == "escape":
            press_vk(0x1B, 1)
        elif k == "tab":
            press_vk(0x09, 1)
        else:
            pyautogui.press(k)
        return f"ضغط المفتاح: {k}"
    if action == "hotkey":
        parts = [p.strip() for p in re.split(r"[+\s]+", keys or text.lower()) if p.strip()]
        pilot_cursor.pulse(label="+".join(parts), color="#00d4ff")
        if parts == ["ctrl", "v"]:
            send_hotkey_vk(0x11, 0x56)
        elif parts == ["ctrl", "l"]:
            send_hotkey_vk(0x11, 0x4C)
        elif parts == ["ctrl", "k"]:
            send_hotkey_vk(0x11, 0x4B)
        elif parts == ["ctrl", "f"]:
            send_hotkey_vk(0x11, 0x46)
        elif parts == ["ctrl", "shift", "m"]:
            send_hotkey_vk(0x11, 0x10, 0x4D)
        elif parts == ["ctrl", "shift", "d"]:
            send_hotkey_vk(0x11, 0x10, 0x44)
        elif parts == ["win", "d"]:
            send_hotkey_vk(0x5B, 0x44)
        else:
            pyautogui.hotkey(*parts)
        return f"اختصار: {'+'.join(parts)}"
    if action == "scroll":
        pilot_cursor.pulse(label="تمرير", color="#00d4ff")
        pyautogui.scroll(amount if abs(amount) >= 100 else -500)
        return f"تمرير ({amount})"
    if action == "open":
        pilot_cursor.glide_mouse(rw // 2, rh // 2, label=f"فتح: {(text or keys)[:16]}", color="#2ecc71")
        return open_target(text or keys)
    if action == "focus_window":
        ok = focus_window(text or label)
        return f"التركيز على نافذة '{text or label}': {'نجح' if ok else 'غير موجودة'}"
    if action == "volume_down":
        pilot_cursor.glide_mouse(int(rw * 0.88), int(rh * 0.92), label="خفض الصوت 🔉", color="#00d4ff")
        press_vk(0xAE, max(1, amount))
        return f"تم خفض الصوت ({max(1, amount)} درجات)"
    if action == "volume_up":
        pilot_cursor.glide_mouse(int(rw * 0.92), int(rh * 0.92), label="رفع الصوت 🔊", color="#2ecc71")
        press_vk(0xAF, max(1, amount))
        return f"تم رفع الصوت ({max(1, amount)} درجات)"
    if action == "volume_mute":
        pilot_cursor.pulse(label="كتم الصوت 🔇", color="#f5b041")
        press_vk(0xAD, 1)
        return "تم تبديل كتم الصوت"
    if action == "media_play_pause":
        pilot_cursor.pulse(label="تشغيل/إيقاف ⏯", color="#00d4ff")
        press_vk(0xB3, 1)
        return "تم تشغيل/إيقاف الوسائط"
    if action == "open_folder":
        p = Path(text or str(Path.home() / "Desktop")).expanduser()
        if not p.exists():
            return f"المجلد غير موجود: {p}"
        os.startfile(str(p))  # type: ignore[attr-defined]
        items = [c.name for c in list(p.iterdir())[:25]]
        return f"تم فتح المجلد {p.name}. المحتويات ({len(items)}): " + "، ".join(items)
    if action == "wait":
        ms = min(max(int(amount or 800), 150), 4000)
        time.sleep(ms / 1000.0)
        return f"انتظار {ms}ms"
    return f"إجراء غير مدعوم: {action}"
