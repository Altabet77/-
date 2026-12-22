"""Tool registry wrapper for Samir Vision & Control."""

from __future__ import annotations

import asyncio
from typing import Any, Dict

from app.tools.base_tool import tool_registry
from app.vision_control import run_task_sync


async def tool_samir_vision_control(task: str, max_steps: int = 12) -> Dict[str, Any]:
    """تنفيذ مهمة على شاشة Windows عبر أداة Samir Vision & Control (UIA + Vision + بوابة أمان)."""
    return await asyncio.to_thread(run_task_sync, task, int(max_steps or 12), False)


tool_registry.register_tool(
    name="samir_vision_control",
    description=(
        "أداة Samir Vision & Control: ترى شاشة الكمبيوتر (عبر UI Automation ولقطات الشاشة)، "
        "تخطط الخطوات وتتحكم بالماوس والكيبورد والنوافذ والوسائط لتنفيذ مهام المستخدم باللغة الطبيعية مع بوابة أمان وتأكيد صريح للإجراءات الحساسة."
    ),
    parameters={
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "وصف المهمة المطلوب تنفيذها على الكمبيوتر",
            },
            "max_steps": {
                "type": "integer",
                "description": "الحد الأقصى للخطوات (افتراضي 12)",
                "default": 12,
            },
        },
        "required": ["task"],
    },
    handler=tool_samir_vision_control,
)
