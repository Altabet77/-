"""
مخطط ومنفّذ الرسم السينمائي داخل Adobe Photoshop (Samir Cinematic Anime Photoshop Engine).
يقوم بتوليد اللوحة بالذكاء الاصطناعي مع تدقيق الرؤية، تفكيكها إلى 7 طبقات أنمي قابلة للتعديل،
وبنائها طبقة تلو الأخرى مباشرة داخل Adobe Photoshop وحفظ ملف PSD و PNG.
"""
from __future__ import annotations

import asyncio
import base64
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
    decompose_cinematic_anime_layers,
    detect_anime_style_and_canvas,
    render_cinematic_composite_preview,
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
    "engine": "",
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
    """يُرجع خطة الكانفاس والستايل الأنسب للرسمة السينمائية."""
    info = detect_anime_style_and_canvas(prompt, requested_style=style, requested_aspect=aspect)
    if width > 0 and height > 0:
        info["target_w"] = int(width)
        info["target_h"] = int(height)
    return info


async def _generate_cinematic_source_image(
    prompt: str,
    style_key: str,
    style_cfg: Dict[str, Any],
    gen_w: int,
    gen_h: int,
) -> tuple[Optional[Path], str]:
    """توليد اللوحة السينمائية الأساسية بالذكاء الاصطناعي مع التحسين البصري وتدقيق الرؤية."""
    from app.tools.image_generation_tool import (
        IMAGES_DIR,
        _enrich_prompt_with_qwen_or_gemini,
        _generate_with_best_engine,
        _vision_verify_image,
    )

    gen_style = style_cfg.get("gen_style", "anime_cinematic")
    enriched_prompt, neg_prompt = await _enrich_prompt_with_qwen_or_gemini(prompt, gen_style)
    suffix = style_cfg.get("prompt_suffix", "")
    full_prompt = f"{enriched_prompt}, {suffix}" if suffix else enriched_prompt
    full_neg = (
        f"{neg_prompt}, flat amateur drawing, blurry, lowres, watermark, signature, speech bubble, "
        "random text, deformed hands, extra fingers, bad anatomy"
    )

    img_url, engine_name = await _generate_with_best_engine(
        final_prompt=full_prompt,
        negative_prompt=full_neg,
        style=gen_style,
        width=gen_w,
        height=gen_h,
    )
    if not img_url:
        return None, ""

    src_path = IMAGES_DIR / Path(img_url).name
    if not src_path.exists():
        return None, engine_name

    # تدقيق الرؤية: لو الصورة لم تطابق الشخصية أو الستايل بدقة، أعد التوليد مرة واحدة بوصف مصحح
    try:
        verdict = await _vision_verify_image(src_path, prompt)
        if int(verdict.get("match_score", 8)) <= 5 and verdict.get("corrected_prompt"):
            corrected = f"{verdict['corrected_prompt']}, {suffix}" if suffix else verdict["corrected_prompt"]
            logger.info("Photoshop source vision score <= 5 (%s); regenerating with corrected prompt.", verdict.get("issues"))
            retry_url, retry_engine = await _generate_with_best_engine(
                final_prompt=corrected,
                negative_prompt=full_neg,
                style=gen_style,
                width=gen_w,
                height=gen_h,
            )
            if retry_url:
                retry_path = IMAGES_DIR / Path(retry_url).name
                if retry_path.exists():
                    src_path = retry_path
                    engine_name = retry_engine or engine_name
    except Exception as ve:
        logger.debug("Photoshop source vision check skipped: %s", ve)

    return src_path, engine_name


def _publish_web_preview(png_path: Path, slug: str) -> str:
    """ينسخ المعاينة النهائية إلى web_console/generated لعرضها فوراً في المحادثة وواجهة الرسام."""
    try:
        from app.tools.image_generation_tool import IMAGES_DIR, _record_session_image

        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        out_name = f"samir_ps_{slug}_{int(time.time())}.png"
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
        gen_w, gen_h = plan["gen_w"], plan["gen_h"]

        ts = int(time.time())
        doc_name = f"Samir_Anime_{style_key}_{ts}"
        project_dir = ps_bridge.BASE_OUT_DIR / doc_name
        layers_dir = project_dir / "layers"
        project_dir.mkdir(parents=True, exist_ok=True)
        layers_dir.mkdir(parents=True, exist_ok=True)

        psd_path = project_dir / f"{doc_name}.psd"
        png_path = project_dir / f"{doc_name}.png"
        has_ps = ps_bridge.find_photoshop_exe() is not None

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
            stage_index=1,
            total_stages=9,
            current_stage="تجهيز اللوحة السينمائية وفهم الشخصية",
            stages_completed=[],
            layers_created=[],
            psd_path="",
            png_path="",
            preview_url="",
            engine="",
            message="",
            error="",
        )

        if _wait_if_paused():
            _update_state(status="cancelled", current_stage="تم إلغاء الرسم")
            return

        # 1) الحصول على اللوحة الأساسية (إما من صورة مرجعية أو توليد بالذكاء الاصطناعي)
        src_img_path: Optional[Path] = None
        engine_name = "صورة مرجعية"
        if reference_image_b64:
            raw_b64 = reference_image_b64.split(",")[-1].strip()
            ref_file = project_dir / "reference_input.png"
            ref_file.write_bytes(base64.b64decode(raw_b64))
            src_img_path = ref_file
        else:
            src_img_path, engine_name = asyncio.run(
                _generate_cinematic_source_image(prompt, style_key, style_cfg, gen_w, gen_h)
            )

        if not src_img_path or not src_img_path.exists():
            _update_state(
                status="error",
                error="تعذّر توليد اللوحة السينمائية الأساسية من محركات الصور.",
                current_stage="فشل التوليد",
            )
            return

        with _LOCK:
            STATE["stages_completed"].append("تجهيز اللوحة السينمائية")
            STATE["stage_index"] = 2
            STATE["engine"] = engine_name
            STATE["current_stage"] = "تفكيك الرسمة إلى 7 طبقات أنمي قابلة للتعديل"
            STATE["updated_at"] = time.time()

        if _wait_if_paused():
            _update_state(status="cancelled", current_stage="تم إلغاء الرسم")
            return

        # 2) تفكيك اللوحة إلى 7 طبقات احترافية
        layers_plan = decompose_cinematic_anime_layers(
            source_img_path=src_img_path,
            out_dir=layers_dir,
            target_w=target_w,
            target_h=target_h,
            style_key=style_key,
        )
        total_stages = 2 + len(layers_plan)
        _update_state(
            total_stages=total_stages,
            stage_index=2,
        )

        # 3) بناء الطبقات داخل Adobe Photoshop (لو مثبت محلياً على ويندوز)
        if has_ps:
            ps_bridge.ensure_photoshop_open()
            for idx, layer in enumerate(layers_plan):
                if _wait_if_paused():
                    _update_state(status="cancelled", current_stage="تم إلغاء الرسم")
                    return

                stage_num = 3 + idx
                is_first = idx == 0
                is_last = idx == len(layers_plan) - 1
                _update_state(
                    stage_index=stage_num,
                    current_stage=f"تركيب طبقة Photoshop ({idx + 1}/{len(layers_plan)}): {layer['name']}",
                )

                marker = ps_bridge.SCRIPTS_DIR / f"{doc_name}_layer_{idx}.ok"
                jsx = ps_bridge.build_raster_layer_jsx(
                    doc_name=doc_name,
                    width=target_w,
                    height=target_h,
                    layer_name=layer["name"],
                    png_path=layer["file_path"],
                    opacity=layer["opacity"],
                    blend_mode=layer["blend_mode"],
                    create_doc=is_first,
                    apply_polish=(layer["stage"] == "base_art"),
                    save_psd_path=str(psd_path) if is_last else None,
                    export_png_path=str(png_path) if is_last else None,
                    done_marker=str(marker),
                )
                ok = ps_bridge.run_jsx(
                    jsx,
                    label=f"anime_{idx}_{layer['stage']}",
                    wait_marker=marker,
                    timeout_s=50.0,
                )
                if not ok:
                    logger.warning("Layer %s timed out waiting for Photoshop marker; continuing.", layer["name"])

                with _LOCK:
                    STATE["stages_completed"].append(layer["name"])
                    STATE["layers_created"].append({
                        "name": layer["name"],
                        "blend_mode": layer["blend_mode"],
                        "opacity": layer["opacity"],
                    })
                    STATE["updated_at"] = time.time()

            # تأكيد وجود PNG احتياطي لو Photoshop تأخر في الحفظ
            if not png_path.exists():
                render_cinematic_composite_preview(layers_plan, png_path)
            msg = (
                f"تم رسم اللوحة السينمائية بستايل «{style_cfg['label_ar']}» وبناؤها داخل Adobe Photoshop "
                f"بـ {len(layers_plan)} طبقات احترافية قابلة للتعديل، مع حفظ ملف PSD و PNG."
            )
        else:
            # بيئة سحابية (Render) بدون Photoshop Desktop: نحفظ الطبقات الـ7 + المعاينة السينمائية
            render_cinematic_composite_preview(layers_plan, png_path)
            with _LOCK:
                for idx, layer in enumerate(layers_plan):
                    STATE["stages_completed"].append(layer["name"])
                    STATE["layers_created"].append({
                        "name": layer["name"],
                        "blend_mode": layer["blend_mode"],
                        "opacity": layer["opacity"],
                    })
                STATE["stage_index"] = total_stages
            msg = (
                f"تم توليد اللوحة السينمائية بستايل «{style_cfg['label_ar']}» وتجهيز 7 طبقات PNG احترافية، "
                "لكن بناء ملف PSD المباشر يتطلب تشغيل السيرفر المحلي على ويندوز مع Adobe Photoshop."
            )

        preview_url = _publish_web_preview(png_path, style_key) if png_path.exists() else ""
        _update_state(
            status="done",
            stage_index=total_stages,
            current_stage="اكتملت اللوحة السينمائية داخل Photoshop",
            psd_path=str(psd_path) if psd_path.exists() else "",
            png_path=str(png_path) if png_path.exists() else "",
            preview_url=preview_url,
            message=msg,
        )
    except Exception as exc:
        logger.exception("Cinematic anime Photoshop worker failed")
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
    """يبدأ مهمة رسم سينمائي بالأنمي في الخلفية ويرجع الحالة الأولية فوراً."""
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
        name="SamirCinematicPhotoshopWorker",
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
        "message": f"بدأ سمير الرسم بستايل «{plan['style_cfg']['label_ar']}» بدقة {plan['target_w']}×{plan['target_h']} داخل Photoshop!",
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
    """يشغّل مهمة الرسم السينمائي وينتظر اكتمالها لإرجاع النتيجة والروابط كاملة للمستخدم."""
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
            "اللوحة ما زالت تُركّب داخل Photoshop، يمكنك متابعة التقدم من لوحة الرسام أو سؤالي بعد لحظات."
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
    _update_state(status="running", current_stage="استئناف تركيب الطبقات في Photoshop")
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
    doc_name = snap.get("doc_name") or "Samir_Anime"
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
    """ينفّذ الأوامر الحية أثناء أو بعد الرسم داخل Photoshop (تعديل طبقات، توهج، حبر، إطار، تراجع)."""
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

    # أوامر تعديل طبقات الأنمي السينمائية داخل Photoshop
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
        op = 95.0 if boost else 22.0
        ok = _tweak_photoshop_layers(["Anime Bloom", "إضاءة الحواف"], opacity=op, label="glow_tweak")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": (f"تم {'تقوية' if boost else 'تخفيف'} التوهج والإضاءة السينمائية إلى {int(op)}% في Photoshop.")
            if ok
            else "تعذّر تعديل طبقات التوهج في Photoshop.",
        }

    if any(k in low for k in ("حبر", "خطوط", "تحديد", "lineart", "ink")):
        boost = not any(w in low for w in ("خفف", "قلل", "اخف", "ناعم"))
        op = 95.0 if boost else 35.0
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
        op = 82.0 if boost else 25.0
        ok = _tweak_photoshop_layers(["Cinematic Depth", "الظلال"], opacity=op, label="shadow_tweak")
        return {
            "ok": ok,
            "preview_url": get_status().get("preview_url", ""),
            "message": (f"تم {'تعميق' if boost else 'تخفيف'} طبقة الظلال الدرامية إلى {int(op)}% في Photoshop.")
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
            ok = _tweak_photoshop_layers(["الخلفية السينمائية", "Backdrop"], fill_hex=chosen_hex, label="backdrop_color")
            return {
                "ok": ok,
                "preview_url": get_status().get("preview_url", ""),
                "message": f"تم تغيير لون طبقة الخلفية إلى {chosen_hex} في Photoshop." if ok else "تعذّر تعديل الخلفية.",
            }

    return {
        "ok": False,
        "message": "أمر التعديل غير معروف. جرّب: تراجع، زيد التوهج، وضح الخطوط، شيل الإطار السينمائي، أو غيّر الخلفية للأزرق.",
    }
