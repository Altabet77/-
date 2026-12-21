"""
════════════════════════════════════════════════════════════════════════════
  S.A.M.I.R — J.A.R.V.I.S TOOLS  v2.0
  أدوات جارفس: تقرير حالة، تشخيص، تحية، توجيه استباقي
════════════════════════════════════════════════════════════════════════════
"""
from typing import Any, Dict, Optional

from app.core.jarvis import jarvis_core
from app.tools.base_tool import tool_registry


async def tool_jarvis_status() -> Dict[str, Any]:
    """تقرير حالة النظام الكامل بأسلوب جارفس (يُستدعى عند سؤال: ما حالتك؟ افحص النظام)"""
    report = jarvis_core.get_status_report()
    return {
        "status": "success",
        "action": "jarvis_status",
        "report_lines": report["report_lines"],
        "report_text": report["report_text"],
        "spoken_report": report["spoken_report"],
        "diagnostics": report["diagnostics"],
        "message": report["spoken_report"],
    }


async def tool_jarvis_diagnostics() -> Dict[str, Any]:
    """تشخيص حقيقي للنظام: المعالج، الذاكرة، التخزين، البطارية، وقت التشغيل"""
    diag = jarvis_core.get_system_diagnostics()
    return {
        "status": "success",
        "action": "jarvis_diagnostics",
        "diagnostics": diag,
        "message": f"تشخيص النظام: المعالج {diag.get('cpu_percent')}٪، الذاكرة {diag.get('ram_percent')}٪، التخزين {diag.get('disk_percent')}٪. الصحة العامة: {diag.get('health')}",
    }


async def tool_jarvis_greeting(user_name: Optional[str] = None) -> Dict[str, Any]:
    """تحية جارفس حسب الوقت الحالي مع تقرير حالة موجز"""
    g = jarvis_core.get_greeting(user_name)
    return {
        "status": "success",
        "action": "jarvis_greeting",
        "greeting": g["greeting"],
        "full_greeting": g["full_greeting"],
        "period": g["period"],
        "message": g["full_greeting"],
    }


async def tool_jarvis_briefing() -> Dict[str, Any]:
    """توجيه استباقي بأسلوب جارفس: تحية + حالة النظام + اقتراحات ذكية"""
    b = jarvis_core.get_proactive_briefing()
    return {
        "status": "success",
        "action": "jarvis_briefing",
        "greeting": b["greeting"],
        "suggestions": b["suggestions"],
        "pending_tasks": b["pending_tasks"],
        "spoken_briefing": b["spoken_briefing"],
        "message": b["spoken_briefing"],
    }


def register_jarvis_tools():
    tool_registry.register_tool(
        name="jarvis_status",
        description="تقرير حالة النظام الكامل بأسلوب جارفس. استدعِ فوراً عندما يسأل المستخدم: ما حالتك؟ افحص النظام، تقرير الحالة، كيف النظام؟",
        parameters={"type": "object", "properties": {}},
        handler=tool_jarvis_status,
    )
    tool_registry.register_tool(
        name="jarvis_diagnostics",
        description="تشخيص حقيقي للنظام (المعالج، الذاكرة، التخزين، البطارية). استدعِ عند طلب فحص النظام أو التشخيص أو الموارد.",
        parameters={"type": "object", "properties": {}},
        handler=tool_jarvis_diagnostics,
    )
    tool_registry.register_tool(
        name="jarvis_greeting",
        description="تحية جارفس حسب الوقت (صباح الخير / مساء الخير) مع تقرير حالة موجز. استدعِ عند التحية أو بداية المحادثة.",
        parameters={
            "type": "object",
            "properties": {
                "user_name": {"type": "string", "description": "اسم المستخدم إن عُرف (اختياري)"}
            },
        },
        handler=tool_jarvis_greeting,
    )
    tool_registry.register_tool(
        name="jarvis_briefing",
        description="توجيه استباقي بأسلوب جارفس: تحية + حالة النظام + اقتراحات ذكية ومهام معلقة. استدعِ عند طلب موجز، تقرير صباحي، أو ما الجديد؟",
        parameters={"type": "object", "properties": {}},
        handler=tool_jarvis_briefing,
    )
