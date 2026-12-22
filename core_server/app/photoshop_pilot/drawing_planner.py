"""Smart digital-artist planner & live state tracker for Samir Photoshop Pilot Mode.

Uses Samir's existing FREE LLM (Gemini/Groq) to plan layered drawings:
Background -> Sketch -> Lineart -> Base Colors -> Shadows/Lighting -> Details -> Save PSD.
Supports Pause / Resume / Cancel, live mid-drawing edits, Undo/Redo, and real ETA tracking.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.photoshop_pilot import ps_bridge
from app.tools import pilot_cursor
from app.vision_control import screen_vision

logger = logging.getLogger("samir.photoshop.planner")

_LOCK = threading.Lock()
_PAUSE_EVENT = threading.Event()
_CANCEL_EVENT = threading.Event()
_PAUSE_EVENT.set()  # not paused by default

STATE: Dict[str, Any] = {
    "enabled": False,
    "status": "idle",  # idle | planning | drawing | paused | done | cancelled | error
    "prompt": "",
    "project_name": "",
    "psd_path": "",
    "preview_png": "",
    "current_step": "",
    "completed_steps": [],
    "total_steps": 0,
    "elapsed_s": 0.0,
    "estimated_remaining_s": None,
    "started_at": 0.0,
    "last_error": "",
    "step_durations": [],
    "log": [],
}

_ARTIST_SYSTEM_PROMPT = """أنت فنان رقمي محترف يعمل داخل Adobe Photoshop (1000×1000 بكسل).
حلل طلب المستخدم وأرجع خطة رسم منظّمة على طبقات بصيغة JSON واحدة فقط (بدون أي نص خارج JSON):

{
  "project_name": "اسم_المشروع_بالانجليزي_بدون_مسافات",
  "layers": [
    {
      "stage": "background | sketch | lineart | base_colors | shadows | lighting | details",
      "name": "اسم الطبقة بالعربية أو الإنجليزية",
      "opacity": 100,
      "blend_mode": "NORMAL | MULTIPLY | SCREEN | OVERLAY | SOFTLIGHT",
      "shapes": [
        {"type": "background", "color": "#1e3a5f"},
        {"type": "ellipse", "x1": 300, "y1": 220, "x2": 700, "y2": 620, "color": "#ffd2b0", "stroke_width": 6, "stroke_color": "#1f1f1f"},
        {"type": "rect", "x1": 350, "y1": 610, "x2": 650, "y2": 900, "color": "#2563eb", "stroke_width": 5, "stroke_color": "#1f1f1f"},
        {"type": "polygon", "points": [[300,320],[500,120],[700,320]], "color": "#2c2c34", "stroke_width": 4, "stroke_color": "#111111"},
        {"type": "text", "text": "SAMIR", "x1": 420, "y1": 940, "size": 44, "color": "#ffffff"}
      ]
    }
  ]
}

قواعد فنية مهمة:
- أنشئ من 4 إلى 6 طبقات متدرجة (background → base_colors → details → shadows → lighting).
- استخدم نسباً متناسقة ومركّزة داخل لوحة 1000×1000.
- حافظ على التزام دقيق بكل تفاصيل وصف المستخدم (الألوان، الملامح، الخلفية، النصوص).
- للظلال استخدم طبقة blend_mode="MULTIPLY" و opacity=35..50.
- للإضاءة واللمعات استخدم طبقة blend_mode="SCREEN" أو "NORMAL" بلون فاتح.
"""


def _extract_json(raw: str) -> Dict[str, Any]:
    m = re.search(r"\{[\s\S]*\}", (raw or "").strip())
    if not m:
        raise ValueError(f"لم يُرجع نموذج التخطيط JSON صالحاً: {(raw or '')[:160]}")
    return json.loads(m.group(0))


def _fallback_cartoon_plan(prompt: str) -> Dict[str, Any]:
    """Safe offline fallback blueprint if cloud LLM is temporarily unreachable."""
    return {
        "project_name": f"samir_art_{int(time.time())}",
        "layers": [
            {
                "stage": "background",
                "name": "الخلفية",
                "opacity": 100,
                "blend_mode": "NORMAL",
                "shapes": [{"type": "background", "color": "#1e3a5f"}],
            },
            {
                "stage": "base_colors",
                "name": "الجسم والرأس",
                "opacity": 100,
                "blend_mode": "NORMAL",
                "shapes": [
                    {"type": "rect", "x1": 360, "y1": 620, "x2": 640, "y2": 930, "color": "#2563eb", "stroke_width": 6, "stroke_color": "#111827"},
                    {"type": "ellipse", "x1": 310, "y1": 210, "x2": 690, "y2": 620, "color": "#ffd6b5", "stroke_width": 6, "stroke_color": "#111827"},
                ],
            },
            {
                "stage": "details",
                "name": "الملامح والشعر",
                "opacity": 100,
                "blend_mode": "NORMAL",
                "shapes": [
                    {"type": "polygon", "points": [[295, 340], [340, 175], [500, 125], [660, 180], [705, 340], [630, 270], [500, 240], [370, 275]], "color": "#1f2937", "stroke_width": 5, "stroke_color": "#0f172a"},
                    {"type": "ellipse", "x1": 385, "y1": 365, "x2": 455, "y2": 435, "color": "#ffffff", "stroke_width": 4, "stroke_color": "#111827"},
                    {"type": "ellipse", "x1": 545, "y1": 365, "x2": 615, "y2": 435, "color": "#ffffff", "stroke_width": 4, "stroke_color": "#111827"},
                    {"type": "ellipse", "x1": 412, "y1": 385, "x2": 442, "y2": 420, "color": "#111827"},
                    {"type": "ellipse", "x1": 558, "y1": 385, "x2": 588, "y2": 420, "color": "#111827"},
                    {"type": "ellipse", "x1": 450, "y1": 500, "x2": 550, "y2": 545, "color": "#ef4444", "stroke_width": 3, "stroke_color": "#7f1d1d"},
                ],
            },
            {
                "stage": "shadows",
                "name": "الظلال",
                "opacity": 38,
                "blend_mode": "MULTIPLY",
                "shapes": [
                    {"type": "ellipse", "x1": 510, "y1": 240, "x2": 690, "y2": 620, "color": "#7c3f2c"},
                ],
            },
            {
                "stage": "lighting",
                "name": "الإضاءة واللمعة",
                "opacity": 85,
                "blend_mode": "NORMAL",
                "shapes": [
                    {"type": "ellipse", "x1": 418, "y1": 390, "x2": 428, "y2": 400, "color": "#ffffff"},
                    {"type": "ellipse", "x1": 564, "y1": 390, "x2": 574, "y2": 400, "color": "#ffffff"},
                ],
            },
        ],
    }


def plan_drawing(prompt: str, reference_image_b64: Optional[str] = None) -> Dict[str, Any]:
    """Ask Samir's free LLM (Gemini -> Groq fallback) to generate a layered Photoshop blueprint."""
    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    user_content: Any = f"ارسم داخل Photoshop ما يلي بدقة على طبقات: {prompt}"
    if reference_image_b64:
        user_content = [
            {"type": "text", "text": f"أعد رسم هذا المرجع بنفس التفاصيل والألوان داخل Photoshop: {prompt}"},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{reference_image_b64}"}},
        ]

    if gemini_key:
        try:
            r = httpx.post(
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                headers={"Authorization": f"Bearer {gemini_key}"},
                json={
                    "model": settings.GEMINI_MODEL or "gemini-3.5-flash-lite",
                    "messages": [
                        {"role": "system", "content": _ARTIST_SYSTEM_PROMPT},
                        {"role": "user", "content": user_content},
                    ],
                    "temperature": 0.25,
                    "max_tokens": 1800,
                },
                timeout=35.0,
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        except Exception as exc:
            logger.warning("Photoshop planner Gemini error (%s); trying Groq/fallback", exc)

    groq_key = (settings.GROQ_API_KEY or "").strip()
    if groq_key:
        try:
            r = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={
                    "model": "qwen/qwen3.8-27b",
                    "messages": [
                        {"role": "system", "content": _ARTIST_SYSTEM_PROMPT},
                        {"role": "user", "content": f"ارسم داخل Photoshop: {prompt}"},
                    ],
                    "temperature": 0.25,
                    "max_tokens": 1600,
                    "reasoning_effort": "none",
                },
                timeout=25.0,
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        except Exception as exc:
            logger.warning("Photoshop planner Groq error (%s); using offline blueprint", exc)

    return _fallback_cartoon_plan(prompt)


def _worker(prompt: str, width: int, height: int, reference_image_b64: Optional[str]) -> None:
    try:
        with _LOCK:
            STATE.update(
                {
                    "enabled": True,
                    "status": "planning",
                    "prompt": prompt,
                    "current_step": "تحليل المطلوب وتخطيط الطبقات...",
                    "completed_steps": [],
                    "total_steps": 0,
                    "started_at": time.time(),
                    "elapsed_s": 0.0,
                    "estimated_remaining_s": None,
                    "last_error": "",
                    "step_durations": [],
                    "log": ["بدء تخطيط العمل الفني..."],
                }
            )

        blueprint = plan_drawing(prompt, reference_image_b64)
        layers = blueprint.get("layers") or []
        if not layers:
            raise ValueError("خطة الرسم فارغة.")

        proj_name = re.sub(r"[^A-Za-z0-9_-]", "_", str(blueprint.get("project_name") or f"samir_art_{int(time.time())}"))[:40]
        psd_path = ps_bridge.BASE_OUT_DIR / f"{proj_name}.psd"
        png_path = ps_bridge.BASE_OUT_DIR / f"{proj_name}.png"

        with _LOCK:
            STATE["project_name"] = proj_name
            STATE["psd_path"] = str(psd_path)
            STATE["preview_png"] = str(png_path)
            STATE["total_steps"] = len(layers)
            STATE["status"] = "drawing"

        if not ps_bridge.ensure_photoshop_open():
            raise RuntimeError("تعذّر فتح Adobe Photoshop 2020.")

        pilot_cursor.show(label="سمير • وضع الرسام 🎨", color="#31A8FF")

        for idx, layer in enumerate(layers, 1):
            if _CANCEL_EVENT.is_set():
                with _LOCK:
                    STATE["status"] = "cancelled"
                    STATE["current_step"] = "تم إلغاء الرسم."
                    STATE["estimated_remaining_s"] = None
                return

            while not _PAUSE_EVENT.is_set():
                if _CANCEL_EVENT.is_set():
                    with _LOCK:
                        STATE["status"] = "cancelled"
                    return
                time.sleep(0.25)

            t0 = time.time()
            lname = str(layer.get("name") or f"Layer {idx}")
            with _LOCK:
                STATE["current_step"] = f"رسم طبقة {idx}/{len(layers)}: {lname}"
                STATE["log"].append(f"بدء طبقة: {lname}")

            is_last = (idx == len(layers))
            marker = ps_bridge.SCRIPTS_DIR / f"done_{proj_name}_{idx}.ok"
            if marker.exists():
                marker.unlink()

            jsx = ps_bridge.build_stage_jsx(
                doc_name=proj_name,
                width=width,
                height=height,
                stage_name=str(layer.get("stage") or f"stage_{idx}"),
                layer_name=lname,
                shapes=layer.get("shapes") or [],
                opacity=int(layer.get("opacity") or 100),
                blend_mode=str(layer.get("blend_mode") or "NORMAL"),
                create_doc=(idx == 1),
                save_psd_path=psd_path if is_last else None,
                export_png_path=png_path if is_last else None,
                done_marker=marker,
            )
            res = ps_bridge.run_jsx(jsx, label=f"طبقة: {lname}", wait_marker=marker, timeout_s=25)
            dt = round(time.time() - t0, 2)

            with _LOCK:
                STATE["step_durations"].append(dt)
                STATE["completed_steps"].append(lname)
                avg = sum(STATE["step_durations"]) / len(STATE["step_durations"])
                left = len(layers) - idx
                STATE["estimated_remaining_s"] = round(avg * left, 1) if left > 0 else 0.0
                STATE["elapsed_s"] = round(time.time() - STATE["started_at"], 1)
                if not res.get("ok"):
                    STATE["log"].append(f"تحذير في {lname}: {res.get('error', '')}")
                else:
                    STATE["log"].append(f"اكتملت طبقة {lname} ({dt}s)")

        with _LOCK:
            STATE["status"] = "done"
            STATE["current_step"] = f"اكتمل الرسم وحُفظ المشروع: {psd_path.name}"
            STATE["estimated_remaining_s"] = 0.0
            STATE["elapsed_s"] = round(time.time() - STATE["started_at"], 1)
        pilot_cursor.pulse(label="اكتمل الرسم ✓", color="#2ecc71")
    except Exception as exc:
        logger.exception("Photoshop Pilot error")
        with _LOCK:
            STATE["status"] = "error"
            STATE["last_error"] = str(exc)
            STATE["current_step"] = f"خطأ: {exc}"
            STATE["estimated_remaining_s"] = None


def start_drawing_job(
    prompt: str,
    width: int = 1000,
    height: int = 1000,
    reference_image_b64: Optional[str] = None,
) -> Dict[str, Any]:
    _CANCEL_EVENT.clear()
    _PAUSE_EVENT.set()
    threading.Thread(
        target=_worker,
        args=(prompt, int(width or 1000), int(height or 1000), reference_image_b64),
        name="samir-ps-pilot",
        daemon=True,
    ).start()
    return get_status()


def pause_job() -> Dict[str, Any]:
    _PAUSE_EVENT.clear()
    with _LOCK:
        if STATE["status"] in ("drawing", "planning"):
            STATE["status"] = "paused"
            STATE["current_step"] = "تم الإيقاف المؤقت."
    return get_status()


def resume_job() -> Dict[str, Any]:
    _PAUSE_EVENT.set()
    with _LOCK:
        if STATE["status"] == "paused":
            STATE["status"] = "drawing"
    return get_status()


def cancel_job() -> Dict[str, Any]:
    _CANCEL_EVENT.set()
    _PAUSE_EVENT.set()
    with _LOCK:
        STATE["status"] = "cancelled"
        STATE["current_step"] = "تم إلغاء الرسم."
        STATE["estimated_remaining_s"] = None
    pilot_cursor.hide()
    return get_status()


def undo_last() -> Dict[str, Any]:
    msg = ps_bridge.send_ps_shortcut("undo")
    return {"status": "ok", "reply": msg}


def redo_last() -> Dict[str, Any]:
    msg = ps_bridge.send_ps_shortcut("redo")
    return {"status": "ok", "reply": msg}


def apply_live_command(command: str) -> Dict[str, Any]:
    """Handle mid-drawing natural Arabic commands (undo, redo, background color, stop, etc.)."""
    t = (command or "").strip()
    low = t.lower()
    if re.search(r"(أوقف|اوقف|وقف|الغ|إلغاء|cancel|stop).*(رسم|الرسم)", low):
        cancel_job()
        return {"status": "cancelled", "reply": "تم إيقاف الرسم."}
    if re.search(r"(تراجع|ارجع|undo)", low):
        return undo_last()
    if re.search(r"(إعادة|اعادة|redo)", low):
        return redo_last()
    if re.search(r"(مؤقت|pause)", low):
        pause_job()
        return {"status": "paused", "reply": "تم إيقاف الرسم مؤقتاً."}
    if re.search(r"(كمل|استكمل|resume)", low):
        resume_job()
        return {"status": "drawing", "reply": "تم استكمال الرسم."}

    # Live background color edit without redrawing the rest of the artwork!
    color_map = {
        "أزرق": "#1d4ed8", "زرقاء": "#1d4ed8", "ازرق": "#1d4ed8",
        "أحمر": "#dc2626", "حمراء": "#dc2626", "احمر": "#dc2626",
        "أخضر": "#16a34a", "خضراء": "#16a34a", "اخضر": "#16a34a",
        "أسود": "#111827", "سوداء": "#111827", "اسود": "#111827",
        "أبيض": "#f8fafc", "بيضاء": "#f8fafc", "ابيض": "#f8fafc",
        "أصفر": "#eab308", "صفراء": "#eab308", "اصفر": "#eab308",
        "بنفسجي": "#7c3aed", "وردي": "#ec4899", "رمادي": "#64748b",
    }
    if re.search(r"(خلفية|الخلفية|background)", low):
        for name, hx in color_map.items():
            if name in t:
                r, g, b = ps_bridge._hex_to_rgb(hx)
                jsx = (
                    "if(app.documents.length>0){"
                    "var doc=app.activeDocument;"
                    "var bg=doc.artLayers.length?doc.artLayers[doc.artLayers.length-1]:doc.artLayers.add();"
                    "for(var i=0;i<doc.artLayers.length;i++){if(doc.artLayers[i].name.indexOf('خلف')!==-1||doc.artLayers[i].name.toLowerCase().indexOf('back')!==-1){bg=doc.artLayers[i];break;}}"
                    "doc.activeLayer=bg;"
                    f"var c=new SolidColor();c.rgb.red={r};c.rgb.green={g};c.rgb.blue={b};"
                    "doc.selection.selectAll();doc.selection.fill(c);doc.selection.deselect();"
                    "}"
                )
                ps_bridge.run_jsx(jsx, label=f"خلفية {name}")
                return {"status": "ok", "reply": f"تم تغيير لون الخلفية إلى {name} مع الحفاظ على باقي الطبقات."}

    # Otherwise start a fresh layered drawing task
    start_drawing_job(t)
    return {"status": "started", "reply": f"بدأت الرسم في Photoshop: {t}"}


def get_status() -> Dict[str, Any]:
    with _LOCK:
        snap = dict(STATE)
        if snap["status"] in ("planning", "drawing") and snap["started_at"]:
            snap["elapsed_s"] = round(time.time() - snap["started_at"], 1)
        snap["completed_steps"] = list(STATE["completed_steps"])
        snap["log"] = list(STATE["log"][-15:])
        return snap
