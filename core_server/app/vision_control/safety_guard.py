"""Safety guard for Samir Vision & Control.

Blocks irreversible, financial, messaging, deletion, or credential-related actions
until the user gives explicit confirmation. Also handles double-Esc emergency stop.
"""

from __future__ import annotations

import ctypes
import re
import threading
import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

class StepRisk(str, Enum):
    SAFE = "SAFE"
    CONFIRM = "CONFIRM"
    BLOCKED = "BLOCKED"


# Actions that always require explicit user approval before running.
_HIGH_RISK_TASK_PATTERNS: List[Tuple[str, str]] = [
    (r"(احذف|حذف|امسح|مسح|أزل|ازالة|delete|remove|rm\s+-rf|format|فرمت)", "حذف ملفات أو بيانات"),
    (r"(ثبت|ثبّت|تثبيت|نصب|نصّب|الغاء\s*تثبيت|install|uninstall|winget)", "تثبيت أو إزالة برامج"),
    (r"(اشتر|شراء|ادفع|دفع|بطاقة|فيزا|buy|purchase|checkout|pay|credit\s*card)", "عملية مالية أو شراء"),
    (r"(انشر|نشر|تغريدة|بوست|ارسل\s*رسالة|أرسل\s*رسالة|send\s*email|send\s*message|post\s*to)", "إرسال رسالة أو نشر محتوى"),
    (r"(كلمة\s*(ال)?مرور|باسورد|رمز\s*(ال)?دخول|password|passcode|otp|2fa)", "التعامل مع كلمات مرور أو بيانات حساسة"),
]

_SENSITIVE_FIELD_PATTERNS = re.compile(
    r"(password|passwd|كلمة\s*المرور|الرقم\s*السري|pin\b|cvv|card\s*number|otp|token)",
    re.I,
)

_BLOCKED_COMMANDS = (
    "format ", "rmdir /s", "del /f /s /q", "rm -rf", "mkfs",
    "powershell -enc", "certutil -urlcache", "drop database",
)

_PENDING_LOCK = threading.Lock()
_PENDING: Dict[str, Dict[str, Any]] = {}


def check_task_safety(task: str) -> Tuple[StepRisk, str]:
    """Inspect a user goal before running to see if explicit approval is needed."""
    low = (task or "").lower()
    for pat in _BLOCKED_COMMANDS:
        if pat in low:
            return StepRisk.BLOCKED, f"أمر محظور أمنياً ({pat.strip()})."
    for pattern, reason in _HIGH_RISK_TASK_PATTERNS:
        if re.search(pattern, low, re.I):
            return StepRisk.CONFIRM, f"هذه المهمة قد تتضمن «{reason}». هل توافق على المتابعة؟"
    return StepRisk.SAFE, ""


def check_step_safety(step: Dict[str, Any]) -> Tuple[StepRisk, str]:
    """Inspect an individual planned action before executing it."""
    action = str(step.get("action") or "").strip().lower()
    combined = " ".join(
        str(step.get(k) or "") for k in ("text", "path", "dest", "name", "keys", "thought")
    ).lower()

    for pat in _BLOCKED_COMMANDS:
        if pat in combined:
            return StepRisk.BLOCKED, f"تم حظر خطوة خطرة ({pat.strip()})."

    if action in ("delete", "delete_file", "remove", "uninstall", "format"):
        return StepRisk.CONFIRM, "الخطوة التالية تحذف ملفات أو تزيل برنامجاً. هل توافق؟"

    if action == "type" and _SENSITIVE_FIELD_PATTERNS.search(str(step.get("target_name") or "")):
        return StepRisk.BLOCKED, "ممنوع إدخال أو التعامل مع حقول كلمات المرور أو البيانات الحساسة."

    if re.search(r"(send|submit|confirm\s*order|buy|pay|checkout|delete|حذف|شراء|إرسال|ارسل|نشر)", str(step.get("target_name") or ""), re.I):
        if action in ("click", "double_click", "press"):
            return StepRisk.CONFIRM, f"الخطوة التالية ستنقر على «{step.get('target_name')}». هل توافق؟"

    return StepRisk.SAFE, ""


def create_pending(task: str, reason: str, step: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cid = str(uuid.uuid4())[:8]
    entry = {
        "confirmation_id": cid,
        "task": task,
        "reason": reason,
        "step": step,
        "created_at": time.time(),
    }
    with _PENDING_LOCK:
        _PENDING[cid] = entry
    return entry


def pop_pending(confirmation_id: str) -> Optional[Dict[str, Any]]:
    with _PENDING_LOCK:
        return _PENDING.pop(confirmation_id, None)


def list_pending() -> List[Dict[str, Any]]:
    with _PENDING_LOCK:
        return list(_PENDING.values())


def start_esc_watcher(stop_event: threading.Event, is_running_fn) -> None:
    """Emergency stop: pressing Esc twice quickly sets stop_event immediately."""
    def _watch() -> None:
        VK_ESCAPE = 0x1B
        u32 = ctypes.windll.user32
        last_press = 0.0
        was_down = False
        while is_running_fn() and not stop_event.is_set():
            down = bool(u32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
            if down and not was_down:
                now = time.time()
                if now - last_press < 0.8:
                    stop_event.set()
                    return
                last_press = now
            was_down = down
            time.sleep(0.05)

    threading.Thread(target=_watch, name="samir-vc-esc", daemon=True).start()
