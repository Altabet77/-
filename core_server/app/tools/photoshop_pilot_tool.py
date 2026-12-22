"""Tool registry wrapper for Samir Photoshop Pilot Mode (وضع الرسام)."""

from __future__ import annotations

from typing import Any, Dict

from app.photoshop_pilot import apply_live_command, get_status, start_drawing_job
from app.tools.base_tool import tool_registry


async def tool_samir_photoshop_pilot(prompt: str, mode: str = "draw") -> Dict[str, Any]:
    """وضع الرسام في Adobe Photoshop: يرسم على طبقات، يعدّل أجزاء محددة، يتراجع، ويحفظ ملف PSD."""
    m = (mode or "draw").strip().lower()
    if m == "command":
        return apply_live_command(prompt)
    if m == "status":
        return get_status()
    start_drawing_job(prompt)
    return {
        "status": "started",
        "reply": f"بدأت الرسم في Adobe Photoshop على طبقات منفصلة: {prompt}",
        "state": get_status(),
    }


tool_registry.register_tool(
    name="samir_photoshop_pilot",
    description=(
        "وضع الرسام داخل Adobe Photoshop (Samir Photoshop Pilot Mode): يحلل المطلوب إلى طبقات (خلفية، رسم، تفاصيل، ظلال، إضاءة)، "
        "يرسم داخل Photoshop، يدعم أوامر التعديل المباشرة (تغيير لون الخلفية، تراجع، إيقاف مؤقت، إلغاء)، ويحفظ المشروع بصيغة PSD."
    ),
    parameters={
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "وصف الرسم المطلوب أو أمر التعديل داخل Photoshop"},
            "mode": {"type": "string", "enum": ["draw", "command", "status"], "default": "draw"},
        },
        "required": ["prompt"],
    },
    handler=tool_samir_photoshop_pilot,
)
