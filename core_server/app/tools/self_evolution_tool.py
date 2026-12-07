import time
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import aiosqlite

from app.tools.base_tool import tool_registry
from app.core.config import settings

logger = logging.getLogger("samir.tools.self_evolution")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
THEME_PATH = BASE_DIR / "web_console" / "custom_theme.css"
ANDROID_THEME_PATH = BASE_DIR.parent / "android_app" / "www" / "custom_theme.css"

THEME_PRESETS: Dict[str, Dict[str, str]] = {
    "jarvis_cyan": {
        "primary": "#00e5ff",
        "secondary": "#0284c7",
        "bg": "#060b16",
        "surface": "#0c1426",
        "text": "#f1f5f9",
        "label": "جارفس السماوي (J.A.R.V.I.S Cyan)",
    },
    "jarvis_gold": {
        "primary": "#ffb703",
        "secondary": "#fb8500",
        "bg": "#0a0804",
        "surface": "#171208",
        "text": "#fef3c7",
        "label": "جارفس الذهبي (Iron Man Gold)",
    },
    "cyber_crimson": {
        "primary": "#ff2a5f",
        "secondary": "#be123c",
        "bg": "#0d0408",
        "surface": "#1a0810",
        "text": "#ffe4e6",
        "label": "الأحمر السيبراني (Cyber Crimson)",
    },
    "emerald_matrix": {
        "primary": "#10b981",
        "secondary": "#059669",
        "bg": "#040d0a",
        "surface": "#091a14",
        "text": "#ecfdf5",
        "label": "الماتريكس الأخضر (Emerald Matrix)",
    },
    "royal_purple": {
        "primary": "#a855f7",
        "secondary": "#6366f1",
        "bg": "#090614",
        "surface": "#130d26",
        "text": "#f3e8ff",
        "label": "البنفسجي الملكي (Royal Neon)",
    },
    "midnight_minimal": {
        "primary": "#e2e8f0",
        "secondary": "#64748b",
        "bg": "#111216",
        "surface": "#1a1c22",
        "text": "#f8fafc",
        "label": "الليلي الهادئ (Midnight Minimal)",
    },
}


async def tool_customize_samir_ui(
    theme_preset: Optional[str] = None,
    primary_color: Optional[str] = None,
    secondary_color: Optional[str] = None,
    bg_color: Optional[str] = None,
    font_family: Optional[str] = None,
    custom_css: Optional[str] = None,
    reset: bool = False,
) -> Dict[str, Any]:
    """
    تغيير ثيم ومظهر واجهة سمير (الألوان، الخلفية، الخطوط، التوهج، أو CSS مخصص) فوراً.
    """
    if reset:
        css_content = '/* Samir Self-Evolution Dynamic Theme — Reset to Default */\n:root {\n  --samir-theme-active: "jarvis_default";\n}\n'
        THEME_PATH.write_text(css_content, encoding="utf-8")
        if ANDROID_THEME_PATH.parent.exists():
            ANDROID_THEME_PATH.write_text(css_content, encoding="utf-8")
        return {
            "updated": True,
            "reload_theme": True,
            "theme_url": f"/static/custom_theme.css?v={int(time.time())}",
            "message": "تمت إعادة ضبط واجهة سمير إلى ثيم جارفس الافتراضي بنجاح.",
        }

    preset = THEME_PRESETS.get((theme_preset or "").strip().lower(), {})
    p_col = primary_color or preset.get("primary") or "#00e5ff"
    s_col = secondary_color or preset.get("secondary") or "#0284c7"
    bg_col = bg_color or preset.get("bg") or "#060b16"
    surf_col = preset.get("surface") or "#0c1426"
    txt_col = preset.get("text") or "#f1f5f9"

    font_rule = f"--font-ar: '{font_family}', 'Cairo', sans-serif;" if font_family else ""

    css_lines = [
        f"/* Samir Self-Evolution Dynamic Theme ({theme_preset or 'custom'}) */",
        ":root {",
        f"  --bg-main: {bg_col} !important;",
        f"  --bg-secondary: {surf_col} !important;",
        f"  --accent-cyan: {p_col} !important;",
        f"  --accent-sky: {p_col} !important;",
        f"  --accent-gradient: linear-gradient(135deg, {p_col}, {s_col}) !important;",
        f"  --text-primary: {txt_col} !important;",
        f"  --border-subtle: color-mix(in srgb, {p_col} 22%, transparent) !important;",
        f"  --border-hover: color-mix(in srgb, {p_col} 50%, transparent) !important;",
        f"  {font_rule}",
        "}",
        "body.jarvis-body {",
        f"  background-color: {bg_col} !important;",
        f"  color: {txt_col} !important;",
        "}",
        ".hud-topbar, .hud-widget, .orb-stage, .hud-bottom-bar {",
        f"  border-color: color-mix(in srgb, {p_col} 28%, transparent) !important;",
        "}",
        ".orb-state-readout, .assistant-model-pill {",
        f"  color: {p_col} !important;",
        "}",
    ]
    if custom_css:
        css_lines.append(f"\n/* Custom CSS */\n{custom_css}\n")

    final_css = "\n".join(css_lines) + "\n"
    THEME_PATH.write_text(final_css, encoding="utf-8")
    if ANDROID_THEME_PATH.parent.exists():
        ANDROID_THEME_PATH.write_text(final_css, encoding="utf-8")

    label = preset.get("label") or theme_preset or "ثيم مخصص"
    logger.info(f"Samir UI theme updated: {label} (primary={p_col}, bg={bg_col})")
    return {
        "updated": True,
        "reload_theme": True,
        "theme": label,
        "theme_url": f"/static/custom_theme.css?v={int(time.time())}",
        "message": f"تم تحديث ثيم واجهة سمير إلى ({label}) بنجاح! يمكنك رؤية التغيير الآن.",
    }


async def tool_register_self_skill(
    skill_name: str,
    description: str,
    instructions: str,
) -> Dict[str, Any]:
    """
    تطوير ذاتي: تسجيل مهارة أو قاعدة سلوكية جديدة يكتسبها سمير ويحفظها في ذاكرته الدائمة.
    """
    async with aiosqlite.connect(settings.DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO learned_lessons (topic, correction, context) VALUES (?, ?, ?)",
            (f"مهارة ذاتية: {skill_name}", instructions, description),
        )
        await db.commit()
        skill_id = cursor.lastrowid

    return {
        "evolved": True,
        "skill_id": skill_id,
        "skill_name": skill_name,
        "message": f"تم تطوير مهارة جديدة وحفظها في ذاكرة سمير الدائمة: {skill_name}",
    }


def register_self_evolution_tools():
    tool_registry.register_tool(
        name="customize_samir_ui",
        description=(
            "تغيير وتخصيص شكل وثيم واجهة سمير (الألوان، الخلفية، الخطوط، التوهج، أو كتابة CSS مخصص) "
            "فوراً بناءً على طلب المستخدم. استخدمها عندما يطلب المستخدم تغيير لون أو ثيم أو شكل الواجهة."
        ),
        parameters={
            "type": "object",
            "properties": {
                "theme_preset": {
                    "type": "string",
                    "description": "ثيم جاهز: jarvis_cyan, jarvis_gold, cyber_crimson, emerald_matrix, royal_purple, midnight_minimal",
                },
                "primary_color": {"type": "string", "description": "اللون الأساسي بصيغة hex مثل #ff2a5f"},
                "secondary_color": {"type": "string", "description": "اللون الثانوي بصيغة hex"},
                "bg_color": {"type": "string", "description": "لون الخلفية بصيغة hex"},
                "font_family": {"type": "string", "description": "اسم الخط إن طُلب تغييره"},
                "custom_css": {"type": "string", "description": "كود CSS مخصص إضافي لتعديل أي جزء من الواجهة"},
                "reset": {"type": "boolean", "description": "إعادة ضبط الواجهة للوضع الافتراضي", "default": False},
            },
        },
        handler=tool_customize_samir_ui,
    )

    tool_registry.register_tool(
        name="register_self_skill",
        description="تسجيل مهارة جديدة أو أسلوب عمل مطور يكتسبه سمير ويحفظه في ذاكرته الدائمة لتطوير نفسه.",
        parameters={
            "type": "object",
            "properties": {
                "skill_name": {"type": "string", "description": "اسم المهارة الجديدة"},
                "description": {"type": "string", "description": "وصف مختصر للمهارة"},
                "instructions": {"type": "string", "description": "التعليمات التفصيلية لكيفية تنفيذ المهارة"},
            },
            "required": ["skill_name", "description", "instructions"],
        },
        handler=tool_register_self_skill,
    )


register_self_evolution_tools()
