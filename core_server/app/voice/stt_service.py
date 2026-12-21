import io
import re
import base64
import logging
from typing import Optional
import httpx
from groq import AsyncGroq
from app.core.config import settings

logger = logging.getLogger("samir.voice.stt")

# تلقين مسبق لمساعد Whisper للتعرف على اللهجة الليبية والعربية والأسماء التقنية
LIBYAN_ARABIC_WHISPER_PROMPT = (
    "محادثة باللغة العربية واللهجة الليبية مع المساعد الذكي سمير. "
    "كلمات شائعة: سمير، شنو الجو، تمام يا طيب، شن صار، باهي، ديرلي، شوفلي، "
    "افتح Discord, Brave, YouTube, OBS, DaVinci Resolve, Knight Quest, Claude, VS Code."
)

COMMON_HALLUCINATIONS = [
    "اشتركوا في القناة", "اشترك في القناة", "شكرا للمشاهدة", "شكراً للمشاهدة",
    "مرحبا بكم في القناة", "لاتنسوا الاشتراك", "لا تنسوا الاشتراك",
    "subtitles by", "subscribe to", "thank you for watching", "watching!",
    "ترجمة نانسي قنقر", "ترجمة", "نانسي قنقر", "تُرجمت بواسطة",
    "[صمت]", "[موسيقى]", "[ضحك]", "[تصفيق]"
]


class STTService:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key or settings.GROQ_API_KEY or "").strip()
        self.client = AsyncGroq(api_key=self.api_key) if self.api_key else None

    def reload_client(self, api_key: Optional[str] = None) -> None:
        """إعادة تهيئة عميل Groq STT فوراً عند تحديث المفاتيح في بيئة التشغيل أو عبر الـ API."""
        new_key = (api_key or settings.GROQ_API_KEY or "").strip()
        if new_key != self.api_key or (new_key and self.client is None):
            self.api_key = new_key
            self.client = AsyncGroq(api_key=self.api_key) if self.api_key else None
            logger.info(f"STTService client reloaded (configured={bool(self.client)}).")

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language: str = "ar"
    ) -> str:
        """
        تحويل الصوت إلى نص بدقة وسرعة فائقة مع نظام احتياطي متعدد الطبقات:
        1. Groq Whisper Large v3 Turbo (فائق السرعة ~200ms)
        2. Groq Whisper Large v3
        3. Gemini 3.5 Flash Lite (احتياطي سحابي قوي لا يضرب rate limit نهائياً)
        """
        if not audio_bytes or len(audio_bytes) < 400:
            logger.debug("Audio bytes too small (<400 bytes), skipping STT.")
            return ""

        # المحاولة 1: Groq Whisper
        text = await self._transcribe_groq(audio_bytes, filename, language)

        # المحاولة 2: Gemini السحابي (إذا كان مُعداً)
        if not text and settings.GEMINI_API_KEY:
            logger.info("Cloud STT returned empty or failed. Attempting Gemini STT fallback...")
            text = await self._transcribe_gemini(audio_bytes, filename)

        # المحاولة 3: Faster-Whisper محلياً — لا يرسل الصوت لأي خدمة خارجية.
        if not text and settings.LOCAL_STT_ENABLED:
            logger.info("Cloud STT unavailable; attempting local Faster-Whisper fallback...")
            text = await self._transcribe_local(audio_bytes, filename, language)

        # فلترة الهلوسات
        cleaned = self._clean_transcription(text)
        if cleaned:
            logger.info(f"Final STT Transcription result: '{cleaned}'")
        return cleaned

    async def _transcribe_groq(self, audio_bytes: bytes, filename: str, language: str) -> str:
        # مزامنة تلقائية لمفتاح Groq إذا أُضيف بعد بدء تشغيل الخادم
        if (settings.GROQ_API_KEY or "").strip() and (not self.client or self.api_key != (settings.GROQ_API_KEY or "").strip()):
            self.reload_client()
        if not self.client:
            return ""

        models_to_try = [
            "whisper-large-v3-turbo",
            settings.GROQ_STT_MODEL or "whisper-large-v3"
        ]
        # إزالة التكرار مع الحفاظ على الترتيب
        seen = set()
        models = [m for m in models_to_try if not (m in seen or seen.add(m))]

        for model in models:
            try:
                audio_file = (filename, io.BytesIO(audio_bytes))
                transcription = await self.client.audio.transcriptions.create(
                    file=audio_file,
                    model=model,
                    prompt=LIBYAN_ARABIC_WHISPER_PROMPT,
                    language=language,
                    temperature=0.0
                )
                text = (transcription.text or "").strip()
                if text:
                    return text
            except Exception as e:
                logger.warning(f"Groq STT model '{model}' error: {e}")

        return ""

    async def _transcribe_local(self, audio_bytes: bytes, filename: str, language: str) -> str:
        """Optional offline STT. Install faster-whisper to enable this fallback."""
        try:
            import asyncio
            import io
            from faster_whisper import WhisperModel

            # Cache the model instance; load/download only after the user enables it.
            if not hasattr(self, "_local_model"):
                self._local_model = WhisperModel(
                    settings.LOCAL_STT_MODEL or "base",
                    device="cpu",
                    compute_type="int8",
                )

            def _run():
                segments, _info = self._local_model.transcribe(
                    io.BytesIO(audio_bytes),
                    language=language or "ar",
                    vad_filter=True,
                    beam_size=3,
                )
                return " ".join(segment.text.strip() for segment in segments).strip()

            return await asyncio.to_thread(_run)
        except ImportError:
            logger.warning("Local STT enabled but faster-whisper is not installed")
        except Exception as e:
            logger.warning("Local Faster-Whisper transcription failed: %s", e)
        return ""

    async def _transcribe_gemini(self, audio_bytes: bytes, filename: str) -> str:
        try:
            mime_type = "audio/webm"
            if filename.endswith(".wav"):
                mime_type = "audio/wav"
            elif filename.endswith(".mp4") or filename.endswith(".m4a"):
                mime_type = "audio/mp4"
            elif filename.endswith(".mp3"):
                mime_type = "audio/mp3"
            elif filename.endswith(".ogg"):
                mime_type = "audio/ogg"

            audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

            prompt_text = (
                "قم بتحويل هذا التسجيل الصوتي بدقة إلى نص مكتوب باللغة العربية (أو اللهجة الليبية/العامية) "
                "كما نطقها المتحدث تماماً بدون أي شروحات أو مقدمات أو علامات إضافية. "
                "إذا كان التسجيل عبارة عن صمت تام أو تشويش بدون كلام مفيد، أرجع فقط: [صمت]"
            )

            payload = {
                "contents": [{
                    "role": "user",
                    "parts": [
                        {"inlineData": {"mimeType": mime_type, "data": audio_b64}},
                        {"text": prompt_text}
                    ]
                }],
                "generationConfig": {
                    "temperature": 0.0,
                    "maxOutputTokens": 256
                }
            }

            async with httpx.AsyncClient(timeout=15.0) as client:
                for gemini_audio_model in (settings.GEMINI_MODEL or "gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-transcribe"):
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_audio_model}:generateContent?key={settings.GEMINI_API_KEY}"
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            txt = "".join(p.get("text", "") for p in parts if "text" in p).strip()
                            if txt:
                                return txt
                    else:
                        logger.warning(f"Gemini STT ({gemini_audio_model}) failed: {resp.status_code} - {resp.text[:160]}")
        except Exception as e:
            logger.error(f"Error in Gemini STT fallback: {e}")

        return ""


    def _clean_transcription(self, text: str) -> str:
        if not text:
            return ""

        text_clean = text.strip()
        lower_text = text_clean.lower()

        # فحص الهلوسات الشائعة
        for h in COMMON_HALLUCINATIONS:
            if h.lower() in lower_text:
                logger.info(f"Ignoring hallucination match '{h}': '{text_clean}'")
                return ""

        # فحص إذا كان صمتاً أو بدون أحرف مفيدة
        stripped_symbols = re.sub(r'[\s\.\,\!\؟\-\_\[\]\(\)]', '', text_clean)
        if len(stripped_symbols) < 2:
            return ""

        return text_clean


stt_service = STTService()
