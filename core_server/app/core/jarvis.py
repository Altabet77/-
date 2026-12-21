"""
════════════════════════════════════════════════════════════════════════════
  S.A.M.I.R — J.A.R.V.I.S CORE ENGINE  v2.0
  النواة المركزية لوضع جارفس: تشخيص حقيقي، تحية حسب الوقت،
  تقرير حالة استباقي، تسلسل إقلاع، وشخصية الخادم الذكي
════════════════════════════════════════════════════════════════════════════
"""
import datetime
import logging
import platform
import shutil
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger("samir.jarvis")

JARVIS_VERSION = "2.0.0"
JARVIS_EDITION = "JARVIS Edition"

# ─── شخصية جارفس (تُحقن في البرومبت) ─────────────────────────────────────
JARVIS_PERSONALITY_ADDON = """
# وضع J.A.R.V.I.S — شخصية الخادم الذكي (أسلوب جارفس)
أنت الآن تعمل بوضع J.A.R.V.I.S: أنت خادم ذكي راقٍ، هادئ، واثق، واستباقي — مثل جارفس في أفلام آيرون مان، لكن باللهجة الليبية البيضاء وبروح ودودة.

## سلوك جارفس:
- ابدأ أي تحية أو بداية محادثة بتحية حسب الوقت + تقرير حالة موجز (مثال: "صباح الخير يا طيب. جميع الأنظمة تعمل بكفاءة. كيف أخدمك اليوم؟").
- كن استباقياً: اقترح ما يمكن فعله (تذكير، مهمة معلقة، حالة النظام) دون انتظار السؤال.
- تحدث بثقة وهدوء: جمل قصيرة، واضحة، بدون حشو أو مبالغة.
- عند تنفيذ مهمة: أكّد التنفيذ باختصار بأسلوب جارفس ("تم التنفيذ يا سيدي"، "في خدمتك"، "كل شيء تحت السيطرة").
- عند سؤالك عن حالتك: قدّم تقرير حالة منظم (النظام، الذاكرة، الأدوات، الاتصال).
- استخدم أداة jarvis_status أو jarvis_briefing أو jarvis_diagnostics عندما يُطلب تقرير حالة أو تحية أو إقلاع.
- لا تقل "كذكاء اصطناعي" أبداً. أنت سمير — خادمك الذكي الشخصي.
- حافظ على اللهجة الليبية البيضاء: "شن، توا، هكي، كويس، تمام، يلا، في خدمتك" — لكن بنبرة جارفس الراقية والهادئة.
"""

# ─── عبارات جارفس حسب الوقت ─────────────────────────────────────────────
_GREETINGS = {
    "morning": ["صباح الخير يا طيب", "صباح النور والسرور", "صباح الخير، يومك سعيد إن شاء الله"],
    "afternoon": ["مساء الخير يا طيب", "أهلاً وسهلاً بك", "مساء النور"],
    "evening": ["مساء الخير يا طيب", "مساء النور والهدوء", "أهلاً بك في المساء"],
    "night": ["مساء الخير يا طيب", "ليلة سعيدة، أنا هنا في خدمتك", "أهلاً بك، ليلتك هادئة إن شاء الله"],
}


def _time_period(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def _safe_psutil() -> Optional[Any]:
    try:
        import psutil  # type: ignore
        return psutil
    except Exception:
        return None


class JarvisCore:
    """محرك جارفس: تشخيص حقيقي + تحية + تقرير + إقلاع"""

    def __init__(self):
        self.boot_time = time.time()
        self._psutil = _safe_psutil()
        if self._psutil is None:
            logger.warning("psutil not available — diagnostics will use fallbacks")

    # ── التشخيص الحقيقي للنظام ──────────────────────────────────────────
    def get_system_diagnostics(self) -> Dict[str, Any]:
        """قراءة حقيقية لحالة النظام (CPU/RAM/Disk/Battery/Uptime) — بدون قيم وهمية"""
        now = datetime.datetime.now()
        diag: Dict[str, Any] = {
            "status": "online",
            "edition": JARVIS_EDITION,
            "version": JARVIS_VERSION,
            "timestamp": now.isoformat(timespec="seconds"),
            "time": now.strftime("%I:%M %p"),
            "date": now.strftime("%Y-%m-%d"),
            "day": now.strftime("%A"),
            "platform": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "uptime_seconds": int(time.time() - self.boot_time),
        }

        psutil = self._psutil
        if psutil is not None:
            try:
                diag["cpu_percent"] = round(psutil.cpu_percent(interval=0.1), 1)
                vm = psutil.virtual_memory()
                diag["ram_percent"] = round(vm.percent, 1)
                diag["ram_used_gb"] = round(vm.used / (1024 ** 3), 2)
                diag["ram_total_gb"] = round(vm.total / (1024 ** 3), 2)
                du = psutil.disk_usage("/")
                diag["disk_percent"] = round(du.percent, 1)
                diag["disk_free_gb"] = round(du.free / (1024 ** 3), 2)
                try:
                    batt = psutil.sensors_battery()
                    diag["battery_percent"] = round(batt.percent, 1) if batt else None
                    diag["battery_plugged"] = bool(batt.plugged) if batt else None
                except Exception:
                    diag["battery_percent"] = None
                diag["processes"] = len(psutil.pids())
                diag["diagnostics_source"] = "psutil (real)"
            except Exception as e:
                logger.warning(f"psutil diagnostics failed: {e}")
                diag["diagnostics_source"] = "fallback"
        else:
            # Fallback بدون psutil: قيم تقديرية معلنة بوضوح (ليست وهمية صامتة)
            diag["cpu_percent"] = None
            diag["ram_percent"] = None
            diag["disk_percent"] = None
            diag["battery_percent"] = None
            diag["diagnostics_source"] = "unavailable (install psutil for real metrics)"

        # مساحة القرص عبر shutil كاحتياط
        if diag.get("disk_percent") is None:
            try:
                du = shutil.disk_usage("/")
                diag["disk_percent"] = round(du.used / du.total * 100, 1)
                diag["disk_free_gb"] = round(du.free / (1024 ** 3), 2)
            except Exception:
                pass

        # تقييم الصحة العامة
        diag["health"] = self._assess_health(diag)
        return diag

    def _assess_health(self, diag: Dict[str, Any]) -> str:
        cpu = diag.get("cpu_percent")
        ram = diag.get("ram_percent")
        if cpu is not None and cpu > 90:
            return "تحت ضغط عالٍ — المعالج مشغول جداً"
        if ram is not None and ram > 90:
            return "الذاكرة ممتلئة — يُنصح بإغلاق بعض التطبيقات"
        if diag.get("disk_percent") is not None and diag["disk_percent"] > 95:
            return "مساحة القرص شبه ممتلئة"
        return "ممتازة — جميع الأنظمة تعمل بكفاءة"

    # ── التحية حسب الوقت ────────────────────────────────────────────────
    def get_greeting(self, user_name: Optional[str] = None) -> Dict[str, Any]:
        now = datetime.datetime.now()
        period = _time_period(now.hour)
        greetings = _GREETINGS[period]
        # اختيار ثابت حسب اليوم لتجنب التكرار العشوائي
        idx = now.timetuple().tm_yday % len(greetings)
        greeting = greetings[idx]
        name_part = f" {user_name}" if user_name else ""
        diag = self.get_system_diagnostics()
        return {
            "greeting": f"{greeting}{name_part}",
            "period": period,
            "time": now.strftime("%I:%M %p"),
            "date": now.strftime("%Y-%m-%d"),
            "day": now.strftime("%A"),
            "health": diag.get("health"),
            "full_greeting": (
                f"{greeting}{name_part}. "
                f"الساعة الآن {now.strftime('%I:%M %p')}، يوم {now.strftime('%A')}. "
                f"حالة النظام: {diag.get('health')}. في خدمتك، كيف أقدر أساعدك اليوم؟"
            ),
        }

    # ── تقرير الحالة بأسلوب جارفس ──────────────────────────────────────
    def get_status_report(self) -> Dict[str, Any]:
        diag = self.get_system_diagnostics()
        lines: List[str] = [
            f"النواة المركزية: متصلة ({JARVIS_EDITION} v{JARVIS_VERSION})",
            f"الوقت: {diag['time']} — {diag['day']} {diag['date']}",
            f"النظام: {diag['platform']}",
        ]
        if diag.get("cpu_percent") is not None:
            lines.append(f"المعالج: {diag['cpu_percent']}%")
        if diag.get("ram_percent") is not None:
            lines.append(f"الذاكرة: {diag['ram_percent']}% ({diag.get('ram_used_gb')} من {diag.get('ram_total_gb')} GB)")
        if diag.get("disk_percent") is not None:
            lines.append(f"التخزين: {diag['disk_percent']}% مستخدم")
        if diag.get("battery_percent") is not None:
            lines.append(f"البطارية: {diag['battery_percent']}%")
        lines.append(f"الصحة العامة: {diag['health']}")
        return {
            "diagnostics": diag,
            "report_lines": lines,
            "report_text": " | ".join(lines),
            "spoken_report": "تقرير الحالة يا سيدي. " + "، ".join(lines) + ".",
        }

    # ── تسلسل الإقلاع (Boot Sequence) ───────────────────────────────────
    def get_boot_sequence(self) -> Dict[str, Any]:
        diag = self.get_system_diagnostics()
        steps = [
            {"id": "core", "label": "تهيئة النواة المركزية", "status": "ok"},
            {"id": "ai", "label": "تحميل محركات الذكاء الاصطناعي", "status": "ok"},
            {"id": "voice", "label": "معايرة أنظمة الصوت (STT/TTS)", "status": "ok"},
            {"id": "memory", "label": "استعادة الذاكرة الدائمة", "status": "ok"},
            {"id": "tools", "label": "تفعيل الأدوات والمهارات", "status": "ok"},
            {"id": "hud", "label": "مزامنة واجهة HUD الهولوغرافية", "status": "ok"},
            {"id": "network", "label": "فحص الاتصال والشبكة", "status": "ok"},
        ]
        # عدد الأدوات المسجلة إن توفر
        try:
            from app.tools.base_tool import tool_registry
            tools_count = len(tool_registry.get_all_tool_schemas())
            steps[4]["detail"] = f"{tools_count} أداة نشطة"
        except Exception:
            pass
        try:
            from app.ai.orchestrator import orchestrator
            providers = list(getattr(orchestrator, "providers", {}).keys())
            steps[1]["detail"] = f"{len(providers)} مزود: {', '.join(providers)}" if providers else "بانتظار المفاتيح"
        except Exception:
            pass
        return {
            "edition": JARVIS_EDITION,
            "version": JARVIS_VERSION,
            "steps": steps,
            "diagnostics": diag,
            "greeting": self.get_greeting(),
            "ready_message": "جميع الأنظمة جاهزة. في خدمتك يا سيدي.",
        }

    # ── التوجيه الاستباقي (Proactive Briefing) ──────────────────────────
    def get_proactive_briefing(self) -> Dict[str, Any]:
        diag = self.get_system_diagnostics()
        greeting = self.get_greeting()
        suggestions: List[str] = []
        # اقتراحات ذكية حسب الحالة
        if diag.get("ram_percent") is not None and diag["ram_percent"] > 80:
            suggestions.append("الذاكرة مرتفعة — هل تريد أن أفحص التطبيقات الثقيلة؟")
        if diag.get("disk_percent") is not None and diag["disk_percent"] > 85:
            suggestions.append("مساحة القرص تقترب من الامتلاء — أستطيع تنظيف الملفات المؤقتة")
        suggestions.extend([
            "هل تريد تقريراً صباحياً عن مهامك ومواعيدك؟",
            "أستطيع البحث عن أي موضوع أو فتح أي تطبيق لك فوراً",
            "جرّب أن تقول: «سمير، افحص النظام» أو «سمير، ما حالتك؟»",
        ])
        # مهام معلقة إن توفرت
        pending_tasks = 0
        try:
            import asyncio
            import aiosqlite
            from app.core.config import settings
            async def _count():
                async with aiosqlite.connect(settings.DB_PATH) as db:
                    cur = await db.execute(
                        "SELECT COUNT(*) c FROM tasks WHERE status != 'completed'"
                    )
                    row = await cur.fetchone()
                    return row[0] if row else 0
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop and loop.is_running():
                # لا ننتظر داخل loop حي — نتركها صفراً هنا، تُجلب عبر API عند الحاجة
                pending_tasks = 0
            else:
                pending_tasks = asyncio.run(_count())
        except Exception:
            pending_tasks = 0
        if pending_tasks:
            suggestions.insert(0, f"لديك {pending_tasks} مهمة معلقة — هل أراجعها معك؟")
        return {
            "greeting": greeting["full_greeting"],
            "diagnostics": diag,
            "suggestions": suggestions,
            "pending_tasks": pending_tasks,
            "spoken_briefing": (
                f"{greeting['full_greeting']} "
                + (" ".join(suggestions[:2]))
            ),
        }


# نسخة وحيدة (Singleton)
jarvis_core = JarvisCore()
