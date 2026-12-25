"""Pilot Mode (وضع الطيار) for Samir AI — visible Pilot cursor + full Windows & file control + Esc×2 safety stop."""

from __future__ import annotations

import base64
import ctypes
import io
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

import httpx
from PIL import ImageGrab

from app.core.config import settings
from app.tools import pilot_cursor
from app.tools.base_tool import tool_registry

logger = logging.getLogger("samir.tools.pilot_mode")

_LOCK = threading.Lock()
_STOP_EVENT = threading.Event()
_GEN_LOCK = threading.Lock()
_TASK_GEN = 0

STATE: Dict[str, Any] = {
    "enabled": False,
    "handsfree": False,
    "running": False,
    "task": "",
    "step": 0,
    "max_steps": 12,
    "last_action": "",
    "last_reply": "",
    "history": [],
    "updated_at": 0.0,
}

_APP_ALIASES: Dict[str, str] = {
    "calculator": "calc.exe",
    "الآلة الحاسبة": "calc.exe",
    "حاسبة": "calc.exe",
    "notepad": "notepad.exe",
    "المفكرة": "notepad.exe",
    "مفكرة": "notepad.exe",
    "paint": "mspaint.exe",
    "الرسام": "mspaint.exe",
    "explorer": "explorer.exe",
    "المستكشف": "explorer.exe",
    "ملفات": "explorer.exe",
    "cmd": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "task manager": "taskmgr.exe",
    "إدارة المهام": "taskmgr.exe",
    "settings": "ms-settings:",
    "الإعدادات": "ms-settings:",
    "chrome": "chrome",
    "كروم": "chrome",
    "جوجل كروم": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "ايدج": "msedge",
    "إيدج": "msedge",
    "discord": "discord://",
    "ديسكورد": "discord://",
    "الديسكورد": "discord://",
    "الدسكورد": "discord://",
    "دسكورد": "discord://",
    "browser": "https://www.google.com",
    "المتصفح": "https://www.google.com",
    "متصفح": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "يوتيوب": "https://www.youtube.com",
    "google": "https://www.google.com",
    "جوجل": "https://www.google.com",
    "desktop": str(Path.home() / "Desktop"),
    "سطح المكتب": str(Path.home() / "Desktop"),
}

_SYSTEM_PROMPT = """أنت «سمير — وضع الطيار (Pilot Mode)»، مساعد ذكي تتحكم بجهاز Windows بدقة 100% مع مؤشر ماوس مرئي خاص بك!
في كل خطوة ستصلك صورة للشاشة الحالية وعليها شبكة إحداثيات (Grid) مرقّمة بالبكسل الحقيقي (عرض × ارتفاع).

أرجع كائن JSON واحد فقط (بدون أي نص خارج JSON):
{
  "thought": "تحليل قصير للخطوة التالية",
  "action": "move | click | double_click | right_click | drag | type | press | hotkey | scroll | open | volume_up | volume_down | volume_mute | media_play_pause | media_next | media_prev | create_folder | rename | copy | paste | move_file | wait | done | fail",
  "x": 0,
  "y": 0,
  "to_x": 0,
  "to_y": 0,
  "path": "",
  "dest": "",
  "name": "",
  "text": "",
  "keys": "",
  "amount": -500,
  "reply": "رد عربي قصير وطبيعي للمستخدم (فقط عند done أو fail)"
}

قواعد صارمة لتفادي الأخطاء (أولوية قصوى):
1. **فتح المتصفح أو البرامج أو المواقع:**
   - NEVER try to click tiny taskbar icons to open Chrome, Edge, Calculator, Notepad, Explorer, or YouTube! Guessing small taskbar icon pixels often clicks the neighboring app.
   - Instead, **ALWAYS use `action="open"`**:
     - «افتح المتصفح» / «افتح كروم» / «افتح جوجل» → `{"action":"open","text":"https://www.google.com"}` (أو `"chrome"` / `"msedge"`)
     - «افتح يوتيوب» → `{"action":"open","text":"https://www.youtube.com"}`
     - «ابحث في جوجل عن X» → `{"action":"open","text":"https://www.google.com/search?q=X"}`
     - «ابحث في يوتيوب عن X» → `{"action":"open","text":"https://www.youtube.com/results?search_query=X"}`
     - «افتح الآلة الحاسبة» → `{"action":"open","text":"calculator"}`
     - «افتح المفكرة» → `{"action":"open","text":"notepad"}`
     - «افتح الملفات / المستكشف» → `{"action":"open","text":"explorer"}`
     - «افتح قائمة ابدأ» → `{"action":"hotkey","keys":"win"}`
2. **الكتابة في شريط البحث أو شريط العنوان داخل المتصفح:**
   - للكتابة في شريط العنوان بالمتصفح: استخدم `hotkey` بقيمة `"ctrl+l"` ثم `type` بالنص ثم `press` بقيمة `"enter"` (لا تخطئ أبداً!).
   - للكتابة في أي مربع نص واضح على الشاشة: استخدم `type` مع إحداثيات مركز المربع `(x, y)` (حدّد حافتيه على الشبكة واحسب المنتصف الهندسي بالضبط).
3. **الصوت والفيديو والوسائط (لا تحاول النقر على شريط الصوت الصغير!):**
   - «نقص / وطي / اخفض / قلل الصوت» أو «نقص صوت الفيديو» → `{"action":"volume_down","amount":5}`
   - «ارفع / علي / زود الصوت» → `{"action":"volume_up","amount":5}`
   - «اكتم / شيل الكتم / فك الكتم» → `{"action":"volume_mute"}`
   - «وقف / شغل / إيقاف مؤقت / كمل الفيديو» → `{"action":"media_play_pause"}`
   - «الفيديو / المقطع التالي» → `{"action":"media_next"}`
   - «الفيديو / المقطع السابق» → `{"action":"media_prev"}`
   - اختصارات YouTube المفيدة عند الحاجة: `press` بـ `k` (تشغيل/إيقاف)، `m` (كتم)، `f` (ملء الشاشة)، `right` (تقديم)، `left` (ترجيع).
4. **معرفة كاملة بـ Discord (ديسكورد) ومصطلحاته بالعربية والإنجليزية:**
   - المصطلحات: سيرفر (Server)، روم/قناة كتابية أو صوتية (Channel / Voice / Text / فويس / شات)، الخاص/دايركت (DM)، منشن (Mention / @)، ميوت مايك (Mute)، ديفن سماعة (Deafen)، شير سكرين/بث (Screen Share / Go Live)، رتبة/رول (Role)، رياكشن (Reaction)، ثريد (Thread)، بن/تثبيت (Pin)، أدمن/مود (Admin/Mod).
   - فتح ديسكورد: `{"action":"open","text":"discord"}`
   - **البحث/الانتقال لسيرفر أو روم أو شخص في ديسكورد:** `hotkey` بـ `"ctrl+k"` (Quick Switcher) ثم `type` باسم السيرفر/الروم/الشخص ثم `press` بـ `"enter"`.
   - **البحث في رسائل ديسكورد:** `hotkey` بـ `"ctrl+f"` ثم `type` بالكلمة ثم `press` بـ `"enter"`.
   - **الكتابة والإرسال في شات ديسكورد:** انقر على مربع الكتابة أسفل الشاشة (أو اضغط `tab` إن لزم) ثم `type` بالرسالة ثم `press` بـ `"enter"` للإرسال.
   - **كتم المايك (ميوت) في ديسكورد:** `hotkey` بـ `"ctrl+shift+m"`.
   - **كتم السماعة (ديفن) في ديسكورد:** `hotkey` بـ `"ctrl+shift+d"`.
5. **إدارة الملفات والمجلدات:** استخدم `create_folder`، `rename`، `copy`، `paste`، `move_file` مباشرة.
6. **النقر بالماوس (`click` / `double_click` / `right_click`):** استخدمه للعناصر الكبيرة والواضحة على الشاشة مع قراءة أرقام الشبكة بدقة واختيار **المنتصف الهندسي** للعنصر.
7. **إنهاء المهمة:** عند إتمام الطلب أرجع `action="done"` مع رد عربي مختصر في `reply`.
"""


def _resolve_path(raw: str) -> Path:
    s = (raw or "").strip().strip('"').strip("'")
    if not s:
        return Path.home() / "Desktop"
    low = s.lower()
    # Friendly Arabic/English desktop aliases
    for prefix, base in [
        ("سطح المكتب/", Path.home() / "Desktop"),
        ("سطح المكتب\\", Path.home() / "Desktop"),
        ("desktop/", Path.home() / "Desktop"),
        ("desktop\\", Path.home() / "Desktop"),
        ("documents/", Path.home() / "Documents"),
        ("المستندات/", Path.home() / "Documents"),
        ("downloads/", Path.home() / "Downloads"),
        ("التنزيلات/", Path.home() / "Downloads"),
    ]:
        if low.startswith(prefix):
            return base / s[len(prefix):]
    if low in ("desktop", "سطح المكتب"):
        return Path.home() / "Desktop"
    if low in ("documents", "المستندات"):
        return Path.home() / "Documents"
    if low in ("downloads", "التنزيلات"):
        return Path.home() / "Downloads"
    p = Path(s).expanduser()
    if not p.is_absolute():
        return Path.home() / "Desktop" / p
    return p


def _esc_watcher() -> None:
    """Emergency stop: pressing Esc twice quickly cancels the running Pilot task."""
    VK_ESCAPE = 0x1B
    user32 = ctypes.windll.user32
    last_press = 0.0
    was_down = False
    while STATE["running"] and not _STOP_EVENT.is_set():
        down = bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
        if down and not was_down:
            now = time.time()
            if now - last_press < 0.8:
                logger.info("Pilot mode stopped via double Esc.")
                _STOP_EVENT.set()
                return
            last_press = now
        was_down = down
        time.sleep(0.05)


def _draw_coord_grid(img, real_w: int, real_h: int):
    """Draw a subtle coordinate grid labeled in REAL screen pixels (only on the LLM image copy)."""
    from PIL import Image, ImageDraw

    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    iw, ih = base.size
    step = 100

    for rx in range(0, real_w + 1, step):
        px = int(round(rx * iw / real_w))
        major = (rx % 200 == 0)
        draw.line([(px, 0), (px, ih)], fill=(0, 220, 255, 85 if major else 40), width=1)
        if major and 0 < rx < real_w:
            draw.rectangle([px + 2, 2, px + 36, 16], fill=(0, 0, 0, 170))
            draw.text((px + 4, 3), str(rx), fill=(0, 240, 255, 255))
            draw.rectangle([px + 2, ih - 16, px + 36, ih - 2], fill=(0, 0, 0, 170))
            draw.text((px + 4, ih - 15), str(rx), fill=(0, 240, 255, 255))

    for ry in range(0, real_h + 1, step):
        py = int(round(ry * ih / real_h))
        major = (ry % 200 == 0)
        draw.line([(0, py), (iw, py)], fill=(0, 220, 255, 85 if major else 40), width=1)
        if major and 0 < ry < real_h:
            draw.rectangle([2, py + 2, 36, py + 16], fill=(0, 0, 0, 170))
            draw.text((4, py + 3), str(ry), fill=(255, 220, 0, 255))
            draw.rectangle([iw - 36, py + 2, iw - 2, py + 16], fill=(0, 0, 0, 170))
            draw.text((iw - 34, py + 3), str(ry), fill=(255, 220, 0, 255))

    return Image.alpha_composite(base, overlay).convert("RGB")


def _capture_screen() -> tuple[str, int, int]:
    """Capture ENTIRE virtual screen (all monitors) -> (base64 JPEG with real-pixel grid, real_w, real_h)."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    try:
        img = ImageGrab.grab(all_screens=True)
    except Exception:
        img = ImageGrab.grab()
    u32 = ctypes.windll.user32
    real_w = int(u32.GetSystemMetrics(78)) or int(u32.GetSystemMetrics(0)) or img.size[0]
    real_h = int(u32.GetSystemMetrics(79)) or int(u32.GetSystemMetrics(1)) or img.size[1]
    max_w = 1920
    if img.size[0] > max_w:
        scale = max_w / img.size[0]
        img = img.resize((max_w, int(img.size[1] * scale)))
    gridded = _draw_coord_grid(img, real_w, real_h)
    buf = io.BytesIO()
    gridded.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), real_w, real_h


def _describe_screen(question: str) -> str:
    """Capture the full screen without grid overlay and answer in natural Arabic."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    try:
        img = ImageGrab.grab(all_screens=True)
    except Exception:
        img = ImageGrab.grab()
    max_w = 1920
    if img.size[0] > max_w:
        scale = max_w / img.size[0]
        img = img.resize((max_w, int(img.size[1] * scale)))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    gemini_key = (settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY") or "").strip()
    if not gemini_key:
        return "لا يوجد مفتاح Gemini لتحليل الشاشة."
    model = (settings.GEMINI_MODEL or "gemini-3.5-flash-lite").strip()
    r = httpx.post(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        headers={"Authorization": f"Bearer {gemini_key}"},
        json={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "أنت سمير، ترى شاشة المستخدم بالكامل. أجب بالعربية الفصحى المبسطة بشكل واضح ومختصر (جملتين إلى أربع جمل) عمّا يظهر على الشاشة بالكامل.",
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": question or "ماذا يظهر على الشاشة الآن؟"},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                },
            ],
            "temperature": 0.2,
            "max_tokens": 350,
        },
        timeout=30.0,
    )
    r.raise_for_status()
    return (r.json()["choices"][0]["message"]["content"] or "").strip()


def _extract_json(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"لم يُرجع النموذج JSON صالح: {text[:160]}")
    return json.loads(m.group(0))


def _call_vision_llm(
    task: str,
    screen_b64: str,
    real_w: int,
    real_h: int,
    history: List[str],
) -> Dict[str, Any]:
    hist_txt = "\n".join(f"- {h}" for h in history[-8:]) if history else "(لا توجد خطوات سابقة)"
    user_msg = (
        f"هدف المستخدم: {task}\n"
        f"أبعاد الشاشة الحقيقية: {real_w}×{real_h} بكسل.\n"
        f"الخطوات السابقة:\n{hist_txt}\n"
        "اختر الخطوة التالية وأرجع JSON فقط."
    )

    gemini_key = (settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY") or "").strip()
    if gemini_key:
        model = (settings.GEMINI_MODEL or "gemini-3.5-flash-lite").strip()
        url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_msg},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{screen_b64}"},
                        },
                    ],
                },
            ],
            "temperature": 0.1,
            "max_tokens": 350,
        }
        try:
            r = httpx.post(
                url,
                headers={"Authorization": f"Bearer {gemini_key}"},
                json=payload,
                timeout=30.0,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            return _extract_json(content)
        except Exception as exc:
            logger.warning("Pilot Gemini call failed (%s); trying Groq fallback", exc)

    groq_key = (settings.GROQ_API_KEY or os.environ.get("GROQ_API_KEY") or "").strip()
    if groq_key:
        payload = {
            "model": "qwen/qwen3.8-27b",
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.1,
            "max_tokens": 300,
            "reasoning_effort": "none",
        }
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {groq_key}"},
            json=payload,
            timeout=20.0,
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        return _extract_json(content)

    raise RuntimeError("لا يوجد مفتاح GEMINI_API_KEY أو GROQ_API_KEY صالح لوضع الطيار.")


def _set_clipboard_unicode(text: str) -> None:
    """Set Windows clipboard with UTF-16LE text using pure Win32 API (100% Arabic-safe, no PowerShell)."""
    import ctypes.wintypes as wt

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wt.HGLOBAL
    kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
    kernel32.GlobalLock.restype = wt.LPVOID
    kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
    user32.OpenClipboard.argtypes = [wt.HWND]
    user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]

    data = (text + "\0").encode("utf-16-le")
    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
                if not hmem:
                    raise MemoryError("GlobalAlloc failed")
                ptr = kernel32.GlobalLock(hmem)
                if not ptr:
                    raise MemoryError("GlobalLock failed")
                try:
                    ctypes.memmove(ptr, data, len(data))
                finally:
                    kernel32.GlobalUnlock(hmem)
                user32.SetClipboardData(CF_UNICODETEXT, hmem)
                return
            finally:
                user32.CloseClipboard()
        time.sleep(0.05)
    raise RuntimeError("تعذّر فتح حافظة Windows للكتابة.")


def _send_ctrl_v() -> None:
    """Send hardware Ctrl+V via Win32 keybd_event (works on BOTH Arabic & English keyboard layouts)."""
    VK_CONTROL = 0x11
    VK_V = 0x56
    KEYEVENTF_KEYUP = 0x0002
    u32 = ctypes.windll.user32
    u32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.02)
    u32.keybd_event(VK_V, 0, 0, 0)
    time.sleep(0.02)
    u32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.02)
    u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def _type_unicode(text: str) -> None:
    """Reliably type Arabic or English text into the focused field."""
    _set_clipboard_unicode(text)
    time.sleep(0.08)
    _send_ctrl_v()
    time.sleep(0.06)


def _press_vk(vk: int, times: int = 1, gap: float = 0.04) -> None:
    """Send a Win32 hardware virtual key (works globally on any keyboard layout or app)."""
    KEYEVENTF_KEYUP = 0x0002
    u32 = ctypes.windll.user32
    for _ in range(max(1, min(25, int(times)))):
        u32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
        u32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        if times > 1:
            time.sleep(gap)


def _send_hotkey_vk(*vks: int) -> None:
    """Press and release a hardware hotkey combo (works on Arabic & English keyboard layouts)."""
    KEYEVENTF_KEYUP = 0x0002
    u32 = ctypes.windll.user32
    for vk in vks:
        u32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
    for vk in reversed(vks):
        u32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


def _animate_cursor_to(fx: float, fy: float, label: str, color: str = "#00d4ff") -> None:
    """Visibly glide Samir's own cursor to a screen fraction (0..1) so the user sees every action."""
    u32 = ctypes.windll.user32
    w = int(u32.GetSystemMetrics(0)) or 1360
    h = int(u32.GetSystemMetrics(1)) or 768
    pilot_cursor.glide_mouse(int(w * fx), int(h * fy), label=label, color=color)
    pilot_cursor.pulse(label=label, color=color)


def _try_fast_command(task: str) -> str | None:
    """Instant, 100%-accurate execution for common Arabic/English media, Discord & Windows tasks."""
    t = re.sub(r"[\u064B-\u065F\u0670]", "", (task or "").strip())  # strip diacritics
    low = t.lower()

    # ── Discord Quick Commands (Arabic & English) ────────────────────────────
    if re.search(r"^(افتح|شغل)\s*(لي\s*)?(ال)?(ديسكورد|دسكورد|discord)\.?$", low):
        _animate_cursor_to(0.50, 0.50, "فتح ديسكورد 💬", "#5865F2")
        _open_target("discord://")
        return "تم فتح ديسكورد."

    m_dc_send = re.search(
        r"(?:اكتب|ارسل|أرسل|ابعث)\s+(?:في\s+)?(?:شات\s+)?(?:ال)?(?:ديسكورد|دسكورد|discord|الشات|الروم)\s*[:\-]?\s+(.+)$",
        t,
        re.I,
    ) or re.search(
        r"(?:ارسل|أرسل|اكتب)\s+(.+?)\s+(?:في\s+)?(?:شات\s+)?(?:ال)?(?:ديسكورد|دسكورد|discord)$",
        t,
        re.I,
    )
    if m_dc_send:
        msg = m_dc_send.group(1).strip().strip('"').strip("'")
        if msg:
            _animate_cursor_to(0.55, 0.90, "كتابة في ديسكورد ✍️", "#5865F2")
            pilot_cursor.virtual_click(
                int((ctypes.windll.user32.GetSystemMetrics(0) or 1360) * 0.55),
                int((ctypes.windll.user32.GetSystemMetrics(1) or 768) * 0.90),
                button="left",
                label="إرسال رسالة",
            )
            time.sleep(0.08)
            _type_unicode(msg)
            time.sleep(0.05)
            _press_vk(0x0D, 1)  # VK_RETURN (Enter)
            return f"تم إرسال رسالتك في ديسكورد: {msg[:50]}"

    m_dc_search = re.search(
        r"(?:ابحث|دور|روح|انتقل|افتح)\s+(?:في|على|عن)?\s*(?:ال)?(?:ديسكورد|دسكورد|discord)\s+(?:عن|على|ل|في)?\s*(.+)$",
        t,
        re.I,
    )
    if m_dc_search:
        query = m_dc_search.group(1).strip().strip('"').strip("'")
        if query:
            _animate_cursor_to(0.18, 0.10, "بحث ديسكورد 🔎", "#5865F2")
            _send_hotkey_vk(0x11, 0x4B)  # Ctrl+K (Discord Quick Switcher)
            time.sleep(0.25)
            _type_unicode(query)
            return f"فتحت البحث السريع في ديسكورد وكتبت: {query}"

    if re.search(r"(ميوت|كتم\s*(ال)?مايك|فك\s*(ال)?ميوت).*(ديسكورد|دسكورد|discord)|(ديسكورد|دسكورد|discord).*(ميوت|كتم\s*(ال)?مايك)", low):
        _animate_cursor_to(0.12, 0.92, "ميوت ديسكورد 🎤", "#ff4b41")
        _send_hotkey_vk(0x11, 0x10, 0x4D)  # Ctrl+Shift+M
        return "تم تبديل كتم المايك (Mute) في ديسكورد."

    if re.search(r"(ديفن|كتم\s*(ال)?سماعة|فك\s*(ال)?ديفن).*(ديسكورد|دسكورد|discord)|(ديسكورد|دسكورد|discord).*(ديفن|كتم\s*(ال)?سماعة)", low):
        _animate_cursor_to(0.14, 0.92, "ديفن ديسكورد 🎧", "#f5b041")
        _send_hotkey_vk(0x11, 0x10, 0x44)  # Ctrl+Shift+D
        return "تم تبديل كتم السماعة (Deafen) في ديسكورد."

    # ── Media / Volume commands (with visible cursor glide) ──────────────────
    if re.search(r"(نقص|وطي|اخفض|خفض|قلل|خفف|اقل|أقل|انقص|صغر).*(صوت|الصوت|فيديو|الفيديو)|volume\s*down|lower\s*volume|quieter", low):
        steps = 8 if re.search(r"(كثير|جدا|جداً|واجد|مره|مرة|قوي)", low) else 5
        _animate_cursor_to(0.88, 0.92, "خفض الصوت 🔉", "#00d4ff")
        _press_vk(0xAE, steps)  # VK_VOLUME_DOWN
        return "تم خفض الصوت بنجاح."
    if re.search(r"(ارفع|علي|زود|رفع|اعلى|أعلى|كثر|قوي).*(صوت|الصوت|فيديو|الفيديو)|volume\s*up|louder", low):
        steps = 8 if re.search(r"(كثير|جدا|جداً|واجد|مره|مرة|قوي)", low) else 5
        _animate_cursor_to(0.92, 0.92, "رفع الصوت 🔊", "#2ecc71")
        _press_vk(0xAF, steps)  # VK_VOLUME_UP
        return "تم رفع الصوت بنجاح."
    if re.search(r"(اكتم|كتم|صامت|اسكت\s*الصوت|شيل\s*الكتم|فك\s*الكتم|الغ\s*الكتم|أعد\s*الصوت)|\bmute\b|\bunmute\b", low):
        _animate_cursor_to(0.86, 0.92, "كتم الصوت 🔇", "#f5b041")
        _press_vk(0xAD, 1)  # VK_VOLUME_MUTE
        return "تم تبديل كتم الصوت."
    if re.search(r"^(وقف|إيقاف|ايقاف|أوقف|اوقف|شغل|شغّل|كمل|تابع)\s*(ال)?(فيديو|مقطع|اغنية|أغنية|موسيقى|صوت)\.?$|إيقاف مؤقت|\b(pause|play)\b", low):
        _animate_cursor_to(0.50, 0.50, "تشغيل/إيقاف ⏯", "#00d4ff")
        _press_vk(0xB3, 1)  # VK_MEDIA_PLAY_PAUSE
        return "تم تشغيل/إيقاف الوسائط."
    if re.search(r"(الفيديو|المقطع|الاغنية|الأغنية)\s*(التالي|اللي\s*بعده|بعده)|^التالي\.?$|next\s*(video|track)", low):
        _animate_cursor_to(0.60, 0.50, "التالي ⏭", "#00d4ff")
        _press_vk(0xB0, 1)  # VK_MEDIA_NEXT_TRACK
        return "تم الانتقال إلى المقطع التالي."
    if re.search(r"(الفيديو|المقطع|الاغنية|الأغنية)\s*(السابق|اللي\s*قبله|قبله)|^السابق\.?$|prev(ious)?\s*(video|track)", low):
        _animate_cursor_to(0.40, 0.50, "السابق ⏮", "#00d4ff")
        _press_vk(0xB1, 1)  # VK_MEDIA_PREV_TRACK
        return "تم الرجوع إلى المقطع السابق."
    if re.search(r"^(افتح|شغل)\s*(لي\s*)?(ال)?(متصفح|كروم|جوجل\s*كروم|ايدج|إيدج)\.?$", low):
        _animate_cursor_to(0.50, 0.45, "فتح المتصفح 🌐", "#2ecc71")
        _open_target("https://www.google.com")
        return "تم فتح المتصفح."
    if re.search(r"^(افتح|شغل)\s*(لي\s*)?(ال)?(يوتيوب|youtube)\.?$", low):
        _animate_cursor_to(0.50, 0.45, "فتح يوتيوب ▶️", "#ff3b2e")
        _open_target("https://www.youtube.com")
        return "تم فتح يوتيوب."
    if re.search(r"^(صغر|اخف|أخف)\s*(كل\s*)?(ال)?نوافذ|^(اظهر|أظهر|اعرض)\s*سطح\s*المكتب|show\s*desktop", low):
        _animate_cursor_to(0.98, 0.98, "سطح المكتب 🖥", "#00d4ff")
        _send_hotkey_vk(0x5B, 0x44)  # Win+D
        return "تم إظهار سطح المكتب."
    if re.search(r"(ايش|إيش|شو|ما|ماذا|وين|اقرأ|اقرا|اشرح|صف|شوف|انظر).*(شاشة|الشاشة|قدامي|الظاهر)|(what'?s|read|describe|see).*(screen)", low):
        _animate_cursor_to(0.50, 0.50, "قراءة الشاشة 👁", "#00d4ff")
        return _describe_screen(t)
    return None


def _open_target(target: str) -> str:
    t = (target or "").strip()
    low = t.lower()
    mapped = _APP_ALIASES.get(low) or _APP_ALIASES.get(t)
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


_COPIED_PATH: Path | None = None


def _execute_action(step: Dict[str, Any], real_w: int, real_h: int) -> str:
    global _COPIED_PATH
    import pyautogui

    pyautogui.FAILSAFE = False
    action = str(step.get("action") or "").strip().lower()
    x = step.get("x")
    y = step.get("y")
    to_x = step.get("to_x")
    to_y = step.get("to_y")
    path_s = str(step.get("path") or "")
    dest_s = str(step.get("dest") or "")
    name_s = str(step.get("name") or "")
    text = str(step.get("text") or "")
    keys = str(step.get("keys") or "").strip().lower()
    amount = int(step.get("amount") or -500)

    def _clamp(px: Any, py: Any) -> tuple[int, int]:
        ix = max(2, min(real_w - 2, int(px or 0)))
        iy = max(2, min(real_h - 2, int(py or 0)))
        return ix, iy

    if action == "move":
        cx, cy = _clamp(x, y)
        pilot_cursor.glide_mouse(cx, cy, label="سمير • تحريك")
        return f"تحريك مؤشر سمير إلى ({cx}, {cy})"
    if action == "click":
        cx, cy = _clamp(x, y)
        pilot_cursor.virtual_click(cx, cy, button="left", label="سمير • نقر")
        return f"نقر ({cx}, {cy})"
    if action == "double_click":
        cx, cy = _clamp(x, y)
        pilot_cursor.virtual_click(cx, cy, button="left", double=True, label="سمير • نقر مزدوج")
        return f"نقر مزدوج ({cx}, {cy})"
    if action == "right_click":
        cx, cy = _clamp(x, y)
        pilot_cursor.virtual_click(cx, cy, button="right", label="سمير • قائمة")
        return f"نقر يمين ({cx}, {cy})"
    if action == "drag":
        sx, sy = _clamp(x, y)
        ex, ey = _clamp(to_x, to_y)
        pilot_cursor.virtual_drag(sx, sy, ex, ey)
        return f"سحب من ({sx}, {sy}) إلى ({ex}, {ey})"
    if action == "type":
        if x is not None and y is not None and (int(x) > 0 or int(y) > 0):
            cx, cy = _clamp(x, y)
            pilot_cursor.virtual_click(cx, cy, button="left", label="سمير • كتابة")
            time.sleep(0.08)
        else:
            pilot_cursor.show(label="سمير • كتابة", color="#00d4ff")
        _type_unicode(text)
        return f"كتابة: {text[:40]}"
    if action == "press":
        k = keys or text.lower() or "enter"
        pilot_cursor.pulse(label=f"مفتاح: {k}", color="#00d4ff")
        pyautogui.press(k)
        return f"ضغط: {k}"
    if action == "hotkey":
        parts = [p.strip() for p in re.split(r"[+\s]+", keys or text.lower()) if p.strip()]
        if parts:
            pilot_cursor.pulse(label="+".join(parts), color="#00d4ff")
            if parts == ["ctrl", "v"]:
                _send_ctrl_v()
            elif parts == ["ctrl", "l"]:
                # Hardware Ctrl+L works on Arabic & English keyboard layouts
                u32 = ctypes.windll.user32
                u32.keybd_event(0x11, 0, 0, 0)
                time.sleep(0.02)
                u32.keybd_event(0x4C, 0, 0, 0)
                time.sleep(0.02)
                u32.keybd_event(0x4C, 0, 2, 0)
                time.sleep(0.02)
                u32.keybd_event(0x11, 0, 2, 0)
            else:
                pyautogui.hotkey(*parts)
        return f"اختصار: {'+'.join(parts)}"
    if action == "scroll":
        pilot_cursor.show(label="سمير • تمرير", color="#00d4ff")
        pilot_cursor.virtual_scroll(dy=int(amount))
        return f"تمرير ({amount})"
    if action == "open":
        target = text or keys
        u32 = ctypes.windll.user32
        w = int(u32.GetSystemMetrics(0)) or real_w
        h = int(u32.GetSystemMetrics(1)) or real_h
        pilot_cursor.glide_mouse(w // 2, h // 2, label=f"فتح: {target[:18]}", color="#2ecc71")
        pilot_cursor.pulse(label=f"فتح: {target[:18]}", color="#2ecc71")
        return _open_target(target)

    # ── Global Media & Volume Controls (exact, zero pixel guessing) ──────────
    if action == "volume_down":
        steps = int(step.get("amount") or 5)
        steps = 5 if steps <= 0 else min(20, steps)
        pilot_cursor.pulse(label="خفض الصوت 🔉", color="#00d4ff")
        _press_vk(0xAE, steps)
        return f"تم خفض الصوت ({steps} درجات)"
    if action == "volume_up":
        steps = int(step.get("amount") or 5)
        steps = 5 if steps <= 0 else min(20, steps)
        pilot_cursor.pulse(label="رفع الصوت 🔊", color="#2ecc71")
        _press_vk(0xAF, steps)
        return f"تم رفع الصوت ({steps} درجات)"
    if action == "volume_mute":
        pilot_cursor.pulse(label="كتم/تفعيل الصوت 🔇", color="#f5b041")
        _press_vk(0xAD, 1)
        return "تم تبديل كتم الصوت"
    if action == "media_play_pause":
        pilot_cursor.pulse(label="تشغيل/إيقاف ⏯", color="#00d4ff")
        _press_vk(0xB3, 1)
        return "تم تشغيل/إيقاف الوسائط"
    if action == "media_next":
        pilot_cursor.pulse(label="التالي ⏭", color="#00d4ff")
        _press_vk(0xB0, 1)
        return "تم الانتقال للمقطع التالي"
    if action == "media_prev":
        pilot_cursor.pulse(label="السابق ⏮", color="#00d4ff")
        _press_vk(0xB1, 1)
        return "تم الرجوع للمقطع السابق"

    # ── File & Folder Actions ────────────────────────────────────────────────
    if action == "create_folder":
        target = _resolve_path(path_s or name_s or text)
        target.mkdir(parents=True, exist_ok=True)
        pilot_cursor.pulse(label=f"مجلد: {target.name}", color="#2ecc71")
        return f"تم إنشاء المجلد: {target}"
    if action == "rename":
        src = _resolve_path(path_s or text)
        new_name = (name_s or dest_s).strip()
        if not src.exists():
            return f"تعذّر العثور على: {src}"
        dst = src.parent / new_name
        src.rename(dst)
        pilot_cursor.pulse(label=f"تسمية: {new_name}", color="#2ecc71")
        return f"تمت إعادة التسمية إلى: {dst}"
    if action == "copy":
        src = _resolve_path(path_s or text)
        if not src.exists():
            return f"تعذّر العثور على: {src}"
        _COPIED_PATH = src
        if dest_s.strip():
            dst_base = _resolve_path(dest_s)
            dst = dst_base / src.name if dst_base.is_dir() else dst_base
            if src.is_dir():
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            pilot_cursor.pulse(label="تم النسخ", color="#2ecc71")
            return f"تم النسخ إلى: {dst}"
        # Copy file path reference to Windows clipboard as well
        escaped = str(src).replace("'", "''")
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Path '{escaped}'"],
            creationflags=0x08000000,
        )
        pilot_cursor.pulse(label="تم النسخ للحافظة", color="#2ecc71")
        return f"تم نسخ {src.name} إلى الحافظة"
    if action == "paste":
        if dest_s.strip() and _COPIED_PATH and _COPIED_PATH.exists():
            dst_dir = _resolve_path(dest_s)
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / _COPIED_PATH.name
            if _COPIED_PATH.is_dir():
                shutil.copytree(_COPIED_PATH, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(_COPIED_PATH, dst)
            pilot_cursor.pulse(label="تم اللصق", color="#2ecc71")
            return f"تم اللصق إلى: {dst}"
        pilot_cursor.pulse(label="لصق Ctrl+V", color="#00d4ff")
        _send_ctrl_v()
        return "تم تنفيذ اللصق (Ctrl+V)"
    if action == "move_file":
        src = _resolve_path(path_s or text)
        dst = _resolve_path(dest_s)
        if not src.exists():
            return f"تعذّر العثور على: {src}"
        if dst.is_dir():
            dst = dst / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        pilot_cursor.pulse(label="تم النقل", color="#2ecc71")
        return f"تم نقل {src.name} إلى: {dst}"
    if action == "wait":
        ms = min(max(int(amount or 1000), 200), 5000)
        time.sleep(ms / 1000.0)
        return f"انتظار {ms}ms"
    return f"إجراء غير معروف: {action}"


def stop_pilot() -> Dict[str, Any]:
    _STOP_EVENT.set()
    STATE["running"] = False
    STATE["last_action"] = "تم الإيقاف بطلب المستخدم."
    STATE["updated_at"] = time.time()
    pilot_cursor.hide()
    return {"status": "stopped", "state": get_status()}


def set_enabled(on: bool) -> Dict[str, Any]:
    STATE["enabled"] = bool(on)
    STATE["updated_at"] = time.time()
    if on:
        pilot_cursor.show(label="سمير • وضع الطيار", color="#00d4ff")
    else:
        _STOP_EVENT.set()
        pilot_cursor.hide()
    return get_status()


def set_handsfree(on: bool) -> Dict[str, Any]:
    STATE["handsfree"] = bool(on)
    STATE["updated_at"] = time.time()
    return get_status()


def get_status() -> Dict[str, Any]:
    return dict(STATE)


def run_pilot_sync(task: str, max_steps: int = 12) -> Dict[str, Any]:
    """Execute an autonomous Pilot task; a NEW command always preempts the running one."""
    global _TASK_GEN

    # Claim the newest generation immediately and cancel any older running task.
    with _GEN_LOCK:
        _TASK_GEN += 1
        my_gen = _TASK_GEN
        _STOP_EVENT.set()

    # Wait briefly for the previous cancelled step to unwind and release _LOCK.
    acquired = _LOCK.acquire(timeout=2.0)
    if not acquired:
        return {
            "status": "busy",
            "reply": "جاري إيقاف المهمة السابقة لتنفيذ أمرك الجديد، حاول مجدداً بعد لحظة.",
            "history": list(STATE["history"]),
        }

    # If an even newer command arrived while we waited, yield immediately to it.
    with _GEN_LOCK:
        if my_gen != _TASK_GEN:
            _LOCK.release()
            return {"status": "superseded", "reply": "", "history": []}
        _STOP_EVENT.clear()

    pilot_cursor.show(label="سمير • أمر جديد", color="#00d4ff")
    STATE.update(
        {
            "running": True,
            "task": task,
            "step": 0,
            "max_steps": max_steps,
            "last_action": f"بدء الأمر: {task[:40]}",
            "last_reply": "",
            "history": [],
            "updated_at": time.time(),
        }
    )
    threading.Thread(target=_esc_watcher, daemon=True).start()

    history: List[str] = []
    final_reply = "تم إنهاء مهمة وضع الطيار."
    status = "done"

    def _cancelled() -> bool:
        return _STOP_EVENT.is_set() or my_gen != _TASK_GEN

    try:
        fast_reply = _try_fast_command(task)
        if fast_reply:
            history.append(f"خطوة 1: {fast_reply}")
            final_reply = fast_reply
            status = "done"
        else:
            for step_num in range(1, max_steps + 1):
                if _cancelled():
                    final_reply = "تم إلغاء المهمة لتنفيذ أمر جديد." if my_gen != _TASK_GEN else "تم إيقاف وضع الطيار."
                    status = "superseded" if my_gen != _TASK_GEN else "stopped"
                    break

                STATE["step"] = step_num
                STATE["updated_at"] = time.time()

                screen_b64, real_w, real_h = _capture_screen()
                decision = _call_vision_llm(task, screen_b64, real_w, real_h, history)

                # Re-check after LLM call so a stale reply never overrides a newer command!
                if _cancelled():
                    final_reply = "تم إلغاء المهمة لتنفيذ أمر جديد." if my_gen != _TASK_GEN else "تم إيقاف وضع الطيار."
                    status = "superseded" if my_gen != _TASK_GEN else "stopped"
                    break

                action = str(decision.get("action") or "").strip().lower()
                thought = str(decision.get("thought") or "").strip()

                if action == "done":
                    final_reply = str(decision.get("reply") or "تم تنفيذ طلبك بنجاح يا سيدي.")
                    history.append(f"خطوة {step_num}: اكتمل — {final_reply}")
                    pilot_cursor.pulse(label="اكتمل ✓", color="#2ecc71")
                    status = "done"
                    break
                if action == "fail":
                    final_reply = str(decision.get("reply") or "تعذّر إكمال المهمة.")
                    history.append(f"خطوة {step_num}: تعذّر — {final_reply}")
                    pilot_cursor.pulse(label="تعذّر", color="#ff4b41")
                    status = "error"
                    break

                summary = _execute_action(decision, real_w, real_h)
                entry = f"خطوة {step_num}: {summary}" + (f" ({thought[:60]})" if thought else "")
                history.append(entry)
                STATE["last_action"] = entry
                STATE["history"] = list(history)
                STATE["updated_at"] = time.time()
                time.sleep(0.4)
            else:
                final_reply = "وصلت إلى الحد الأقصى للخطوات. أخبرني إن أردت المتابعة."
                status = "stopped"
    except Exception as exc:
        logger.exception("Pilot mode error")
        status = "error"
        final_reply = f"حدث خطأ في وضع الطيار: {exc}"
    finally:
        with _GEN_LOCK:
            if my_gen == _TASK_GEN:
                _STOP_EVENT.set()
                STATE["running"] = False
                STATE["last_reply"] = final_reply
                STATE["history"] = list(history)
                STATE["updated_at"] = time.time()
                if not STATE["enabled"]:
                    pilot_cursor.hide()
                else:
                    pilot_cursor.show(label="سمير • جاهز", color="#00d4ff")
        _LOCK.release()

    return {"status": status, "reply": final_reply, "history": history}


async def tool_run_pilot_task(task: str, max_steps: int = 12) -> Dict[str, Any]:
    """تنفيذ مهمة مستقلة على جهاز الكمبيوتر عبر وضع الطيار (مؤشر مرئي خاص + إنشاء مجلدات + تسمية + نسخ ولصق + ماوس وكيبورد)."""
    import asyncio

    return await asyncio.to_thread(run_pilot_sync, task, int(max_steps or 12))


tool_registry.register_tool(
    name="run_pilot_task",
    description="تنفيذ مهمة كاملة على جهاز Windows تلقائياً عبر وضع الطيار (Pilot Mode) مع مؤشر ماوس مرئي خاص بسمير وصلاحيات إنشاء مجلدات، إعادة التسمية، النسخ، اللصق، السحب، النقل، والكتابة بالعربية والإنجليزية.",
    parameters={
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "وصف المهمة المطلوب تنفيذها على الكمبيوتر"},
            "max_steps": {"type": "integer", "description": "الحد الأقصى للخطوات (افتراضي 12)", "default": 12},
        },
        "required": ["task"],
    },
    handler=tool_run_pilot_task,
)
