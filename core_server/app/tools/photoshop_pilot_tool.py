"""Tool registry wrapper for Samir Photoshop Pilot Mode (وضع الرسام السينمائي في Adobe Photoshop)."""
from __future__ import annotations

import asyncio
from typing import Any, Dict

from app.tools.base_tool import tool_registry
from app.photoshop_pilot import (
    apply_live_command,
    get_status,
    run_drawing_job_sync,
    start_drawing_job,
)


async def tool_samir_photoshop_pilot(
    prompt: str,
    mode: str = "draw",
    style: str = "auto",
    aspect: str = "auto",
    wait: bool = True,
) -> Dict[str, Any]:
    """
    وضع الرسام السينمائي في Adobe Photoshop: يرسم بستايلات الأنمي المتعددة على 7 طبقات احترافية
    (خلفية، لوحة أساسية، خطوط حبر، ظلال، توهج سينمائي، إضاءة حواف، إطار سينمائي)
    ويحفظ PSD و PNG ويدعم أوامر التعديل الحية.
    """
    mode_norm = (mode or "draw").strip().lower()
    if mode_norm == "command":
        res = await asyncio.to_thread(apply_live_command, prompt)
        return {
            "ok": res.get("ok", False),
            "mode": "command",
            "image_url": res.get("preview_url", ""),
            "message": res.get("message", ""),
            "reply": res.get("message", "تم تنفيذ الأمر داخل Photoshop."),
            "raw": res,
        }
    if mode_norm == "status":
        st = get_status()
        return {"ok": True, "mode": "status", "status": st}

    if not wait:
        res = start_drawing_job(prompt=prompt, style=style, aspect=aspect)
        return {
            "ok": res.get("ok", True),
            "mode": "draw",
            "style": res.get("style"),
            "style_label": res.get("style_label"),
            "reply": res.get("message", f"بدأت الرسم في Adobe Photoshop: {prompt}"),
            "raw": res,
        }

    res = await asyncio.to_thread(
        run_drawing_job_sync,
        prompt=prompt,
        style=style,
        aspect=aspect,
        timeout_s=220.0,
    )
    preview_url = res.get("preview_url", "")
    psd_path = res.get("psd_path", "")
    png_path = res.get("png_path", "")
    layers = res.get("layers_created", [])
    layer_names = "، ".join([l.get("name", "") for l in layers]) if layers else "7 طبقات أنمي"
    base_msg = res.get("message") or res.get("error") or f"تم الرسم داخل Photoshop: {prompt}"
    full_reply = base_msg
    if psd_path:
        full_reply += f"\n- **ملف PSD متعدد الطبقات:** `{psd_path}`"
    if layers:
        full_reply += f"\n- **الطبقات ({len(layers)}):** {layer_names}"

    return {
        "ok": res.get("ok", False),
        "mode": "draw",
        "image_url": preview_url,
        "psd_path": psd_path,
        "png_path": png_path,
        "style": res.get("style"),
        "style_label": res.get("style_label"),
        "width": res.get("width"),
        "height": res.get("height"),
        "engine": res.get("engine"),
        "layers": layers,
        "message": base_msg,
        "reply": full_reply,
        "prompt": prompt,
    }


tool_registry.register_tool(
    name="samir_photoshop_pilot",
    description=(
        "وضع الرسام السينمائي داخل Adobe Photoshop: يفتح Photoshop ويرسم مشاهد وشخصيات أنمي "
        "بجودة سينمائية على 7 طبقات احترافية قابلة للتعديل (خلفية، تلوين، خطوط حبر، ظلال، توهج، إضاءة حواف، إطار سينمائي) "
        "ويحفظ PSD و PNG، كما يدعم تعديل الطبقات والتوهج والخطوط والخلفية والتراجع والإيقاف."
    ),
    parameters={
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "وصف مشهد الأنمي المطلوب رسمه في Photoshop، أو أمر التعديل الحي (مثل: زيد التوهج / شيل الإطار السينمائي / تراجع).",
            },
            "mode": {
                "type": "string",
                "enum": ["draw", "command", "status"],
                "default": "draw",
                "description": "draw لبدء رسم أنمي سينمائي جديد، command لتعديل الطبقات أو التراجع، status لمعرفة التقدم.",
            },
            "style": {
                "type": "string",
                "enum": [
                    "auto",
                    "anime_cinematic",
                    "shinkai",
                    "ufotable",
                    "mappa",
                    "ghibli",
                    "cyberpunk_anime",
                    "dark_seinen",
                    "retro_90s",
                    "manga_ink",
                ],
                "default": "auto",
                "description": "ستايل الأنمي السينمائي المطلوب (auto لاكتشافه تلقائياً من كلام المستخدم).",
            },
            "aspect": {
                "type": "string",
                "enum": ["auto", "16:9", "3:4", "1:1"],
                "default": "auto",
                "description": "أبعاد اللوحة: 16:9 سينمائي عريض، 3:4 بوستر/شخصية، 1:1 مربع، أو auto.",
            },
        },
        "required": ["prompt"],
    },
    handler=tool_samir_photoshop_pilot,
)
