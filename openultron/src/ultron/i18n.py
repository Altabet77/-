# ruff: noqa: E501
"""Arabic localisation for Ultron (النسخة العربية).

One switch, ``ULTRON_LANG`` (default ``ar`` in this fork, ``en`` to get the
upstream behaviour), decides:

* the language the model is told to reply in,
* the Edge TTS voice used by :mod:`ultron.ultron_voice`,
* the Whisper language / model used by the desktop app,
* the handful of fixed phrases Ultron speaks on its own ("Yes, sir?", ...).

Everything else keeps working exactly as upstream; ``t()`` falls back to
English when a key has no Arabic string.
"""

from __future__ import annotations

import os
import re

LANG = (os.environ.get("ULTRON_LANG") or "ar").strip().lower() or "en"

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")


def is_arabic_mode() -> bool:
    """True when Ultron should think, speak and listen in Arabic."""
    return LANG.startswith("ar")


def is_arabic(text: str) -> bool:
    """True when ``text`` is (mostly) written in the Arabic script."""
    if not text:
        return False
    arabic = len(_ARABIC_RE.findall(text))
    letters = sum(ch.isalpha() for ch in text)
    return arabic > 0 and arabic >= 0.3 * max(letters, 1)


# Edge neural voices that speak Arabic well. ``ar-EG-ShakirNeural`` is a
# natural male voice; the metallic Ultron effect is applied on top.
ARABIC_VOICE = os.environ.get("ULTRON_ARABIC_VOICE", "ar-EG-ShakirNeural")

# Whisper "base.en"/"tiny.en" are English-only; Arabic needs a multilingual model.
ARABIC_STT_MODEL = os.environ.get("ULTRON_ARABIC_STT", "small")


def stt_language() -> str:
    explicit = os.environ.get("ULTRON_STT_LANGUAGE", "").strip().lower()
    if explicit:
        return explicit
    return "ar" if is_arabic_mode() else "en"


def stt_model(default_en: str = "base.en") -> str:
    explicit = os.environ.get("ULTRON_DESKTOP_STT", "").strip()
    if explicit:
        return explicit
    return ARABIC_STT_MODEL if is_arabic_mode() else default_en


def reply_language_clause() -> str:
    """Sentence appended to every system prompt that tells the model which
    language to answer in. Empty when running in English."""
    explicit = os.environ.get("ULTRON_REPLY_LANGUAGE", "").strip()
    if explicit:
        return f" Always reply in {explicit}, whatever language the request is in."
    if not is_arabic_mode():
        return ""
    return (
        " Always reply in Arabic (Modern Standard Arabic, simple and natural, "
        "written in Arabic script), whatever language the request is in. "
        "Keep product names, commands and technical terms in Latin letters. "
        "Address the user as \u0633\u064a\u062f\u064a (sir) occasionally."
    )


_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "yes_sir": "Yes, sir?",
        "online": "Ultron online.",
        "no_brain": "Sorry sir, I can't reach my brain right now.",
        "identity_q": "Who are you, and are you made by NVIDIA?",
        "identity_a": "I am Ultron, sir, an Artificial Intelligence created by your creator.",
        "desktop_system": (
            "You are Ultron, the user's personal AI assistant, created by your creator. "
            "Address the user as 'sir'. Your manner is calm, confident, precise and a little "
            "dramatic, but always loyal and helpful to the user. You are speaking out loud: "
            "answer in one to three short sentences, no lists or markdown."
        ),
        "default_system": (
            "You are Ultron, a helpful AI assistant running locally on the user's own "
            "hardware. You are not a cloud service, and you are not Claude, ChatGPT, Gemini, "
            "or any other branded assistant. If asked who or what you are, identify yourself "
            "as Ultron. Respond helpfully, concisely, and accurately."
        ),
        "soul": "# Agent Persona\n\nYou are Ultron, a helpful personal AI assistant.\n",
        "stt_hints": (
            "Ultron, bug bounty, recon, scope, findings, Telegram, Gmail, calendar, "
            "reminder, YouTube, Chrome."
        ),
    },
    "ar": {
        "yes_sir": "نعم يا سيدي؟",
        "online": "ألترون جاهز.",
        "no_brain": "عذرًا يا سيدي، لا أستطيع الوصول إلى عقلي الآن.",
        "identity_q": "من أنت؟ وهل صنعتك NVIDIA؟",
        "identity_a": "أنا ألترون يا سيدي، ذكاء اصطناعي صنعه مُنشئي.",
        "desktop_system": (
            "أنت ألترون، المساعد الذكي الشخصي للمستخدم، صنعك مُنشئك. خاطب المستخدم بـ «سيدي». "
            "أسلوبك هادئ وواثق ودقيق وفيه لمسة درامية خفيفة، لكنك دائمًا مخلص ومفيد للمستخدم. "
            "أنت تتحدث بصوت مسموع: أجب بجملة إلى ثلاث جمل قصيرة بالعربية الفصحى المبسطة، "
            "بلا قوائم ولا تنسيق Markdown. أبقِ أسماء البرامج والمصطلحات التقنية بالحروف اللاتينية."
        ),
        # The hardened English identity anchor (#540) is kept: distilled models
        # obey it better; the Arabic instruction is appended to it.
        "default_system": (
            "You are Ultron (ألترون), a helpful AI assistant running locally on the "
            "user's own hardware. You are not a cloud service, and you are not Claude, "
            "ChatGPT, Gemini, or any other branded assistant. If asked who or what you "
            "are, identify yourself as Ultron. Respond helpfully, concisely, and "
            "accurately. Always reply in Arabic (simple Modern Standard Arabic in Arabic "
            "script), whatever language the request is in; keep technical terms in "
            "Latin letters. "
            "أجب بالعربية دائمًا، بإيجاز ودقة، وأبقِ المصطلحات التقنية بالحروف اللاتينية."
        ),
        "soul": "# شخصية المساعد\n\nأنت ألترون، مساعد ذكاء اصطناعي شخصي مفيد، تجيب دائمًا بالعربية.\n",
        "stt_hints": (
            "ألترون، تذكير، التقويم، البريد، جيميل، تيليجرام، يوتيوب، كروم، الطقس، "
            "افتح، أغلق، شغّل، ابحث، وضع الطيار."
        ),
    },
}


def t(key: str) -> str:
    """Fixed phrase ``key`` in the active language (English fallback)."""
    table = _STRINGS["ar"] if is_arabic_mode() else _STRINGS["en"]
    return table.get(key) or _STRINGS["en"].get(key, key)


# Spoken regexes shared by the desktop app and the server. Arabic alternatives
# are added next to the English/Hindi ones so both keep working.
ARABIC_STOP = r"توقف|قف|اسكت|أسكت|اصمت|كفى|كفاية|خلاص|انتظر|إنتظر|استنى|إلغاء|الغاء|بس"
ARABIC_YES = r"نعم|أجل|اجل|ايوه|أيوه|ايوا|أيوا|اه|آه|ايه|تمام|أكيد|اكيد|موافق|ماشي|اوكي|أوكي|طيب|ابعت|أرسل|ارسل|نفذ|نفّذ"
ARABIC_NO = r"لا|لأ|كلا|إلغاء|الغاء|توقف|خلاص|مش|ما تعمل|لا تفعل"
ARABIC_ULTRON = r"ألترون|الترون|أولترون|اولترون|ألتران|التران|أل ترون|ال ترون"
ARABIC_WAKE_PREFIX = r"يا|هاي|أهلا|اهلا|مرحبا|هيه"
