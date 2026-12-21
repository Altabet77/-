"""
════════════════════════════════════════════════════════════════════════════
  S.A.M.I.R — J.A.R.V.I.S API ROUTES  v2.0
  نقاط نهاية وضع جارفس: الحالة، التحية، الإقلاع، التوجيه الاستباقي
════════════════════════════════════════════════════════════════════════════
"""
import logging
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.jarvis import jarvis_core, JARVIS_VERSION, JARVIS_EDITION
from app.tools.base_tool import tool_registry

logger = logging.getLogger("samir.api.jarvis")
router = APIRouter(prefix="/jarvis", tags=["J.A.R.V.I.S Mode"])


class GreetingRequest(BaseModel):
    user_name: Optional[str] = None


@router.get("/status")
async def jarvis_status():
    """تقرير حالة النظام الحقيقي بأسلوب جارفس"""
    report = jarvis_core.get_status_report()
    try:
        tools_count = len(tool_registry.get_all_tool_schemas())
    except Exception:
        tools_count = 0
    return {
        "status": "success",
        "edition": JARVIS_EDITION,
        "version": JARVIS_VERSION,
        "tools_registered": tools_count,
        **report,
    }


@router.get("/diagnostics")
async def jarvis_diagnostics():
    """تشخيص حقيقي للنظام (CPU/RAM/Disk/Battery)"""
    return {"status": "success", **jarvis_core.get_system_diagnostics()}


@router.get("/greeting")
async def jarvis_greeting(user_name: Optional[str] = None):
    """تحية جارفس حسب الوقت"""
    return {"status": "success", **jarvis_core.get_greeting(user_name)}


@router.post("/greeting")
async def jarvis_greeting_post(req: GreetingRequest):
    return {"status": "success", **jarvis_core.get_greeting(req.user_name)}


@router.get("/boot")
async def jarvis_boot():
    """تسلسل إقلاع جارفس (Boot Sequence) للواجهة"""
    return {"status": "success", **jarvis_core.get_boot_sequence()}


@router.get("/briefing")
async def jarvis_briefing():
    """توجيه استباقي: تحية + حالة + اقتراحات ذكية"""
    return {"status": "success", **jarvis_core.get_proactive_briefing()}
