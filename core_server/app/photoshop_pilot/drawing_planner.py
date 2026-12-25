"""
مخطط ومنفّذ الرسم الأصيل من الصفر داخل Adobe Photoshop (Samir Native Photoshop Painter).

يرسم المشهد أو شخصية الأنمي **بالكامل من الصفر على لوحة بيضاء داخل Photoshop**
عبر ExtendScript بأدوات Photoshop الأصلية (تدرجات، مسارات، تظليل MULTIPLY،
إضاءة حواف SCREEN، خطوط حبر، ومؤثرات سينمائية) — **بدون توليد أي صورة بالذكاء الاصطناعي**.
"""
from __future__ import annotations

import logging
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.photoshop_pilot import ps_bridge
from app.photoshop_pilot.anime_cinematic import (
    ANIME_CINEMATIC_STYLES,
    detect_anime_style_and_canvas,
)
from app.photoshop_pilot.native_drawer import (
    build_native_drawing_stages,
    render_all_stages_jsx,
)

logger = logging.getLogger("samir.photoshop.planner")

_LOCK = threading.Lock()
_PAUSE_EVENT = threading.Event()
_PAUSE_EVENT.set()
_CANCEL_EVENT = threading.Event()
_DONE_EVENT = threading.Event()
_DONE_EVENT.set()
_THREAD: Optional[threading.Thread] = None

STATE: Dict[str, Any] = {
    "status": "idle",          # idle | running | paused | done | cancelled | error
    "prompt": "",
    "style": "anime_cinematic",
    "style_label": "أنمي سينمائي متكامل",
    "aspect": "16:9",
    "aspect_label": "سينمائي عريض (16:9)",
    "doc_name": "",
    "width": 1920,
    "height": 1080,
    "stage_index": 0,
    "total_stages": 9,
    "current_stage": "",
    "stages_completed": [],
    "layers_created": [],
    "psd_path": "",
    "png_path": "",
    "preview_url": "",
    "engine": "Photoshop Native ExtendScript (رسم من الصفر)",
    "message": "",
    "error": "",
    "updated_at": 0.0,
}

_COLOR_KEYWORDS = {
    "أزرق": "#12264f",
    "زرقاء": "#12264f",
    "أحمر": "#5c141d",
    "حمراء": "#5c141d",
    "بنفسجي": "#2f184b",
    "بنفسجية": "#2f184b",
    "أسود": "#0b0d14",
    "سوداء": "#0b0d14",
    "داكن": "#10141f",
    "داكنة": "#10141f",
    "أبيض": "#eef2f7",
    "بيضاء": "#eef2f7",
    "ذهبي": "#5e4312",
    "ذهبية": "#5e4312",
    "أخضر": "#113b2c",
    "خضراء": "#113b2c",
    "سماوي": "#134e6f",
    "وردي": "#5e1f45",
}


def _update_state(**kwargs: Any) -> None:
    with _LOCK:
        STATE.update(kwargs)
        STATE["updated_at"] = time.time()


def get_status() -> Dict[str, Any]:
    with _LOCK:
        snap = dict(STATE)
        snap["stages_completed"] = list(STATE.get("stages_completed", []))
        snap["layers_created"] = list(STATE.get("layers_created", []))
    snap["photoshop_installed"] = ps_bridge.find_photoshop_exe() is not None
    snap["photoshop_running"] = ps_bridge.is_photoshop_running()
    return snap


def plan_drawing(
    prompt: str,
    width: int = 0,
    height: int = 0,
    style: str = "auto",
    aspect: str = "auto",
) -> Dict[str, Any]:
    """يُرجع خطة الكانفاس والستايل الأنسب للرسم الأصيل داخل Photoshop."""
    info = detect_anime_style_and_canvas(prompt, requested_style=style, requested_aspect=aspect)
    if width > 0 and height > 0:
        info["target_w"] = int(width)
        info["target_h"] = int(height)
    return info


def _publish_web_preview(png_path: Path, slug: str) -> str:
    """ينسخ المعاينة النهائية إلى web_console/generated لعرضها فوراً في المحادثة وواجهة الرسام."""
    try:
        from app.tools.image_generation_tool import IMAGES_DIR, _record_session_image

        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        out_name = f"samir_ps_native_{slug}_{int(time.time())}.png"
        dst = IMAGES_DIR / out_name
        shutil.copy2(png_path, dst)
        _record_session_image(dst)
        return f"/static/generated/{out_name}"
    except Exception as e:
        logger.warning("Failed publishing Photoshop preview to web_console/generated: %s", e)
        return ""


def _wait_if_paused() -> bool:
    """ينتظر عند الإيقاف المؤقت ويرجع True إذا تم الإلغاء."""
    while not _PAUSE_EVENT.is_set():
        if _CANCEL_EVENT.is_set():
            return True
        time.sleep(0.25)
    return _CANCEL_EVENT.is_set()


def _worker(
    prompt: str,
    width: int = 0,
    height: int = 0,
    reference_image_b64: Optional[str] = None,
    style: str = "auto",
    aspect: str = "auto",
) -> None:
    try:
        plan = plan_drawing(prompt, width=width, height=height, style=style, aspect=aspect)
        style_key = plan["style_key"]
        style_cfg = plan["style_cfg"]
        target_w, target_h = plan["target_w"], plan["target_h"]

        ts = int(time.time())
        doc_name = f"Samir_Native_{style_key}_{ts}"
        project_dir = ps_bridge.BASE_OUT_DIR / doc_name
        project_dir.mkdir(parents=True, exist_ok=True)

        psd_path = project_dir / f"{doc_name}.psd"
        png_path = project_dir / f"{doc_name}.png"
        has_ps = ps_bridge.find_photoshop_exe() is not None

        # بناء خطوات الرسم الأصيل من الصفر داخل Photoshop
        spec, layers = build_native_drawing_stages(
            prompt=prompt,
            style_key=style_key,
            width=target_w,
            height=target_h,
        )
        total_stages = len(layers)

        _update_state(
            status="running",
            prompt=prompt,
            style=style_key,
            style_label=style_cfg.get("label_ar", style_key),
            aspect=plan["aspect_key"],
            aspect_label=plan["aspect_label"],
            doc_name=doc_name,
            width=target_w,
            height=target_h,
            stage_index=0,
            total_stages=total_stages,
            current_stage=f"تجهيز لوحة فارغة لرسم «{spec.get('char_label', 'المشهد')}» من الصفر...",
            stages_completed=[],
            layers_created=[],
            psd_path="",
            png_path="",
            preview_url="",
            engine="Photoshop Native ExtendScript (رسم يدوي برمجي من الصفر)",
            message="",
            error="",
        )

        if not has_ps:
            _update_state(
                status="error",
                error="الرسم المباشر من الصفر يتطلب تشغيل السيرفر المحلي على ويندوز مع Adobe Photoshop مثبّت.",
                current_stage="Adobe Photoshop غير مثبّت على هذا الجهاز",
            )
            return

        if _wait_if_paused():
            _update_state(status="cancelled", current_stage="تم إلغاء الرسم")
            return

        ps_bridge.ensure_photoshop_open()

        marker = ps_bridge.SCRIPTS_DIR / f"{doc_name}_all.ok"
        progress_file = ps_bridge.SCRIPTS_DIR / f"{doc_name}_progress.txt"
        for f_clean in (marker, progress_file, marker.with_suffix(".err")):
            if f_clean.exists():
                try:
                    f_clean.unlink()
                except Exception:
                    pass

        jsx = render_all_stages_jsx(
            doc_name=doc_name,
            width=target_w,
            height=target_h,
            layers=layers,
            save_psd_path=str(psd_path),
            export_png_path=str(png_path),
            progress_file=str(progress_file),
            done_marker=str(marker),
        )
        # Launch single JSX script (no repeated popup dialogs!) and monitor live progress file
        _update_state(
            stage_index=1,
            current_stage=f"يرسم سمير في Photoshop (1/{total_stages}): {layers[0]['name']}",
        )
        launch_res = ps_bridge.run_jsx(jsx, label=f"native_{style_key}", wait_marker=None)
        if not launch_res.get("ok"):
            _update_state(status="error", error=launch_res.get("error", "فشل تشغيل سكربت Photoshop"))
            return

        err_file = marker.with_suffix(".err")
        last_seen_idx = 0
        deadline = time.time() + 180.0
        while time.time() < deadline:
            if _CANCEL_EVENT.is_set():
                _update_state(status="cancelled", current_stage="تم إلغاء الرسم")
                return
            if progress_file.exists():
                try:
                    txt = progress_file.read_text(encoding="utf-8", errors="ignore").strip()
                    step_num = int(txt) if txt.isdigit() else 0
                except Exception:
                    step_num = last_seen_idx
                if step_num > last_seen_idx:
                    with _LOCK:
                        for i in range(last_seen_idx, min(step_num, total_stages)):
                            ly = layers[i]
                            STATE["stages_completed"].append(ly["name"])
                            STATE["layers_created"].append({
                                "name": ly["name"],
                                "blend_mode": ly.get("blend", "NORMAL"),
                                "opacity": ly.get("opacity", 100),
                            })
                        STATE["stage_index"] = min(step_num, total_stages)
                        if step_num < total_stages:
                            STATE["current_stage"] = f"يرسم سمير في Photoshop ({step_num + 1}/{total_stages}): {layers[step_num]['name']}"
                        else:
                            STATE["current_stage"] = "حفظ ملف PSD و PNG النهائيين..."
                        STATE["updated_at"] = time.time()
                    last_seen_idx = step_num
            if marker.exists():
                break
            if err_file.exists():
                err_txt = err_file.read_text(encoding="utf-8", errors="replace")
                logger.warning("Photoshop native JSX error: %s", err_txt)
                break
            time.sleep(0.35)

        if not STATE.get("layers_created") and marker.exists():
            with _LOCK:
                for ly in layers:
                    STATE["stages_completed"].append(ly["name"])
                    STATE["layers_created"].append({
                        "name": ly["name"],
                        "blend_mode": ly.get("blend", "NORMAL"),
                        "opacity": ly.get("opacity", 100),
                    })

        preview_url = _publish_web_preview(png_path, style_key) if png_path.exists() else ""
        msg = (
            f"رسم سمير «{spec.get('char_label', prompt)}» بالكامل من الصفر داخل Adobe Photoshop "
            f"بستايل «{style_cfg['label_ar']}» على {len(layers)} طبقات حقيقية قابلة للتعديل "
            "(بدون توليد أي صورة خارجية)، وتم حفظ ملف PSD و PNG."
        )
        _update_state(
            status="done",
            stage_index=total_stages,
            current_stage="اكتمل الرسم من الصفر داخل Photoshop",
            psd_path=str(psd_path) if psd_path.exists() else "",
            png_path=str(png_path) if png_path.exists() else "",
            preview_url=preview_url,
            message=msg,
        )
    except Exception as exc:
        logger.exception("Native Photoshop drawing worker failed")
        _update_state(status="error", error=str(exc), current_stage="خطأ أثناء الرسم")
    finally:
        _DONE_EVENT.set()


def start_drawing_job(
    prompt: str,
    width: int = 0,
    height: int = 0,
    reference_image_b64: Optional[str] = None,
    style: str = "auto",
    aspect: str = "auto",
) -> Dict[str, Any]:
    """يبدأ مهمة الرسم من الصفر داخل Photoshop في الخلفية ويرجع الحالة الأولية فوراً."""
    global _THREAD
    with _LOCK:
        if _THREAD and _THREAD.is_alive() and STATE.get("status") in ("running", "paused"):
            _CANCEL_EVENT.set()
            _PAUSE_EVENT.set()
    if _THREAD and _THREAD.is_alive():
        _THREAD.join(timeout=3.0)

    _CANCEL_EVENT.clear()
    _PAUSE_EVENT.set()
    _DONE_EVENT.clear()

    plan = plan_drawing(prompt, width=width, height=height, style=style, aspect=aspect)
    _THREAD = threading.Thread(
        target=_worker,
        args=(prompt, width, height, reference_image_b64, style, aspect),
        daemon=True,
        name="SamirNativePhotoshopWorker",
    )
    _THREAD.start()
    return {
        "ok": True,
        "status": "running",
        "style": plan["style_key"],
        "style_label": plan["style_cfg"]["label_ar"],
        "aspect": plan["aspect_key"],
        "width": plan["target_w"],
        "height": plan["target_h"],
        "message": f"بدأ سمير الرسم من الصفر بستايل «{plan['style_cfg']['label_ar']}» بدقة {plan['target_w']}×{plan['target_h']} داخل Photoshop!",
    }


def run_drawing_job_sync(
    prompt: str,
    width: int = 0,
    height: int = 0,
    reference_image_b64: Optional[str] = None,
    style: str = "auto",
    aspect: str = "auto",
    timeout_s: float = 220.0,
) -> Dict[str, Any]:
    """يشغّل مهمة الرسم من الصفر وينتظر اكتمالها لإرجاع النتيجة والروابط كاملة."""
    start_drawing_job(
        prompt=prompt,
        width=width,
        height=height,
        reference_image_b64=reference_image_b64,
        style=style,
        aspect=aspect,
    )
    finished = _DONE_EVENT.wait(timeout=timeout_s)
    snap = get_status()
    if not finished:
        snap["ok"] = True
        snap["still_running"] = True
        snap["message"] = (
            "اللوحة ما زالت تُرسم طبقة تلو الأخرى داخل Photoshop، يمكنك متابعة التقدم من لوحة الرسام."
        )
        return snap
    snap["ok"] = snap.get("status") == "done"
    return snap


def pause_job() -> Dict[str, Any]:
    _PAUSE_EVENT.clear()
    _update_state(status="paused", current_stage="متوقف مؤقتاً بأمر المستخدم")
    return {"ok": True, "status": "paused", "message": "تم إيقاف الرسم مؤقتاً."}


def resume_job() -> Dict[str, Any]:
    _PAUSE_EVENT.set()
    _update_state(status="running", current_stage="استئناف الرسم داخل Photoshop")
    return {"ok": True, "status": "running", "message": "تم استئناف الرسم داخل Photoshop."}


def cancel_job() -> Dict[str, Any]:
    _CANCEL_EVENT.set()
    _PAUSE_EVENT.set()
    _update_state(status="cancelled", current_stage="تم إلغاء الرسم")
    return {"ok": True, "status": "cancelled", "message": "تم إلغاء عملية الرسم."}


def undo_last() -> Dict[str, Any]:
    ok = ps_bridge.send_ps_shortcut("undo")
    return {"ok": ok, "message": "تم التراجع عن آخر خطوة في Photoshop." if ok else "Photoshop غير مفتوح حالياً."}


def redo_last() -> Dict[str, Any]:
    ok = ps_bridge.send_ps_shortcut("redo")
    return {"ok": ok, "message": "تمت إعادة الخطوة في Photoshop." if ok else "Photoshop غير مفتوح حالياً."}


def _tweak_photoshop_layers(
    target_layers: List[str],
    visible: Optional[bool] = None,
    opacity: Optional[float] = None,
    fill_hex: Optional[str] = None,
    label: str = "tweak",
) -> bool:
    if not ps_bridge.find_photoshop_exe():
        return False
    snap = get_status()
    doc_name = snap.get("doc_name") or "Samir_Native"
    psd_path = snap.get("psd_path") or None
    png_path = snap.get("png_path") or None
    marker = ps_bridge.SCRIPTS_DIR / f"{doc_name}_{label}_{int(time.time())}.ok"
    jsx = ps_bridge.build_layer_tweak_jsx(
        doc_name=doc_name,
        target_layers=target_layers,
        visible=visible,
        opacity=opacity,
        fill_hex=fill_hex,
        save_psd_path=psd_path,
        export_png_path=png_path,
        done_marker=str(marker),
    )
    res = ps_bridge.run_jsx(jsx, label=label, wait_marker=marker, timeout_s=25.0)
    ok = bool(res.get("ok")) if isinstance(res, dict) else bool(res)
    if ok and png_path and Path(png_path).exists():
        preview_url = _publish_web_preview(Path(png_path), "edited")
        if preview_url:
            _update_state(preview_url=preview_url)
    return ok


def apply_live_command(cmd: str) -> Dict[str, Any]:
    """ينفّذ الأوامر الحية أثناء أو بعد الرسم داخل Photoshop (تعديل طبقات، سكيتش، توهج، حبر، إطار، تراجع)."""
    low = (cmd or "").strip().lower()
    if any(k in low for k in ("تراجع", "undo", "ارجع")):
        return undo_last()
    if any(k in low for k in ("أعد", "اعادة", "إعادة", "redo")):
        return redo_last()
    if any(k in low for k in ("أوقف مؤقت", "توقف مؤقت", "pause", "استنى")):
        return pause_job()
    if any(k in low for k in ("كمل", "واصل", "استأنف", "resume")):
        return resume_job()
    if any(k in low for k in ("ألغ", "الغ", "إلغاء", "الغاء", "cancel", "اقفل الرسم")):
        return cancel_job()

    if any(k in low for k in ("سكيتش", "تخطيط", "sketch")):
        hide = any(w in low for w in ("شيل", "احذف", "اخف", "إخفاء", "بدون", "hide", "off"))
        ok = _tweak_photoshop_layers(["Sketch", "التخطيط"], visible=not hide, label="sketch_vis")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": ("تم إخفاء طبقة التخطيط المبدئي." if hide else "تم إظهار طبقة التخطيط المبدئي (Sketch).")
            if ok
            else "تعذّر تعديل طبقة السكيتش في Photoshop.",
        }

    if any(k in low for k in ("إطار", "اطار", "شريط", "bars", "cinema", "حواف")):
        hide = any(w in low for w in ("شيل", "احذف", "اخف", "إخفاء", "بدون", "الغ", "remove", "hide", "off"))
        ok = _tweak_photoshop_layers(["الإطار السينمائي", "Cinema"], visible=not hide, label="cinema_bars")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": ("تم إخفاء الإطار السينمائي في Photoshop." if hide else "تم إظهار الإطار السينمائي في Photoshop.")
            if ok
            else "تعذّر تعديل طبقة الإطار السينمائي في Photoshop.",
        }

    if any(k in low for k in ("توهج", "إضاءة", "اضاءة", "لمعة", "bloom", "glow", "rim")):
        boost = not any(w in low for w in ("خفف", "قلل", "اخف", "شيل", "بدون", "low", "off"))
        op = 98.0 if boost else 25.0
        ok = _tweak_photoshop_layers(["Rim Light", "اللمعة", "FX", "المؤثرات", "Anime Bloom"], opacity=op, label="glow_tweak")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": (f"تم {'تقوية' if boost else 'تخفيف'} الإضاءة والمؤثرات إلى {int(op)}% في Photoshop.")
            if ok
            else "تعذّر تعديل طبقات الإضاءة في Photoshop.",
        }

    if any(k in low for k in ("حبر", "خطوط", "تحديد", "lineart", "ink")):
        boost = not any(w in low for w in ("خفف", "قلل", "اخف", "ناعم"))
        op = 100.0 if boost else 35.0
        ok = _tweak_photoshop_layers(["Ink Lineart", "خطوط الحبر"], opacity=op, label="ink_tweak")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": (f"تم {'توضيح' if boost else 'تنعيم'} طبقة خطوط الحبر إلى {int(op)}% في Photoshop.")
            if ok
            else "تعذّر تعديل طبقة الحبر في Photoshop.",
        }

    if any(k in low for k in ("ظل", "ظلال", "تظليل", "shadow")):
        boost = not any(w in low for w in ("خفف", "قلل", "افتح"))
        op = 85.0 if boost else 25.0
        ok = _tweak_photoshop_layers(["Cel Shadows", "الظلال", "Cinematic Depth"], opacity=op, label="shadow_tweak")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": (f"تم {'تعميق' if boost else 'تخفيف'} طبقة الظلال السيلوليدية إلى {int(op)}% في Photoshop.")
            if ok
            else "تعذّر تعديل طبقة الظلال في Photoshop.",
        }

    if any(k in low for k in ("خلفية", "خلفيه", "background", "bg")):
        hex_match = re.search(r"#[0-9a-fA-F]{6}", cmd)
        chosen_hex = hex_match.group(0) if hex_match else ""
        if not chosen_hex:
            for k_ar, k_hex in _COLOR_KEYWORDS.items():
                if k_ar in low:
                    chosen_hex = k_hex
                    break
        if chosen_hex:
            ok = _tweak_photoshop_layers(["الخلفية", "Backdrop"], fill_hex=chosen_hex, label="backdrop_color")
            return {
                "ok": ok,
                "preview_url": get_status().get("preview_url", ""),
                "message": f"تم تغيير لون طبقة الخلفية إلى {chosen_hex} في Photoshop." if ok else "تعذّر تعديل الخلفية.",
            }

    return {
        "ok": False,
        "message": "أمر التعديل غير معروف. جرّب: تراجع، أظهر السكيتش، زيد التوهج، وضح الخطوط، شيل الإطار السينمائي، أو غيّر الخلفية للأزرق.",
    }
