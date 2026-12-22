"""Task planner & execution loop for Samir Vision & Control.

Flow: Safety Gate -> Capture UIA + Screen -> Plan Step -> Safety Gate -> Execute -> Verify -> Log.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, List

from app.tools import pilot_cursor
from app.vision_control import controller, safety_guard, screen_vision

logger = logging.getLogger("samir.vision_control.planner")

_LOCK = threading.Lock()
_STOP = threading.Event()
_GEN_LOCK = threading.Lock()
_TASK_GEN = 0

STATE: Dict[str, Any] = {
    "running": False,
    "task": "",
    "step": 0,
    "max_steps": 12,
    "window_title": "",
    "plan": [],
    "history": [],
    "last_action": "",
    "last_reply": "",
    "pending_confirmation": None,
    "status": "idle",
    "updated_at": 0.0,
}

_PLANNER_PROMPT = """أنت «Samir Vision & Control»، محرك تحكم ذكي بالحاسوب يعمل بنظام الخطوة-الواحدة مع التحقق البصري.
يصلك:
1. هدف المستخدم.
2. قائمة النوافذ المفتوحة وعناصر UI Automation الحقيقية (مع إحداثيات مركزها الدقيقة x, y).
3. لقطة الشاشة الكاملة مع شبكة إحداثيات بالبكسل الحقيقي.
4. الخطوات المنفّذة سابقاً.

أرجع كائن JSON واحد فقط:
{
  "thought": "تحليل قصير لما تراه الآن وهل نجحت الخطوة السابقة",
  "plan": ["الخطوة 1", "الخطوة 2"],
  "action": "move | click | double_click | right_click | type | press | hotkey | scroll | open | open_folder | focus_window | volume_up | volume_down | volume_mute | media_play_pause | wait | done | ask | fail",
  "target_name": "اسم العنصر المستهدف بوضوح",
  "x": 0,
  "y": 0,
  "text": "",
  "keys": "",
  "amount": 5,
  "reply": "رد عربي واضح ومختصر (عند done أو ask أو fail)"
}

قواعد مهمة:
- **استخدم إحداثيات عناصر UIA أولاً** متى ما ظهر العنصر المطلوب في القائمة لأنها دقيقة 100%.
- لفتح البرامج/المواقع استخدم `action="open"` (مثل: youtube, chrome, discord, calculator, notepad, explorer, أو رابط بحث مباشر مثل `https://www.youtube.com/results?search_query=...`).
- للتحكم بالصوت والوسائط استخدم `volume_up` / `volume_down` / `volume_mute` / `media_play_pause`.
- لعرض محتويات مجلد استخدم `open_folder` بمساره الكامل.
- ممنوع تنفيذ حذف أو إرسال رسائل أو شراء أو التعامل مع كلمات مرور من تلقاء نفسك.
- عند الغموض أرجع `action="ask"` مع سؤال واحد واضح بالعربية.
- عند اكتمال المهمة أرجع `action="done"` مع ملخص عربي قصير للنتيجة.
"""


def get_status() -> Dict[str, Any]:
    return dict(STATE)


def stop_active() -> Dict[str, Any]:
    _STOP.set()
    STATE["running"] = False
    STATE["status"] = "stopped"
    STATE["last_action"] = "تم الإيقاف الفوري."
    STATE["updated_at"] = time.time()
    pilot_cursor.hide()
    return get_status()


def confirm_pending(confirmation_id: str) -> Dict[str, Any]:
    entry = safety_guard.pop_pending(confirmation_id)
    if not entry:
        return {"status": "error", "reply": "طلب التأكيد غير موجود أو انتهت صلاحيته."}
    STATE["pending_confirmation"] = None
    return run_task_sync(entry["task"], max_steps=12, approved=True)


def reject_pending(confirmation_id: str) -> Dict[str, Any]:
    entry = safety_guard.pop_pending(confirmation_id)
    STATE["pending_confirmation"] = None
    STATE["status"] = "idle"
    STATE["last_reply"] = "تم إلغاء الإجراء بناءً على رفضك."
    STATE["updated_at"] = time.time()
    if not entry:
        return {"status": "cancelled", "reply": "تم الإلغاء."}
    return {"status": "cancelled", "reply": f"تم رفض تنفيذ «{entry['task']}» لحمايتك."}


def run_task_sync(
    task: str,
    max_steps: int = 12,
    approved: bool = False,
) -> Dict[str, Any]:
    """Run a Vision & Control task with safety gating, UIA+Vision planning, and preemption."""
    global _TASK_GEN

    # Safety Gate #1: inspect the user's goal BEFORE touching the computer.
    if not approved:
        risk, reason = safety_guard.check_task_safety(task)
        if risk == safety_guard.StepRisk.BLOCKED:
            return {"status": "blocked", "reply": reason, "history": []}
        if risk == safety_guard.StepRisk.CONFIRM:
            pending = safety_guard.create_pending(task, reason)
            STATE["pending_confirmation"] = pending
            STATE["status"] = "needs_confirmation"
            STATE["last_reply"] = reason
            STATE["updated_at"] = time.time()
            return {
                "status": "needs_confirmation",
                "confirmation_id": pending["confirmation_id"],
                "reply": reason,
                "history": [],
            }

    # Preempt any older running task so the newest command always wins.
    with _GEN_LOCK:
        _TASK_GEN += 1
        my_gen = _TASK_GEN
        _STOP.set()

    if not _LOCK.acquire(timeout=2.5):
        return {"status": "busy", "reply": "جاري إيقاف المهمة السابقة، حاول مجدداً بعد لحظة.", "history": []}

    with _GEN_LOCK:
        if my_gen != _TASK_GEN:
            _LOCK.release()
            return {"status": "superseded", "reply": "", "history": []}
        _STOP.clear()

    STATE.update(
        {
            "running": True,
            "task": task,
            "step": 0,
            "max_steps": max_steps,
            "plan": [],
            "history": [],
            "last_action": f"بدء تحليل المهمة: {task[:45]}",
            "last_reply": "",
            "pending_confirmation": None,
            "status": "running",
            "updated_at": time.time(),
        }
    )
    pilot_cursor.show(label="Samir Vision", color="#00d4ff")
    safety_guard.start_esc_watcher(_STOP, lambda: STATE["running"])

    history: List[str] = []
    final_reply = "انتهت المهمة."
    status = "done"

    def _cancelled() -> bool:
        return _STOP.is_set() or my_gen != _TASK_GEN

    try:
        for step_num in range(1, max_steps + 1):
            if _cancelled():
                status = "superseded" if my_gen != _TASK_GEN else "stopped"
                final_reply = "تم إيقاف المهمة." if status == "stopped" else ""
                break

            STATE["step"] = step_num
            STATE["updated_at"] = time.time()

            ui = screen_vision.inspect_active_ui(max_elements=30)
            STATE["window_title"] = ui.get("window_title", "")
            # Privacy Gate: pause screenshot upload if a password field is focused!
            if ui.get("has_password_field"):
                status = "needs_user"
                final_reply = "رصدت حقل كلمة مرور على الشاشة. لأمانك، أوقفت التقاط الشاشة — أكمل إدخال البيانات بنفسك ثم أخبرني."
                history.append(f"خطوة {step_num}: إيقاف أمان (حقل كلمة مرور)")
                break

            img_b64, real_w, real_h = screen_vision.capture_screen_jpeg(with_grid=True)
            windows = controller.list_windows(limit=12)
            elem_lines = "\n".join(
                f"- [{e['type']}] \"{e['name']}\" @ ({e['x']}, {e['y']})"
                for e in ui.get("elements", [])[:25]
            ) or "(لم تُرصد عناصر UIA — اعتمد على الصورة)"
            hist_lines = "\n".join(f"- {h}" for h in history[-8:]) or "(لا توجد خطوات سابقة)"

            user_prompt = (
                f"هدف المستخدم: {task}\n"
                f"أبعاد الشاشة: {real_w}x{real_h}\n"
                f"النافذة النشطة: {ui.get('window_title', '')}\n"
                f"النوافذ المفتوحة: {', '.join(windows)}\n"
                f"عناصر الواجهة الحقيقية (UIA):\n{elem_lines}\n"
                f"الخطوات السابقة:\n{hist_lines}\n"
                "اختر الخطوة التالية وأرجع JSON فقط."
            )

            decision = screen_vision.ask_vision_planner(_PLANNER_PROMPT, user_prompt, img_b64)
            if _cancelled():
                status = "superseded" if my_gen != _TASK_GEN else "stopped"
                final_reply = "تم إيقاف المهمة." if status == "stopped" else ""
                break

            if isinstance(decision.get("plan"), list) and decision["plan"]:
                STATE["plan"] = [str(p) for p in decision["plan"][:8]]

            action = str(decision.get("action") or "").strip().lower()
            thought = str(decision.get("thought") or "").strip()

            if action == "done":
                status = "done"
                final_reply = str(decision.get("reply") or "تم تنفيذ المهمة بنجاح.")
                history.append(f"خطوة {step_num}: اكتمل — {final_reply}")
                pilot_cursor.pulse(label="اكتمل ✓", color="#2ecc71")
                break
            if action == "ask":
                status = "needs_user"
                final_reply = str(decision.get("reply") or "هل يمكنك توضيح المطلوب؟")
                history.append(f"خطوة {step_num}: سؤال — {final_reply}")
                break
            if action == "fail":
                status = "error"
                final_reply = str(decision.get("reply") or "تعذّر إكمال المهمة.")
                history.append(f"خطوة {step_num}: تعذّر — {final_reply}")
                pilot_cursor.pulse(label="تعذّر", color="#ff4b41")
                break

            # Safety Gate #2: inspect the planned step BEFORE executing.
            if not approved:
                srisk, sreason = safety_guard.check_step_safety(decision)
                if srisk == safety_guard.StepRisk.BLOCKED:
                    status = "blocked"
                    final_reply = sreason
                    history.append(f"خطوة {step_num}: محظور — {sreason}")
                    break
                if srisk == safety_guard.StepRisk.CONFIRM:
                    pending = safety_guard.create_pending(task, sreason, decision)
                    STATE["pending_confirmation"] = pending
                    status = "needs_confirmation"
                    final_reply = sreason
                    history.append(f"خطوة {step_num}: بانتظار موافقتك — {sreason}")
                    return {
                        "status": "needs_confirmation",
                        "confirmation_id": pending["confirmation_id"],
                        "reply": sreason,
                        "history": history,
                    }

            summary = controller.execute_step(decision)
            entry = f"خطوة {step_num}: {summary}" + (f" — {thought[:60]}" if thought else "")
            history.append(entry)
            STATE["last_action"] = entry
            STATE["history"] = list(history)
            STATE["updated_at"] = time.time()
            time.sleep(0.45)
        else:
            status = "stopped"
            final_reply = "وصلت إلى الحد الأقصى للخطوات. أخبرني إن أردت المتابعة."
    except Exception as exc:
        logger.exception("Samir Vision & Control error")
        status = "error"
        final_reply = f"حدث خطأ في أداة Vision & Control: {exc}"
    finally:
        with _GEN_LOCK:
            if my_gen == _TASK_GEN:
                _STOP.set()
                STATE["running"] = False
                STATE["status"] = status
                STATE["last_reply"] = final_reply
                STATE["history"] = list(history)
                STATE["updated_at"] = time.time()
                pilot_cursor.hide()
        _LOCK.release()

    return {
        "status": status,
        "reply": final_reply,
        "history": history,
        "plan": STATE["plan"],
    }
