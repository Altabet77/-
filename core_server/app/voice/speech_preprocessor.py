"""
Smart Arabic & Libyan Dialect Speech Preprocessor for Google Gemini TTS.
يفهم السياق والمشاعر، يضبط التشكيل الانتقائي دون تشويه اللهجة الليبية البيضاء،
ويولد تعليمات أداء صوتي (Director's Notes) منفصلة تماماً عن النص المنطوق.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass
class SpeechPrepResult:
    original_text: str
    speech_text: str
    intent: str
    emotion: str
    pace: str
    emphasis_words: List[str] = field(default_factory=list)
    style_instruction: str = ""


# كلمات ليبية عامية لا يجوز أبداً فرض تشكيل الفصحى أو إعرابها عليها
LIBYAN_PROTECTED_WORDS = {
    "شن", "شنو", "توا", "هكي", "علاش", "كويس", "خلاص", "يلا", "باهي",
    "وين", "امتى", "قداش", "مش", "عادي", "مزال", "دير", "ندير", "يدير",
    "شوف", "نشوف", "احكي", "خلينا", "خليني", "صارلي", "صار", "صارت", "تعبان", "فهمتني",
    "غلط", "ياغالي", "يا غالي", "زعما", "برشا", "هلبا", "هلبة", "واجد", "قعمز", "تو",
    "عليش", "امالا", "تي", "والله", "يعني", "تمام", "حاضر", "ابشر",
    "هذي", "هذا", "استنى", "شوية", "نفكر", "راجل", "اللي", "أخبارك", "مفيش",
    "ممتازة", "مشكلة", "وقتك", "خذ", "الحكاية", "فكرة", "متأكد",
}

# تشكيل انتقائي فقط للكلمات التي يتغير معناها أو نطقها بغياب الحركة
SELECTIVE_AMBIGUOUS_MAP: Dict[str, str] = {
    "من": "مِن",
    "عن": "عَن",
    "ان": "إِن",
    "أن": "أَن",
    "علم": "عِلْم",
    "خلق": "خَلْق",
    "كتب": "كُتُب",
    "فهم": "فَهْم",
    "جيد": "جَيِّد",
    "اهلا": "أهلاً",
    "اهلاً": "أهلاً",
    "أهلا": "أهلاً",
    "شكرا": "شكراً",
    "عفوا": "عفواً",
    "طبعا": "طبعاً",
    "فعلا": "فعلاً",
    "جدا": "جداً",
    "دائما": "دائماً",
    "تقريبا": "تقريباً",
}


class ArabicSpeechPreprocessor:
    """معالج ذكي للنصوص العربية واللهجة الليبية قبل الإرسال إلى Gemini TTS."""

    def __init__(self, enable_smart_diacritization: bool = True):
        self.enable_smart_diacritization = enable_smart_diacritization

    def analyze_context(self, text: str) -> Tuple[str, str, str, List[str]]:
        """
        تحليل السياق والنبرة والسرعة والكلمات المحورية قبل التشكيل.
        يرجع: (intent, emotion, pace, emphasis_words)
        """
        t = (text or "").strip()
        low = t.lower()

        # 1. المزاح والمداعبة الخفيفة
        if (
            re.search(r'(ه{3,}|هههه|ههه)', t)
            or any(w in low for w in ("امزح", "نكتة", "ضحك", "فهمتني غلط", "غريب", "متأكد من الكلام هذا"))
            or ("يا راجل" in t and ("؟" in t or "?" in t))
        ):
            emphasis = [w for w in ("لا لا", "غلط", "امزح", "فهمتني", "غريب", "متأكد") if w in t]
            return (
                "humor",
                "lighthearted, playful teasing with a warm smile, natural and unexaggerated",
                "lively conversational pace",
                emphasis,
            )

        # 2. الحزن أو التعب
        if any(w in low for w in ("تعبان", "مرهق", "حزين", "مضايق", "زعلان", "مش عارف شن ندير", "صعب", "مشكلة كبيرة")):
            emphasis = [w for w in ("بصراحة", "تعبان", "مش عارف") if w in t]
            return (
                "tired_sad",
                "Calm, empathetic, grounded, and gentle without overacting",
                "slightly slower, unhurried pace",
                emphasis,
            )

        # 3. التحذير والتنبيه الجاد
        if any(w in low for w in ("انتبه", "احذر", "تحذير", "خطر", "ممنوع", "بالك", "رد بالك")):
            emphasis = [w for w in ("انتبه", "احذر", "رد بالك", "خطر", "ممنوع") if w in t]
            return (
                "warning",
                "Serious, attentive, and firm without sounding harsh",
                "steady, deliberate pace",
                emphasis,
            )

        # 4. السؤال الاستنكاري أو الاستغراب بسؤال (يفحص قبل الحماس العام عند وجود ؟)
        if ("؟" in t or "?" in t) and (
            "!" in t
            or any(w in low for w in ("معقولة", "علاش هكي", "كيف هكي", "من جدك", "جديات", "شن هذا", "مستحيل"))
        ):
            emphasis = [w for w in ("علاش", "معقولة", "كيف", "جديات", "شن") if w in t]
            return (
                "rhetorical_question",
                "Incredulous rhetorical question: expressive skeptical lift stressing the key word rather than a flat question ending",
                "expressive conversational pace",
                emphasis,
            )

        # 5. الحماس والاستغراب
        if "!" in t and any(w in low for w in ("تخيل", "صارلي", "صار", "معقولة", "مش معقول", "واو", "مستحيل", "جديات", "والله", "يا راجل", "ممتازة", "ممتاز", "رائع")):
            emphasis = [w for w in ("يا راجل", "مش معقول", "تخيل", "معقولة", "مستحيل", "والله", "ممتازة") if w in t]
            return (
                "excitement_surprise",
                "genuinely enthusiastic in rhythm and bright pitch variation, lively without shouting",
                "energetic conversational pace",
                emphasis,
            )

        # 6. الفضول والاهتمام بسؤال
        if ("؟" in t or "?" in t) and any(w in low for w in ("استنى", "كيف صارت", "احكيلي", "الحكاية", "القصة", "وش صار", "شن صار")):
            emphasis = [w for w in ("استنى", "كيف", "صارت", "الحكاية") if w in t]
            return (
                "curiosity",
                "genuinely intrigued and curious, leaning in with an engaging upward inflection",
                "engaged conversational pace",
                emphasis,
            )

        # 7. السؤال الحقيقي
        if "؟" in t or "?" in t or any(t.startswith(q) for q in ("كيف", "شن", "وين", "امتى", "ليش", "هل", "من ")):
            emphasis = [w for w in ("كيف", "شن", "أخبارك", "وين", "امتى", "اليوم") if w in t]
            return (
                "genuine_question",
                "warm, curious friend asking naturally with a clear upward lift at the end",
                "natural conversational pace",
                emphasis,
            )

        # 8. التروّي والتفكير
        if "..." in t or any(w in low for w in ("استنى", "لحظة", "ثواني", "خليني نفكر", "خلي نشوف", "دقيقة")):
            emphasis = [w for w in ("نفكر", "فكرة", "استنى", "شوية") if w in t]
            return (
                "thinking_pause",
                "thoughtful and reflective, with a brief natural pause before the new idea",
                "unhurried, reflective pace",
                emphasis,
            )

        # 9. الإعجاب والدفء
        if any(w in low for w in ("عجبتني", "عجبني", "واجد", "رهيبة", "تحفة", "فكرة حلوة", "ما شاء الله", "ممتاز")):
            emphasis = [w for w in ("بصراحة", "عجبتني", "واجد", "حلوة") if w in t]
            return (
                "warm_appreciation",
                "warm and genuinely appreciative with sincere upbeat cadence",
                "warm conversational pace",
                emphasis,
            )

        # 10. الطمأنة والهدوء
        if any(w in low for w in ("ما تخاف", "ولا يهمك", "عادي", "بسيطة", "اطمن", "إن شاء الله خير", "ما تشيل هم", "خذ وقتك", "مفيش مشكلة")):
            emphasis = [w for w in ("ولا يهمك", "بسيطة", "خذ وقتك", "عادي", "مفيش مشكلة") if w in t]
            return (
                "reassurance",
                "calm, warm, unhurried, and comforting like a close friend",
                "relaxed, gentle pace",
                emphasis,
            )

        # 10. الشرح (نصوص متوسطة أو طويلة)
        if len(t) > 110:
            return (
                "explanation",
                "Engaging conversational explanation with varied pitch across clauses, never like a newsreader",
                "clear moderate pace with brief breathing pauses between ideas",
                [],
            )

        # 11. الحديث العادي
        return (
            "casual_chat",
            "Relaxed, warm, spontaneous friendly chat with varied sentence endings",
            "natural everyday conversational pace",
            [],
        )

    def _apply_selective_diacritics(self, text: str) -> str:
        """
        تطبيق تشكيل ذكي انتقائي فقط للكلمات الملتبسة، مع حماية تامة للكلمات الليبية
        وعدم تغيير أي كلمة أو إضافة حركات فصحى متكلفة.
        """
        if not self.enable_smart_diacritization or not text:
            return text

        # استبدال ضحكات متصلة مثل "هههه" بـ "هاها" خفيفة حتى لا يتهجى النموذج حرف الهاء
        processed = re.sub(r'\bه{3,}\b', 'هاها', text)

        tokens = re.split(r'(\s+)', processed)
        out_tokens: List[str] = []
        for tok in tokens:
            if not tok or tok.isspace():
                out_tokens.append(tok)
                continue

            # فصل علامات الترقيم المحيطة بالكلمة
            m = re.match(r'^([^\w\u0600-\u06FF]*)(.*?)([^\w\u0600-\u06FF]*)$', tok)
            if not m:
                out_tokens.append(tok)
                continue
            lead, core, trail = m.groups()
            if not core:
                out_tokens.append(tok)
                continue

            # إذا كانت الكلمة تحتوي بالفعل على تشكيل، لا نعبث بها
            if re.search(r'[\u064B-\u065F\u0670]', core):
                out_tokens.append(tok)
                continue

            core_low = core.lower()
            if core_low in LIBYAN_PROTECTED_WORDS:
                out_tokens.append(tok)
                continue

            if core_low in SELECTIVE_AMBIGUOUS_MAP:
                out_tokens.append(f"{lead}{SELECTIVE_AMBIGUOUS_MAP[core_low]}{trail}")
            else:
                out_tokens.append(tok)

        return "".join(out_tokens)

    def _shape_pauses_and_rhythm(self, text: str) -> str:
        """تنسيق علامات الترقيم لتوجيه الوقفات الطبيعية بدون تقطيع متكلف أو تفكيك (...)."""
        t = re.sub(r'\s+', ' ', (text or '')).strip()
        # حماية الثلاث نقاط (...) قبل ضبط مسافات علامات الترقيم
        t = re.sub(r'\.{2,}', ' <ELLIPSIS> ', t)
        t = re.sub(r'([،,.!?؟])\s*', r'\1 ', t)
        t = re.sub(r'\s+([،,.!?؟])', r'\1', t)
        t = t.replace(' <ELLIPSIS> ', '... ').replace('<ELLIPSIS>', '...')
        return re.sub(r'\s+', ' ', t).strip()

    def _build_style_instruction(
        self,
        intent: str,
        emotion: str,
        pace: str,
        emphasis_words: List[str],
        rate_setting: str = "+0%",
    ) -> str:
        """بناء توجيه صوتي مقتضب وحيوي لتنغيم Gemini TTS بدون تكرار أو حشو."""
        rate_note = ""
        r_str = str(rate_setting or "+0%")
        if r_str.startswith("-") or r_str in ("0.75", "0.8"):
            rate_note = ", slightly slower"
        elif any(x in r_str for x in ("+30", "+40", "+50", "+60", "+80", "+100", "2.0", "3.0")):
            rate_note = ", brisker"

        emp_note = f", light stress on ({', '.join(emphasis_words)})" if emphasis_words else ""

        return (
            f"Say naturally in lively white Libyan Arabic like a close friend "
            f"({emotion}, {pace}{rate_note}{emp_note}; varied pitch and endings):"
        )

    def prepare(self, clean_text: str, rate_setting: str = "+0%") -> SpeechPrepResult:
        """تهيئة النص العربي بالكامل للعرض على Gemini TTS مع إرجاع جميع بيانات التحليل."""
        intent, emotion, pace, emphasis = self.analyze_context(clean_text)
        diacritized = self._apply_selective_diacritics(clean_text)
        shaped = self._shape_pauses_and_rhythm(diacritized)
        style_inst = self._build_style_instruction(
            intent=intent,
            emotion=emotion,
            pace=pace,
            emphasis_words=emphasis,
            rate_setting=rate_setting,
        )
        return SpeechPrepResult(
            original_text=clean_text,
            speech_text=shaped,
            intent=intent,
            emotion=emotion,
            pace=pace,
            emphasis_words=emphasis,
            style_instruction=style_inst,
        )


speech_preprocessor = ArabicSpeechPreprocessor(enable_smart_diacritization=True)
