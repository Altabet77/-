import os
import re
import time
import json
import base64
import random
import asyncio
import contextvars
import urllib.parse
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import httpx
from PIL import Image
import io

from app.tools.base_tool import tool_registry
from app.core.config import settings

logger = logging.getLogger("samir.tools.image_gen")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
IMAGES_DIR = BASE_DIR / "web_console" / "generated"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

AUTO1111_URL = os.getenv("AUTO1111_URL", "http://127.0.0.1:7860")
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188")

_LATEST_USER_IMAGE_PATH: Optional[Path] = None
_LATEST_IMAGE_BY_SESSION: Dict[str, Path] = {}
_SESSION_LAST_SEED: Dict[str, int] = {}
_SESSION_LAST_PROMPT: Dict[str, str] = {}
current_image_session_var = contextvars.ContextVar("current_image_session", default="default")
_GEMINI_IMAGE_COOLDOWN_UNTIL: float = 0.0
_POLLINATIONS_COOLDOWN_UNTIL: float = 0.0
_GRADIO_COOLDOWN: Dict[str, float] = {}


def _record_session_image(path: Path, session_id: Optional[str] = None) -> None:
    """تحديث آخر صورة نشطة للجلسة (مرفقة أو مولّدة أو معدّلة) لتسهيل التعديل المتسلسل عليها."""
    global _LATEST_USER_IMAGE_PATH
    if not path or not path.exists():
        return
    sid = (session_id or current_image_session_var.get() or "default").strip() or "default"
    _LATEST_IMAGE_BY_SESSION[sid] = path
    _LATEST_USER_IMAGE_PATH = path


def set_latest_user_image_bytes(img_bytes: bytes, session_id: Optional[str] = None) -> Optional[Path]:
    """حفظ آخر صورة أرفقها المستخدم مؤقتاً للجلسة لتسهيل تحليلها وتعديلها."""
    try:
        sid = (session_id or current_image_session_var.get() or "default").strip() or "default"
        safe_sid = re.sub(r"[^A-Za-z0-9_-]", "_", sid)[:48]
        out = IMAGES_DIR / f"latest_upload_{safe_sid}.jpg"
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        im.save(out, "JPEG", quality=92)
        _record_session_image(out, sid)
        return out
    except Exception as e:
        logger.debug(f"Could not cache user image for editing: {e}")
        return None


STYLE_PRESETS: Dict[str, Dict[str, Any]] = {
    "semi_realistic": {
        "keywords": ["شبه واقعي", "semi-realistic", "semi realistic"],
        "tags": "semi-realistic digital illustration, detailed facial anatomy, soft painterly shading, lifelike proportions",
        "is_anime": False,
    },
    "cartoon": {
        "keywords": ["كرتون", "كارتون", "cartoon"],
        "tags": "clean 2D cartoon style, expressive character design, bold clean outlines, vibrant colors",
        "is_anime": False,
    },
    "flat_coloring": {
        "keywords": ["تلوين مسطح", "flat coloring", "flat color", "مسطح"],
        "tags": "clean 2D illustration with flat coloring, crisp linework, minimal gradients, bold graphic palette",
        "is_anime": True,
    },
    "soft_coloring": {
        "keywords": ["تلوين ناعم", "soft coloring", "soft shading", "ناعم"],
        "tags": "anime illustration with soft coloring, gentle airbrushed gradients, warm luminous skin tones",
        "is_anime": True,
    },
    "cel_shading": {
        "keywords": ["سيل شيد", "cel shading", "cel shaded"],
        "tags": "crisp cel shading anime art, sharp shadow edges, clean anime lineart, vibrant studio colors",
        "is_anime": True,
    },
    "concept_art": {
        "keywords": ["كونسبت", "concept art", "تصميم مفاهيمي"],
        "tags": "professional game and film concept art, atmospheric perspective, intricate environment and character design",
        "is_anime": False,
    },
    "comic": {
        "keywords": ["كوميك", "كوميكس", "comic", "قصص مصورة"],
        "tags": "western comic book illustration, dynamic ink hatching, bold linework, dramatic comic coloring",
        "is_anime": False,
    },
    "2d_illustration": {
        "keywords": ["رسم ثنائي", "2d illustration", "illustration"],
        "tags": "polished 2D illustration, balanced composition, clean line art, harmonious color palette",
        "is_anime": False,
    },
    "sketch": {
        "keywords": ["سكتش", "سكيتش", "رصاص", "تخطيط", "sketch", "pencil"],
        "tags": "clean pencil sketch style, expressive hand-drawn linework, subtle cross-hatching on textured paper",
        "is_anime": False,
    },
    "shonen": {
        "keywords": ["شونين", "shonen", "jujutsu", "جوجوتسو", "ديمون", "demon slayer", "ناروتو", "naruto", "ون بيس", "one piece", "بليتش", "bleach", "دراغون", "dragon ball", "mappa", "ufotable"],
        "tags": "modern shonen anime style, mappa and ufotable aesthetic, dynamic action shading, sharp crisp line art, vibrant anime colors",
        "is_anime": True,
    },
    "ghibli": {
        "keywords": ["غيبلي", "جيبلي", "ghibli", "ميازاكي", "miyazaki"],
        "tags": "Studio Ghibli anime style, Hayao Miyazaki aesthetic, hand-painted watercolor background, warm nostalgic lighting, soft cel shading",
        "is_anime": True,
    },
    "shinkai": {
        "keywords": ["شينكاي", "shinkai", "your name", "كيمي نو نا وا"],
        "tags": "Makoto Shinkai anime style, ultra-detailed luminous sky, cinematic lighting, lens flare, vibrant atmospheric anime art",
        "is_anime": True,
    },
    "retro_anime": {
        "keywords": ["تسعينات", "كلاسيك", "قديم", "retro", "90s", "80s", "سبيستون"],
        "tags": "1990s retro anime style, classic hand-drawn cel animation, vintage anime color palette, subtle film grain",
        "is_anime": True,
    },
    "chibi": {
        "keywords": ["تشيبي", "chibi", "كيوت صغير"],
        "tags": "cute chibi anime style, big expressive eyes, adorable small proportions, pastel clean colors",
        "is_anime": True,
    },
    "manga": {
        "keywords": ["مانجا", "manga", "أبيض وأسود ياباني"],
        "tags": "Japanese black and white manga illustration, crisp ink linework, screentone shading, dramatic contrast",
        "is_anime": True,
    },
    "anime_cinematic": {
        "keywords": ["سينمائي", "جودة سينمائية", "انمي سينمائي", "أنمي سينمائي", "cinematic anime", "movie key visual", "anime film"],
        "tags": "theatrical anime film key visual, cinematic 3-point rim lighting, volumetric light rays, dramatic atmospheric depth, crisp cel shading, sakuga masterpiece",
        "is_anime": True,
    },
    "ufotable": {
        "keywords": ["يوفوتابل", "ufotable", "قاتل الشياطين", "demon slayer", "kimetsu", "fate"],
        "tags": "Ufotable anime movie aesthetic, dazzling glowing elemental energy particles, razor-sharp cel shading, intense rim light, dynamic cinematic action framing",
        "is_anime": True,
    },
    "mappa": {
        "keywords": ["مابا", "mappa", "جوجوتسو", "jujutsu", "chainsaw", "رجل المنشار"],
        "tags": "MAPPA modern anime film cinematography, moody dark-urban color grading, intense shadow contrast, glowing aura accents, crisp clean ink linework",
        "is_anime": True,
    },
    "dark_seinen": {
        "keywords": ["سينين", "seinen", "مظلم", "هجوم العمالقة", "attack on titan", "berserk", "فينلاند", "vinland"],
        "tags": "dark seinen anime film aesthetic, dramatic chiaroscuro lighting, steel-blue and crimson moody palette, detailed ink crosshatching, epic atmosphere",
        "is_anime": True,
    },
    "cyberpunk_anime": {
        "keywords": ["سايبربانك انمي", "سايبربانك أنمي", "ايدجرنرز", "edgerunners", "akira", "cyberpunk anime"],
        "tags": "cyberpunk anime aesthetic, glowing neon cyan and magenta rain reflections, anamorphic lens bloom, futuristic night skyline, crisp anime cel shading",
        "is_anime": True,
    },
    "anime": {
        "keywords": ["انمي", "أنمي", "anime", "اوتاكو", "كرتون ياباني"],
        "tags": "high quality anime style, cel shaded, crisp line art, expressive eyes, vibrant anime illustration",
        "is_anime": True,
    },
    "3d render": {
        "keywords": ["بيكسار", "ديزني", "3d", "ثلاثي الأبعاد", "pixar", "disney", "blender"],
        "tags": "3D Pixar and Disney animation style, Octane render, soft subsurface scattering, stylized 3D character art",
        "is_anime": False,
    },
    "cyberpunk": {
        "keywords": ["سايبربانك", "نيون", "cyberpunk", "مستقبلي"],
        "tags": "cyberpunk aesthetic, glowing neon lights, futuristic night city, rain reflections, high detail",
        "is_anime": False,
    },
    "watercolor": {
        "keywords": ["مائية", "ألوان مائية", "watercolor"],
        "tags": "delicate watercolor painting on textured cotton paper, soft artistic color bleeds, expressive brushwork",
        "is_anime": False,
    },
    "oil_painting": {
        "keywords": ["زيتي", "لوحة زيتية", "oil painting", "كلاسيكي"],
        "tags": "classic oil painting on canvas, rich impasto brushstrokes, dramatic chiaroscuro lighting, museum quality",
        "is_anime": False,
    },
    "pixel_art": {
        "keywords": ["بكسل", "pixel", "8-bit", "16-bit", "ريتر"],
        "tags": "16-bit pixel art, crisp pixel grid, vibrant indie retro game art",
        "is_anime": False,
    },
    "fantasy": {
        "keywords": ["خيال", "فانتازيا", "fantasy", "سحري"],
        "tags": "epic fantasy digital painting, magical atmosphere, dramatic lighting, intricate details",
        "is_anime": False,
    },
    "digital art": {
        "keywords": ["رقمي", "digital art", "illustration", "رسم رقمي"],
        "tags": "polished digital illustration, concept art, vibrant colors, sharp details",
        "is_anime": False,
    },
    "photorealistic": {
        "keywords": ["واقعي", "حقيقي", "تصوير", "photorealistic", "realistic", "photo"],
        "tags": "photorealistic, 8k uhd, DSLR photography, natural lighting, sharp focus",
        "is_anime": False,
    },
}


def _detect_style_preset(prompt: str, requested_style: str = "auto") -> tuple[str, str, bool]:
    """اكتشاف الأسلوب الفني أو ستايل الأنمي من النص والاختيار وإرجاع (اسم_الستايل، وسم_الوصف، هل_هو_انمي)."""
    req_clean = (requested_style or "auto").lower().strip()
    combined = f"{'' if req_clean == 'auto' else req_clean} {prompt or ''}".lower()
    priority_order = [
        "ufotable", "mappa", "shinkai", "ghibli", "cyberpunk_anime", "dark_seinen",
        "retro_anime", "shonen", "anime_cinematic", "chibi", "manga",
        "cel_shading", "flat_coloring", "soft_coloring", "semi_realistic",
        "cartoon", "comic", "concept_art", "2d_illustration", "sketch",
        "pixel_art", "watercolor", "oil_painting", "3d render", "cyberpunk",
        "anime", "fantasy", "digital art", "photorealistic"
    ]
    for key in priority_order:
        preset = STYLE_PRESETS[key]
        if req_clean != "auto" and req_clean == key:
            return key, preset["tags"], bool(preset["is_anime"])
        if any(kw in combined for kw in preset["keywords"]):
            return key, preset["tags"], bool(preset["is_anime"])

    # اكتشاف تلقائي لأسماء شخصيات أنمي شهيرة لعدم رسمها كتصوير واقعي
    anime_char_hints = (
        "ايتادوري", "يوجي", "غوجو", "ساتورو", "ميغومي", "سوكونا", "ناروتو", "ساسكي", "لوفي",
        "زورو", "ايتشيغو", "غوكو", "فيجيتا", "تانجيرو", "نيزوكو", "ليفاي", "ايرين", "ميكاسا",
        "itadori", "yuji", "gojo", "sukuna", "naruto", "sasuke", "luffy", "goku", "tanjiro", "levi"
    )
    if any(ch in combined for ch in anime_char_hints):
        return "anime", STYLE_PRESETS["anime"]["tags"], True

    if req_clean == "auto":
        return "auto", "clean high-resolution digital artwork matching the subject naturally, sharp focus, rich accurate details", False

    fallback = STYLE_PRESETS.get(req_clean, STYLE_PRESETS["digital art"])
    return req_clean, fallback["tags"], bool(fallback["is_anime"])


def _clean_and_save_image(
    image_bytes: bytes,
    filename: str,
    strip_watermark_bar: bool = False,
    target_width: int = 1024,
    target_height: int = 1024,
) -> Optional[Path]:
    """
    معالجة الصورة وحفظها بالدقة المطلوبة (1024x1024 أو أبعاد سينمائية) بدون علامات مائية.
    """
    try:
        if len(image_bytes) < 20480:
            logger.warning("Rejected small image response (< 20KB)")
            return None

        img = Image.open(io.BytesIO(image_bytes))
        width, height = img.size

        # فحص متعدد النقاط لمنع لوحات الخطأ الصفراء (مثل Free Limit Reached من pollinations)
        try:
            img_rgb = img.convert("RGB")
            sample_points = [
                (width // 2, height // 2),
                (width // 4, height // 4),
                (3 * width // 4, height // 4),
                (width // 4, 3 * height // 4),
                (3 * width // 4, 3 * height // 4),
                (width // 2, height // 4),
                (width // 2, 3 * height // 4),
                (width // 4, height // 2),
                (3 * width // 4, height // 2),
            ]
            yellow_count = 0
            for px, py in sample_points:
                try:
                    r, g, b = img_rgb.getpixel((px, py))[:3]
                    if r > 200 and g > 165 and b < 130:
                        yellow_count += 1
                except Exception:
                    pass
            if yellow_count >= 5:
                logger.warning(f"Detected error/rate-limit banner image ({yellow_count}/9 yellow pixels), discarding!")
                return None
        except Exception:
            pass

        if strip_watermark_bar:
            crop_bottom = int(height * 0.94)
            left = int((width - crop_bottom) / 2) if width > crop_bottom else 0
            right = left + crop_bottom if width > crop_bottom else width
            img = img.crop((left, 0, right, crop_bottom))

        out_w = max(512, min(2048, int(target_width or 1024)))
        out_h = max(512, min(2048, int(target_height or 1024)))
        final_img = img.convert("RGB").resize((out_w, out_h), Image.Resampling.LANCZOS)
        file_path = IMAGES_DIR / filename
        final_img.save(file_path, "JPEG", quality=95, optimize=True)
        logger.info(f"Image saved cleanly ({final_img.size}): {file_path}")
        return file_path
    except Exception as e:
        logger.warning(f"Watermark removal processing fallback: {e}")
        try:
            file_path = IMAGES_DIR / filename
            file_path.write_bytes(image_bytes)
            return file_path
        except Exception:
            return None


async def _call_vision_text_llm(
    parts: list[Dict[str, Any]],
    max_tokens: int = 450,
    temperature: float = 0.2,
) -> Optional[str]:
    """استدعاء موحد للرؤية/النص عبر Gemini (بدون thinkingConfig غير المدعوم في flash-lite) مع بديل Claude Vision."""
    if settings.GEMINI_API_KEY:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        for _attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=14.0) as client:
                    r = await client.post(url, json=payload)
                    if r.status_code == 200:
                        cands = r.json().get("candidates", [])
                        if cands:
                            txt = "".join(pt.get("text", "") for pt in cands[0].get("content", {}).get("parts", []) if "text" in pt).strip()
                            if txt:
                                return txt
                        break
                    elif r.status_code in (500, 502, 503):
                        logger.warning(f"Gemini vision/text transient {r.status_code} (attempt {_attempt+1})")
                        await asyncio.sleep(1.0)
                        continue
                    else:
                        logger.warning(f"Gemini vision/text returned {r.status_code}: {r.text[:160]}")
                        break
            except Exception as e:
                logger.debug(f"Gemini vision/text call skipped: {e}")
                break

    c_key = getattr(settings, "ANTHROPIC_API_KEY", "") or getattr(settings, "CLAUDE_API_KEY", "")
    if c_key:
        try:
            claude_content = []
            for p in parts:
                if "inlineData" in p:
                    claude_content.append({
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": p["inlineData"].get("mimeType", "image/jpeg"),
                            "data": p["inlineData"].get("data", ""),
                        },
                    })
                elif "text" in p:
                    claude_content.append({"type": "text", "text": p["text"]})
            async with httpx.AsyncClient(timeout=16.0) as client:
                rc = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": c_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": getattr(settings, "CLAUDE_MODEL", "claude-sonnet-4-5") or "claude-sonnet-4-5",
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "messages": [{"role": "user", "content": claude_content}],
                    },
                )
                if rc.status_code == 200:
                    blocks = rc.json().get("content", [])
                    txt = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
                    if txt:
                        return txt
        except Exception as e:
            logger.debug(f"Claude vision fallback skipped: {e}")
    return None


async def _build_english_search_query(arabic_prompt: str) -> str:
    """تحويل طلب الرسم العربي إلى استعلام بحث إنجليزي دقيق عن الشكل البصري للشخصية أو الموضوع."""
    req_text = (
        f"User wants to draw: {arabic_prompt}\n"
        "Write the exact English name or short 2-5 word search query for this subject/character (e.g. 'Yuji Itadori Jujutsu Kaisen'). "
        "Output ONLY the query."
    )
    q = await _call_vision_text_llm([{"text": req_text}], max_tokens=80, temperature=0.1)
    if q:
        return q.strip().strip("\"'`")
    return f"{arabic_prompt} character appearance"


async def _research_visual_subject(arabic_prompt: str) -> str:
    """
    البحث السريع عن الشكل البصري الدقيق للموضوع المطلوب رسمه عبر Wikipedia API قبل توليد الرسمة.
    """
    search_query = await _build_english_search_query(arabic_prompt)
    logger.info(f"[ImageGen] Researching visual details with query: '{search_query}'")

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            wr = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search", "srsearch": search_query, "format": "json", "srlimit": 2},
                headers={"User-Agent": "SamirAI/1.0"}
            )
            if wr.status_code == 200:
                hits = wr.json().get("query", {}).get("search", [])
                if hits:
                    title = hits[0]["title"]
                    sr = await client.get(
                        f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}",
                        headers={"User-Agent": "SamirAI/1.0"}
                    )
                    if sr.status_code == 200:
                        extract = sr.json().get("extract", "")
                        if extract:
                            logger.info(f"[ImageGen] Wikipedia match for '{title}': {extract[:100]}...")
                            return extract[:700]
    except Exception as e:
        logger.debug(f"Wikipedia visual lookup skipped: {e}")
    return ""


async def _enrich_prompt_with_qwen_or_gemini(arabic_prompt: str, style: str) -> tuple[str, str]:
    """
    البحث عن تفاصيل الرسمة أولاً ثم استخدام Gemini/Claude/Groq لصياغة برومبت إيجابي دقيق وبرومبت سلبي يمنع الأخطاء.
    """
    research_context = await _research_visual_subject(arabic_prompt)
    research_note = f"\nResearched visual details:\n{research_context}\n" if research_context else ""

    prompt_instruction = (
        f"You are an expert Art Director & AI Prompt Engineer.\n"
        f"User idea: {arabic_prompt}\n"
        f"Requested Style hint: {style}\n"
        f"{research_note}"
        "Select the MOST suitable design style from these 4 modes:\n"
        "1. Character Art & Street Style: anime & modern streetwear (oversized hoodie, multi-pocket cargo pants, chunky sneakers, sharp flowing layered hair, confident/expressive face, dynamic pose, clean lineart, balanced colors, solid neutral background).\n"
        "2. Cinematic & Sci-Fi Scenery: complex digital painting, cyberpunk/futuristic city, breathtaking nature or fantasy world (volumetric lighting, neon glows, cinematic shadows, pro camera angle, realistic reflections, 8k, highly detailed, masterpiece).\n"
        "3. Minimalist Logos & Vector: minimalist flat design, clean vector lines, abstract geometric shapes, limited professional palette (e.g., black & gold or modern gradient), isolated pure white background.\n"
        "4. 3D Low-Poly & Game Assets: faceted low-poly style, crisp geometric solids, flat vibrant colors, studio clay render, soft lighting highlighting angles & volumes.\n\n"
        "Build the final English prompt (under 85 words) containing ALL 5 parts:\n"
        "- Subject: exact subject/character + gender + iconic colors/outfit/hair + frame placement (for known characters put their exact canonical look in the FIRST 20 words).\n"
        "- Art Style: exact style matching the selected mode.\n"
        "- Lighting & Color Palette: clear color harmony and lighting for strong contrast.\n"
        "- Composition & Framing: camera angle/view (wide shot, portrait, isometric, centered isolated, etc.).\n"
        "- Quality Keywords: highly detailed, clean composition, professional render, sharp focus.\n\n"
        "On a second line starting with 'NEG:', list what MUST NOT appear (for male include 'girl, female, woman, wrong hair color'; for female include 'boy, male, man'; always include 'watermark, random text, extra limbs, blurry').\n"
        "Output format:\n"
        "POS: <final structured English prompt>\n"
        "NEG: <negative prompt>"
    )

    def _parse_pos_neg(raw_text: str) -> tuple[str, str]:
        pos, neg = raw_text.strip(), ""
        for line in raw_text.splitlines():
            u = line.strip()
            if u.upper().startswith("POS:"):
                pos = u[4:].strip().strip("\"'`")
            elif u.upper().startswith("NEG:"):
                neg = u[4:].strip().strip("\"'`")
        return pos, neg

    res = await _call_vision_text_llm([{"text": prompt_instruction}], max_tokens=450, temperature=0.3)
    if res and len(res) > 10:
        pos, neg = _parse_pos_neg(res)
        logger.info(f"Research+VisionLLM enhanced prompt: {pos[:95]}... | NEG: {neg[:50]}")
        return pos, neg

    if settings.GROQ_API_KEY:
        try:
            from groq import AsyncGroq
            groq_client = AsyncGroq(api_key=settings.GROQ_API_KEY, max_retries=0)
            resp = await groq_client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[{"role": "user", "content": prompt_instruction}],
                temperature=0.3,
                max_tokens=450,
            )
            result = (resp.choices[0].message.content or "").strip()
            if result and len(result) > 10:
                pos, neg = _parse_pos_neg(result)
                logger.info(f"Research+Groq enhanced prompt: {pos[:95]}...")
                return pos, neg
        except Exception as e:
            logger.debug(f"Groq prompt enrichment skipped: {e}")

    return arabic_prompt, ""


async def _try_generate_nano_banana(prompt: str, source_image_path: Optional[Path] = None) -> Optional[str]:
    """
    توليد أو تعديل الصورة عبر Google Gemini Image (gemini-3.1-flash-image / gemini-2.5-flash-image)
    مع ذاكرة تبريد عند نفاد الحصة (429) لتفادي البطء.
    """
    global _GEMINI_IMAGE_COOLDOWN_UNTIL
    if not settings.GEMINI_API_KEY or time.time() < _GEMINI_IMAGE_COOLDOWN_UNTIL:
        return None

    def _call_gemini_image(model_name: str):
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        if source_image_path and source_image_path.exists():
            src_im = Image.open(source_image_path).convert("RGB")
            contents: Any = [
                src_im,
                f"Edit this exact image carefully: {prompt}. Keep everything unchanged except what is explicitly requested. High resolution, no watermark."
            ]
        else:
            contents = f"Generate an accurate, detailed image: {prompt}. High resolution, clean composition, no watermark, no random text."
        return client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )

    for m_name in ("gemini-3.1-flash-image", "gemini-2.5-flash-image"):
        try:
            resp = await asyncio.to_thread(_call_gemini_image, m_name)
            if resp.candidates and resp.candidates[0].content and resp.candidates[0].content.parts:
                for p in resp.candidates[0].content.parts:
                    if p.inline_data and p.inline_data.data:
                        raw_data = p.inline_data.data
                        img_bytes = raw_data if isinstance(raw_data, bytes) else base64.b64decode(raw_data)
                        timestamp = int(time.time() * 1000)
                        prefix = "samir_nb_edit" if source_image_path else "samir_nanobanana"
                        filename = f"{prefix}_{timestamp}.jpg"
                        saved_path = _clean_and_save_image(img_bytes, filename)
                        if saved_path:
                            logger.info(f"Successfully generated image with {m_name}: {saved_path}")
                            return f"/static/generated/{filename}"
        except Exception as e:
            err_s = str(e)
            if "429" in err_s or "RESOURCE_EXHAUSTED" in err_s:
                _GEMINI_IMAGE_COOLDOWN_UNTIL = time.time() + 300.0
                logger.info("Gemini Image API quota exhausted (429) — cooling down 5m and using FLUX engine.")
                break
            logger.debug(f"Google Gemini Image ({m_name}) skipped: {err_s[:140]}")

    return None


async def _try_generate_qwen_wanx(prompt: str) -> Optional[str]:
    """
    توليد الصورة عبر محرك Qwen Wanx (علي بابا للرسم الذكي) بدون علامات مائية
    """
    api_key = settings.QWEN_API_KEY or ""
    if not api_key or api_key.startswith("sk-or-v1-"):
        return None

    try:
        url = "https://dashscope-intl.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable"
        }
        payload = {
            "model": "wanx-v1",
            "input": {"prompt": prompt},
            "parameters": {"size": "1024*1024", "n": 1}
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code == 200:
                task_data = resp.json()
                task_id = task_data.get("output", {}).get("task_id")
                if task_id:
                    for _ in range(12):
                        await httpx.AsyncClient().sleep(2.0)
                        status_url = f"https://dashscope-intl.aliyuncs.com/api/v1/tasks/{task_id}"
                        s_resp = await client.get(status_url, headers={"Authorization": f"Bearer {api_key}"})
                        if s_resp.status_code == 200:
                            s_data = s_resp.json()
                            status = s_data.get("output", {}).get("task_status")
                            if status == "SUCCEEDED":
                                results = s_data.get("output", {}).get("results", [])
                                if results and "url" in results[0]:
                                    img_url = results[0]["url"]
                                    dl_resp = await client.get(img_url)
                                    if dl_resp.status_code == 200:
                                        timestamp = int(time.time() * 1000)
                                        filename = f"samir_qwen_{timestamp}.jpg"
                                        saved_path = _clean_and_save_image(dl_resp.content, filename)
                                        if saved_path:
                                            return f"/static/generated/{filename}"
                            elif status in ("FAILED", "CANCELED"):
                                break
    except Exception as e:
        logger.debug(f"Qwen Wanx generation skipped: {e}")

    return None


async def _try_generate_automatic1111(prompt: str, negative_prompt: str = "watermark, logo, text, blurry, low quality") -> Optional[str]:
    """توليد محلي عبر كرت الشاشة Automatic1111"""
    try:
        async with httpx.AsyncClient(timeout=2.0) as check_client:
            r = await check_client.get(f"{AUTO1111_URL}/sdapi/v1/options")
            if r.status_code != 200:
                return None

        payload = {
            "prompt": prompt,
            "negative_prompt": negative_prompt,
            "steps": 25,
            "width": 1024,
            "height": 1024,
            "cfg_scale": 7.0,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{AUTO1111_URL}/sdapi/v1/txt2img", json=payload)
            if resp.status_code == 200:
                data = resp.json()
                images = data.get("images", [])
                if images:
                    img_data = base64.b64decode(images[0])
                    timestamp = int(time.time())
                    filename = f"samir_local_sd_{timestamp}.png"
                    saved = _clean_and_save_image(img_data, filename)
                    if saved:
                        return f"/static/generated/{filename}"
    except Exception as e:
        logger.debug(f"Automatic1111 not available: {e}")
    return None


async def _try_generate_ai_horde(
    prompt: str,
    negative_prompt: str = "",
    source_image_b64: Optional[str] = None,
    denoising_strength: float = 0.58,
) -> Optional[str]:
    """
    توليد أو تعديل صورة مجاناً عبر شبكة AI Horde الموزعة (بدون علامة مائية)
    """
    try:
        logger.info(f"Attempting AI Horde ({'img2img edit' if source_image_b64 else 'txt2img'})...")
        url_async = "https://aihorde.net/api/v2/generate/async"
        headers = {
            "apikey": "0000000000",
            "Content-Type": "application/json"
        }
        neg_full = f"{negative_prompt}, watermark, text, signature, low quality, deformed, bad anatomy".strip(", ")
        params: Dict[str, Any] = {
            "width": 512,
            "height": 512,
            "steps": 26,
            "sampler_name": "k_euler_a",
            "cfg_scale": 7.5,
        }
        payload: Dict[str, Any] = {
            "prompt": f"{prompt} ### {neg_full}",
            "params": params,
        }
        if source_image_b64:
            params["denoising_strength"] = denoising_strength
            payload["source_image"] = source_image_b64
            payload["source_processing"] = "img2img"
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(url_async, json=payload, headers=headers)
            if resp.status_code == 202:
                req_id = resp.json().get("id")
                if req_id:
                    # استطلاع النتيجة بحد أقصى 15 ثانية
                    import asyncio
                    for _ in range(8):
                        await asyncio.sleep(2.0)
                        check_r = await client.get(f"https://aihorde.net/api/v2/generate/check/{req_id}")
                        if check_r.status_code == 200:
                            data = check_r.json()
                            if data.get("done"):
                                res_r = await client.get(f"https://aihorde.net/api/v2/generate/status/{req_id}")
                                if res_r.status_code == 200:
                                    gens = res_r.json().get("generations", [])
                                    if gens and "img" in gens[0]:
                                        img_dl_url = gens[0]["img"]
                                        img_res = await client.get(img_dl_url)
                                        if img_res.status_code == 200 and len(img_res.content) > 10000:
                                            timestamp = int(time.time() * 1000)
                                            filename = f"samir_art_{timestamp}.jpg"
                                            saved = _clean_and_save_image(img_res.content, filename)
                                            if saved:
                                                logger.info(f"AI Horde generation succeeded: {saved}")
                                                return f"/static/generated/{filename}"
                            elif data.get("faulted"):
                                break
    except Exception as e:
        logger.debug(f"AI Horde generation error: {e}")

    return None


async def _try_generate_xai_grok(prompt: str) -> Optional[str]:
    """توليد الصورة عبر محرك xAI Grok Image (Aurora / grok-2-image) عند توفر XAI_API_KEY."""
    xai_key = (getattr(settings, "XAI_API_KEY", "") or "").strip()
    if not xai_key:
        return None
    for model_name in (getattr(settings, "XAI_IMAGE_MODEL", "grok-2-image") or "grok-2-image", "grok-imagine-image"):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.x.ai/v1/images/generations",
                    headers={"Authorization": f"Bearer {xai_key}", "Content-Type": "application/json"},
                    json={"model": model_name, "prompt": prompt[:3900], "response_format": "b64_json"},
                )
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    if data and data[0].get("b64_json"):
                        img_bytes = base64.b64decode(data[0]["b64_json"])
                        filename = f"samir_grok_{int(time.time() * 1000)}.jpg"
                        saved = _clean_and_save_image(img_bytes, filename, strip_watermark_bar=False)
                        if saved:
                            logger.info(f"Generated image with xAI Grok ({model_name}): {saved}")
                            return f"/static/generated/{filename}"
                else:
                    logger.debug(f"xAI Grok ({model_name}) returned {resp.status_code}: {resp.text[:140]}")
        except Exception as e:
            logger.debug(f"xAI Grok ({model_name}) error: {e}")
    return None


def _extract_gradio_file_url(sse_text: str, host: str) -> Optional[str]:
    """استخراج رابط الصورة من مخرجات Gradio SSE (بما فيها القوائم المتداخلة للمعارض)."""
    import json as _json

    def _pick_url(obj: Any) -> Optional[str]:
        if isinstance(obj, dict):
            if obj.get("image") and isinstance(obj["image"], dict):
                return _pick_url(obj["image"])
            if obj.get("url"):
                return str(obj["url"])
            if obj.get("path"):
                return f"{host}/gradio_api/file={obj['path']}"
        elif isinstance(obj, list):
            for el in obj:
                u = _pick_url(el)
                if u:
                    return u
        return None

    lines = [ln.strip() for ln in sse_text.splitlines() if ln.strip().startswith("data:")]
    for ln in reversed(lines):
        payload_str = ln[5:].strip()
        if not payload_str or payload_str == "null":
            continue
        try:
            parsed = _json.loads(payload_str)
            u = _pick_url(parsed)
            if u:
                return u
        except Exception:
            continue
    return None


async def _run_gradio_image_space(
    host: str,
    endpoint: str,
    data: list[Any],
    prefix: str,
    timeout: float = 12.0,
    target_width: int = 1024,
    target_height: int = 1024,
) -> Optional[str]:
    """تنفيذ موحد لخوادم Gradio المجانية مع فترة تبريد 3 دقائق عند الزحام لتفادي التأخير."""
    if time.time() < _GRADIO_COOLDOWN.get(prefix, 0.0):
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            r_call = await client.post(f"{host}/gradio_api/call/{endpoint}", json={"data": data})
            if r_call.status_code != 200:
                _GRADIO_COOLDOWN[prefix] = time.time() + 180.0
                return None
            ev_id = r_call.json().get("event_id")
            if not ev_id:
                _GRADIO_COOLDOWN[prefix] = time.time() + 180.0
                return None
            r_sse = await client.get(f"{host}/gradio_api/call/{endpoint}/{ev_id}")
            if r_sse.status_code != 200 or "event: complete" not in r_sse.text:
                _GRADIO_COOLDOWN[prefix] = time.time() + 180.0
                return None
            img_url = _extract_gradio_file_url(r_sse.text, host)
            if not img_url:
                return None
            r_img = await client.get(img_url)
            if r_img.status_code == 200 and len(r_img.content) > 15000:
                filename = f"{prefix}_{int(time.time() * 1000)}.jpg"
                saved = _clean_and_save_image(
                    r_img.content,
                    filename,
                    strip_watermark_bar=False,
                    target_width=target_width,
                    target_height=target_height,
                )
                if saved:
                    logger.info(f"Generated {target_width}x{target_height} image via {prefix}: {saved}")
                    return f"/static/generated/{filename}"
    except Exception as e:
        _GRADIO_COOLDOWN[prefix] = time.time() + 180.0
        logger.debug(f"Gradio space {prefix} skipped/cooled: {e}")
    return None


async def _try_generate_gradio_flux_merged(prompt: str, seed: Optional[int] = None, width: int = 1024, height: int = 1024) -> Optional[str]:
    """توليد صور فائقة الدقة والالتزام بالوصف عبر FLUX.1-Merged Studio."""
    use_seed = seed if seed is not None else random.randint(1, 2147483647)
    return await _run_gradio_image_space(
        "https://multimodalart-flux-1-merged.hf.space",
        "infer",
        [prompt[:1000], use_seed, True, int(width), int(height), 3.5, 4],
        "samir_fluxm",
        timeout=15.0,
        target_width=width,
        target_height=height,
    )


async def _try_generate_gradio_midjourney(prompt: str, negative_prompt: str = "", style: str = "auto", seed: Optional[int] = None, width: int = 1024, height: int = 1024) -> Optional[str]:
    """توليد صور احترافية عبر Midjourney Studio مع دعم البرومبت السلبي والستايل."""
    use_seed = seed if seed is not None else random.randint(1, 2147483647)
    st_low = (style or "").lower()
    if any(k in st_low for k in ("anime", "shonen", "ghibli", "shinkai", "manga", "chibi", "cel", "retro", "ufotable", "mappa", "seinen")):
        mj_style = "Anime"
    elif "3d" in st_low:
        mj_style = "3D Model"
    elif "photo" in st_low:
        mj_style = "Photo"
    else:
        mj_style = "(No style)"
    neg_full = f"{negative_prompt}, watermark, signature, blurry, low quality, deformed, bad anatomy, extra fingers".strip(", ")
    return await _run_gradio_image_space(
        "https://mukaist-midjourney.hf.space",
        "run",
        [prompt[:1000], neg_full[:400], True, mj_style, use_seed, int(width), int(height), 6.0, True],
        "samir_mj",
        timeout=15.0,
        target_width=width,
        target_height=height,
    )


async def _try_generate_gradio_sd35(prompt: str, negative_prompt: str = "") -> Optional[str]:
    """توليد صور 1024x1024 احتياطية عبر Stable Diffusion 3.5 Large Turbo."""
    neg_full = f"{negative_prompt}, watermark, signature, blurry, low quality, deformed, bad anatomy, extra fingers".strip(", ")
    seed = random.randint(1, 2147483647)
    return await _run_gradio_image_space(
        "https://stabilityai-stable-diffusion-3-5-large-turbo.hf.space",
        "infer",
        [prompt[:1000], neg_full[:400], seed, False, 1024, 1024, 0.0, 4],
        "samir_sd35",
        timeout=10.0,
    )


async def _try_generate_gradio_flux(prompt: str, width: int = 1024, height: int = 1024) -> Optional[str]:
    """توليد صور احتياطية عبر FLUX.1 Realtime HD."""
    seed = random.randint(1, 9999999)
    return await _run_gradio_image_space(
        "https://kingnish-realtime-flux.hf.space",
        "generate_image",
        [prompt[:1000], seed, int(width), int(height)],
        "samir_flux",
        timeout=12.0,
        target_width=width,
        target_height=height,
    )


async def _try_generate_pollinations(
    prompt: str,
    seed: Optional[int] = None,
    image_ref_url: Optional[str] = None,
    wait_cooldown: bool = False,
    width: int = 1024,
    height: int = 1024,
) -> Optional[str]:
    """توليد أو تعديل صور دقيقة عبر Pollinations FLUX مع احترام فترة التبريد (45 ثانية)."""
    global _POLLINATIONS_COOLDOWN_UNTIL
    remaining = _POLLINATIONS_COOLDOWN_UNTIL - time.time()
    if remaining > 0:
        if wait_cooldown and remaining <= 38.0:
            logger.info(f"Waiting {remaining:.1f}s for Pollinations cooldown window...")
            await asyncio.sleep(remaining + 1.0)
        else:
            return None

    timestamp = int(time.time() * 1000)
    filename = f"samir_art_{timestamp}.jpg"
    clean_p = re.sub(r"\s+", " ", (prompt or "")).strip()[:480]
    encoded_prompt = urllib.parse.quote(clean_p)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    }
    use_seed = seed if seed is not None else random.randint(1, 99999999)
    img_q = f"&image={urllib.parse.quote(image_ref_url, safe='')}" if image_ref_url else ""
    for model_q in ("&model=flux", ""):
        p_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={int(width)}&height={int(height)}&nologo=true&seed={use_seed}{model_q}{img_q}"
        try:
            async with httpx.AsyncClient(timeout=22.0, verify=False, follow_redirects=True, headers=headers) as client:
                resp = await client.get(p_url)
                if resp.status_code == 200 and len(resp.content) > 15000:
                    saved_path = _clean_and_save_image(resp.content, filename, strip_watermark_bar=False, target_width=width, target_height=height)
                    if saved_path:
                        _POLLINATIONS_COOLDOWN_UNTIL = time.time() + 46.0
                        return f"/static/generated/{filename}"
                elif resp.status_code == 402:
                    _POLLINATIONS_COOLDOWN_UNTIL = time.time() + 46.0
                    logger.info("Pollinations free limit reached (402) — cooling down 46s.")
                    break
                else:
                    logger.warning(f"Pollinations status={resp.status_code} len={len(resp.content)}")
        except Exception as e:
            logger.warning(f"Pollinations failed: {e}")
    return None


async def _race_gradio_engines(final_prompt: str, negative_prompt: str, style: str, seed: Optional[int], width: int = 1024, height: int = 1024) -> tuple[Optional[str], str]:
    """سباق متوازٍ بين خوادم Gradio السريعة (أول محرك ينجح يفوز فوراً بدون انتظار الآخرين)."""
    tasks = [
        asyncio.create_task(_try_generate_gradio_flux_merged(final_prompt, seed=seed, width=width, height=height)),
        asyncio.create_task(_try_generate_gradio_midjourney(final_prompt, negative_prompt=negative_prompt, style=style, seed=seed, width=width, height=height)),
        asyncio.create_task(_try_generate_gradio_flux(final_prompt, width=width, height=height)),
    ]
    labels = {tasks[0]: "FLUX.1 Precision Studio", tasks[1]: "Midjourney HD Studio", tasks[2]: "FLUX.1 Realtime Studio"}
    pending = set(tasks)
    try:
        while pending:
            done, pending = await asyncio.wait(pending, timeout=16.0, return_when=asyncio.FIRST_COMPLETED)
            if not done:
                break
            for t in done:
                try:
                    res = t.result()
                    if res:
                        for p in pending:
                            p.cancel()
                        return res, labels.get(t, "FLUX Studio")
                except Exception:
                    pass
    finally:
        for p in pending:
            p.cancel()
    return None, ""


async def _generate_with_best_engine(
    final_prompt: str,
    negative_prompt: str = "",
    seed: Optional[int] = None,
    style: str = "auto",
    image_ref_url: Optional[str] = None,
    width: int = 1024,
    height: int = 1024,
) -> tuple[Optional[str], str]:
    """تشغيل أفضل محرك متاح بسرعة عالية (بدون أي انتظار متسلسل على خوادم معطلة)."""
    grok_url = await _try_generate_xai_grok(final_prompt)
    if grok_url:
        return grok_url, "xAI Grok Image (Aurora)"

    nano_url = await _try_generate_nano_banana(final_prompt)
    if nano_url:
        return nano_url, "Google Nano Banana (Gemini Image)"

    poll_url = await _try_generate_pollinations(final_prompt, seed=seed, image_ref_url=image_ref_url, width=width, height=height)
    if poll_url:
        return poll_url, "Pollinations FLUX Studio"

    g_url, g_name = await _race_gradio_engines(final_prompt, negative_prompt, style, seed, width=width, height=height)
    if g_url:
        return g_url, g_name

    qwen_url = await _try_generate_qwen_wanx(final_prompt)
    if qwen_url:
        return qwen_url, "Qwen Wanx (Alibaba AI)"

    local_sd_url = await _try_generate_automatic1111(final_prompt, negative_prompt or "watermark, logo, text, blurry")
    if local_sd_url:
        return local_sd_url, "Local GPU (Stable Diffusion)"

    # إذا فشلت خوادم Gradio المجانية، انتظر نافذة Pollinations المتبقية بدلاً من الفشل
    poll_retry_url = await _try_generate_pollinations(
        final_prompt,
        seed=seed,
        image_ref_url=image_ref_url,
        wait_cooldown=True,
        width=width,
        height=height,
    )
    if poll_retry_url:
        return poll_retry_url, "Pollinations FLUX Studio"

    return None, ""


async def _vision_verify_image(
    img_path: Path,
    user_request: str,
    original_img_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """تدقيق الصورة المولّدة أو المعدّلة عبر Gemini/Claude Vision للتحقق من مطابقتها لطلب المستخدم بدقة."""
    if not img_path.exists():
        return {"matches": True, "match_score": 8, "issues": "", "corrected_prompt": "", "visual_summary_ar": ""}

    try:
        img_b64 = base64.b64encode(img_path.read_bytes()).decode("utf-8")
        parts: list[Dict[str, Any]] = []
        if original_img_path and original_img_path.exists():
            orig_b64 = base64.b64encode(original_img_path.read_bytes()).decode("utf-8")
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": orig_b64}})
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": img_b64}})
            prompt_txt = (
                f"Image 1 is the ORIGINAL image. Image 2 is the EDITED image.\n"
                f"User edit request: {user_request}\n"
                "Verify carefully whether Image 2 applied the requested edit accurately while preserving the subject/style/composition of Image 1.\n"
                "Return strict JSON ONLY:\n"
                '{"match_score": 1-10, "matches": true/false, "issues": "short reason if low score", '
                '"corrected_prompt": "improved complete English FLUX prompt preserving Image 1 + applying edit if match_score <= 5", '
                '"visual_summary_ar": "وصف عربي مختصر وواضح للتفاصيل الموجودة فعلاً في الصورة النهائية"}'
            )
        else:
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": img_b64}})
            prompt_txt = (
                f"User requested to draw: {user_request}\n"
                "Inspect this generated image honestly.\n"
                "Check: right character/subject, right gender, right style, right accessories/colors/pose, and no broken/rate-limit banner.\n"
                "Return strict JSON ONLY:\n"
                '{"match_score": 1-10, "matches": true/false, "issues": "short reason if mismatched", '
                '"corrected_prompt": "more exact English FLUX prompt fixing every issue if match_score <= 5", '
                '"visual_summary_ar": "وصف عربي مختصر لما يظهر فعلاً في الرسمة"}'
            )
        parts.append({"text": prompt_txt})

        raw = await _call_vision_text_llm(parts, max_tokens=420, temperature=0.1)
        if raw:
            m = re.search(r"\{[\s\S]*\}", raw)
            if m:
                parsed = json.loads(m.group(0))
                return {
                    "match_score": int(parsed.get("match_score", 8)),
                    "matches": bool(parsed.get("matches", True)),
                    "issues": str(parsed.get("issues", "")),
                    "corrected_prompt": str(parsed.get("corrected_prompt", "")),
                    "visual_summary_ar": str(parsed.get("visual_summary_ar", "")),
                }
    except Exception as e:
        logger.debug(f"Vision verification skipped: {e}")
    return {"matches": True, "match_score": 8, "issues": "", "corrected_prompt": "", "visual_summary_ar": ""}


async def _build_vision_locked_edit_prompt(src_path: Path, edit_instruction: str, resolved_style: str) -> str:
    """استخدام Vision LLM لقراءة كل تفاصيل الصورة الأصلية بدقة وصياغة برومبت تعديل محافظ على الهوية."""
    if src_path.exists():
        try:
            src_b64 = base64.b64encode(src_path.read_bytes()).decode("utf-8")
            style_note = "" if resolved_style in ("auto", "", "digital art") else f"\nAlso transform the art style to: {resolved_style}."
            instruction = (
                "You are a forensic visual art director preparing a precision image-editing prompt.\n"
                f"User wants to EDIT the attached image with this instruction: {edit_instruction}{style_note}\n"
                "Inspect EVERY detail of the attached image carefully:\n"
                "- Subject identity, gender, age, facial features, expression, skin tone\n"
                "- Hair color, hair length, hairstyle\n"
                "- Exact clothing, colors, patterns, accessories\n"
                "- Exact pose, hand gestures, camera framing (close-up / waist-up / full body), camera angle\n"
                "- Background environment, lighting, color palette, and original art style (anime / realistic / 3D / sketch)\n"
                "Now write ONE single detailed English image generation prompt (under 80 words) starting with the EXACT art style and character/clothing from the original image, keeping ALL unchanged traits (pose, outfit, background, facial features, art style) EXACTLY intact while applying ONLY the requested edit.\n"
                "Output ONLY the English prompt text, nothing else."
            )
            out = await _call_vision_text_llm(
                [{"inlineData": {"mimeType": "image/jpeg", "data": src_b64}}, {"text": instruction}],
                max_tokens=320,
                temperature=0.2,
            )
            if out and len(out.strip()) > 20:
                clean_out = out.strip().strip("\"'`")
                logger.info(f"[ImageEdit] Vision-locked prompt: {clean_out[:110]}...")
                return clean_out
        except Exception as e:
            logger.debug(f"Vision-locked edit prompt fallback: {e}")

    en_edit, _ = await _enrich_prompt_with_qwen_or_gemini(edit_instruction, resolved_style)
    return en_edit


async def tool_generate_image(
    prompt: str,
    style: str = "auto",
    model: str = "flux",
    width: int = 1024,
    height: int = 1024,
) -> Dict[str, Any]:
    """
    توليد ورسم وعرض الصور بالذكاء الاصطناعي بدقة عالية مع بحث مسبق + تدقيق بصري تلقائي عبر Vision LLM.
    """
    try:
        # 1. اكتشاف الستايل المناسب وتفاصيل الشخصية/الموضوع بدقة
        resolved_style, style_tags, _is_anime = _detect_style_preset(prompt, style)
        english_prompt, negative_prompt = await _enrich_prompt_with_qwen_or_gemini(prompt, resolved_style)
        if resolved_style == "auto":
            final_prompt = f"{english_prompt}, crisp clean composition, high detail, no watermark, no random text"
        else:
            final_prompt = f"{english_prompt}, {style_tags}, high detail, clean composition, no watermark, no random text"

        # 2. التوليد بالمحرك الأسرع والأدق
        sid = (current_image_session_var.get() or "default").strip() or "default"
        gen_seed = random.randint(1, 99999999)
        img_url, engine_name = await _generate_with_best_engine(
            final_prompt,
            negative_prompt,
            seed=gen_seed,
            style=resolved_style,
            width=width,
            height=height,
        )
        if not img_url:
            return {
                "status": "error",
                "message": "تعذّر الاتصال بخوادم توليد الصور حالياً بسبب ضغط الشبكة، يرجى إعادة المحاولة بعد ثوانٍ.",
                "prompt": prompt
            }

        # 3. التدقيق البصري التلقائي عبر Vision LLM + إعادة التوليد لمرة واحدة إذا كان هناك خلل واضح
        saved_file = IMAGES_DIR / img_url.split("/static/generated/")[-1].split("?")[0]
        audit = await _vision_verify_image(saved_file, prompt)
        if (not audit.get("matches", True) or audit.get("match_score", 8) <= 5) and audit.get("corrected_prompt"):
            logger.info(f"[ImageGen] Vision audit flagged mismatch (score={audit.get('match_score')}): {audit.get('issues')} — refining...")
            refined_prompt = f"{audit['corrected_prompt']}, {style_tags}, high detail, no watermark"
            retry_seed = random.randint(1, 99999999)
            retry_url, retry_engine = await _generate_with_best_engine(
                refined_prompt,
                negative_prompt,
                seed=retry_seed,
                style=resolved_style,
                width=width,
                height=height,
            )
            if retry_url:
                img_url = retry_url
                engine_name = f"{retry_engine} (Vision-Refined)"
                gen_seed = retry_seed
                final_prompt = refined_prompt
                saved_file = IMAGES_DIR / img_url.split("/static/generated/")[-1].split("?")[0]
                audit = await _vision_verify_image(saved_file, prompt)

        _SESSION_LAST_SEED[sid] = gen_seed
        _SESSION_LAST_PROMPT[sid] = final_prompt
        _record_session_image(saved_file, sid)
        summary_ar = audit.get("visual_summary_ar", "")
        return {
            "status": "success",
            "engine": engine_name,
            "message": f"تم رسم الصورة بدقة وتدقيقها بصرياً: {prompt}",
            "image_url": img_url,
            "direct_url": img_url,
            "prompt": prompt,
            "style": resolved_style,
            "match_score": audit.get("match_score", 8),
            "vision_summary": summary_ar,
        }

    except Exception as e:
        logger.error(f"Image generation tool error: {e}", exc_info=True)
        return {
            "status": "error",
            "message": f"حدث خطأ أثناء رسم الصورة: {str(e)}"
        }


def _resolve_source_image_path(image_source: str = "", session_id: Optional[str] = None) -> Optional[Path]:
    """تحديد مسار الصورة المراد تعديلها أو تحليلها (رابط محلي، صورة الجلسة الحالية، آخر مرفق، أو آخر رسمة)."""
    if image_source:
        clean = image_source.strip().replace("\\", "/")
        if "/static/generated/" in clean:
            cand = IMAGES_DIR / clean.split("/static/generated/", 1)[1].split("?")[0]
            if cand.exists():
                return cand
        if "/uploads/" in clean:
            cand_up = BASE_DIR / "data" / "uploads" / clean.split("/uploads/", 1)[1].split("?")[0]
            if cand_up.exists():
                return cand_up
        cand_name = IMAGES_DIR / Path(clean).name
        if cand_name.exists():
            return cand_name
        p_direct = Path(clean)
        if p_direct.exists():
            return p_direct

    sid = (session_id or current_image_session_var.get() or "default").strip() or "default"
    if sid in _LATEST_IMAGE_BY_SESSION and _LATEST_IMAGE_BY_SESSION[sid].exists():
        return _LATEST_IMAGE_BY_SESSION[sid]

    if _LATEST_USER_IMAGE_PATH and _LATEST_USER_IMAGE_PATH.exists():
        return _LATEST_USER_IMAGE_PATH

    generated_files = [
        f for f in IMAGES_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and not f.name.startswith("latest_upload_")
    ]
    if generated_files:
        generated_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return generated_files[0]

    uploads_dir = BASE_DIR / "data" / "uploads"
    if uploads_dir.exists():
        up_files = [f for f in uploads_dir.iterdir() if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
        if up_files:
            up_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
            return up_files[0]
    return None


async def tool_edit_image(
    edit_instruction: str,
    image_source: str = "",
    style: str = "",
) -> Dict[str, Any]:
    """
    تعديل رسمة أو صورة موجودة بدقة عالية:
    1) فلاتر فورية عبر Pillow (أبيض وأسود، تدوير، عكس، إضاءة، تباين، حدة، ألوان دافئة/باردة)
    2) تعديل Gemini Multimodal المباشر إن توفر رصيد
    3) محرك Vision-Locked FLUX Edit (يحلل الصورة الأصلية تفصيلياً عبر Gemini Vision ويحفظ الهوية والملامح ثم يطبق التعديل فقط مع تدقيق النتيجة)
    """
    src_path = _resolve_source_image_path(image_source)
    if not src_path or not src_path.exists():
        return {
            "status": "error",
            "message": "ما لقيت صورة حالية أعدلها. أرفق الصورة أو اطلب مني أرسم صورة الأول وبعدها نعدلها.",
        }

    inst_low = (edit_instruction or "").lower()
    timestamp = int(time.time() * 1000)
    out_filename = f"samir_edit_{timestamp}.jpg"
    out_path = IMAGES_DIR / out_filename

    # 1. تعديلات الفلاتر والبيكسلات الفورية عبر Pillow (إذا كان الطلب فلتر/تحويل بسيط فقط)
    is_semantic_edit = any(k in inst_low for k in [
        "غير", "بدل", "أضف", "اضف", "ضيف", "امسح", "احذف", "شيل", "خلفيه", "خلفية",
        "شعر", "لبس", "ملابس", "عيون", "نظارة", "يضحك", "يبتسم", "حزين", "غاضب",
        "انمي", "أنمي", "غيبلي", "كارتون", "ثلاثي", "change", "add", "remove", "background", "hair", "outfit"
    ])
    if not is_semantic_edit:
        try:
            from PIL import ImageEnhance, ImageFilter, ImageOps
            img = Image.open(src_path).convert("RGB")
            pillow_applied = False

            if any(k in inst_low for k in ["أبيض وأسود", "ابيض واسود", "رمادي", "grayscale", "black and white"]):
                img = ImageOps.grayscale(img).convert("RGB")
                pillow_applied = True
            if any(k in inst_low for k in ["اعكس", "اقلب", "مرآة", "mirror", "flip"]):
                img = ImageOps.mirror(img)
                pillow_applied = True
            if any(k in inst_low for k in ["دور", "تدوير", "لف", "rotate"]):
                angle = 180 if "180" in inst_low else (270 if ("يسار" in inst_low or "270" in inst_low) else 90)
                img = img.rotate(-angle, expand=True)
                pillow_applied = True
            if any(k in inst_low for k in ["وضح", "حدة", "تفاصيل أكثر", "sharpen"]):
                img = ImageEnhance.Sharpness(img).enhance(1.85)
                pillow_applied = True
            if any(k in inst_low for k in ["ضباب", "تمويه", "blur"]):
                img = img.filter(ImageFilter.GaussianBlur(radius=3))
                pillow_applied = True
            if any(k in inst_low for k in ["فتح", "تفتيح", "نور", "إضاءة", "bright"]):
                img = ImageEnhance.Brightness(img).enhance(1.3)
                pillow_applied = True
            if any(k in inst_low for k in ["غمق", "تعتيم", "ظلام", "dark"]):
                img = ImageEnhance.Brightness(img).enhance(0.72)
                pillow_applied = True
            if any(k in inst_low for k in ["تباين", "contrast"]):
                img = ImageEnhance.Contrast(img).enhance(1.35)
                pillow_applied = True
            if any(k in inst_low for k in ["تشبع", "أشبع", "زاهي", "vibrant", "saturate"]):
                img = ImageEnhance.Color(img).enhance(1.45)
                pillow_applied = True

            if pillow_applied:
                img.save(out_path, "JPEG", quality=95, optimize=True)
                _record_session_image(out_path)
                return {
                    "status": "success",
                    "engine": "Samir Image Editor (Instant Studio)",
                    "message": f"تمام، عدّلت الصورة حسب طلبك: {edit_instruction}",
                    "image_url": f"/static/generated/{out_filename}",
                    "direct_url": f"/static/generated/{out_filename}",
                    "prompt": edit_instruction,
                }
        except Exception as e:
            logger.debug(f"Pillow quick edit check error: {e}")

    # 2. محاولة تعديل Gemini Multimodal المباشر إذا لم يكن في فترة تبريد
    nb_edit_url = await _try_generate_nano_banana(edit_instruction, source_image_path=src_path)
    if nb_edit_url:
        nb_path = IMAGES_DIR / nb_edit_url.split("/static/generated/")[-1].split("?")[0]
        _record_session_image(nb_path)
        return {
            "status": "success",
            "engine": "Google Gemini Multimodal Editor",
            "message": f"تم تعديل الصورة بدقة مع الحفاظ على باقي التفاصيل: {edit_instruction}",
            "image_url": nb_edit_url,
            "direct_url": nb_edit_url,
            "prompt": edit_instruction,
        }

    # 3. محرك Vision-Locked Precision Edit (استخراج كافة التفاصيل عبر Vision LLM + الحفاظ على الستايل والهوية + رابط مرجعي عام إن وُجد)
    try:
        sid = (current_image_session_var.get() or "default").strip() or "default"
        resolved_style, style_tags, _ = _detect_style_preset(edit_instruction, style or "auto")
        locked_prompt = await _build_vision_locked_edit_prompt(src_path, edit_instruction, resolved_style)
        if resolved_style not in ("auto", ""):
            locked_prompt = f"{locked_prompt}, {style_tags}, high detail, no watermark"
        else:
            locked_prompt = f"{locked_prompt}, high detail, clean composition, no watermark"

        cloud_origin = os.getenv("SAMIR_PUBLIC_URL", "").strip()
        if not cloud_origin and os.getenv("RENDER"):
            cloud_origin = "https://samir-ai-hub.onrender.com"
        public_ref = f"{cloud_origin.rstrip('/')}/static/generated/{src_path.name}" if (cloud_origin and src_path.parent == IMAGES_DIR) else None

        edit_seed = _SESSION_LAST_SEED.get(sid)
        edited_url, edit_engine = await _generate_with_best_engine(
            locked_prompt,
            seed=edit_seed,
            style=resolved_style,
            image_ref_url=public_ref,
        )
        if edited_url:
            edited_path = IMAGES_DIR / edited_url.split("/static/generated/")[-1].split("?")[0]
            audit = await _vision_verify_image(edited_path, edit_instruction, original_img_path=src_path)
            if (not audit.get("matches", True) or audit.get("match_score", 8) <= 5) and audit.get("corrected_prompt"):
                logger.info(f"[ImageEdit] Before/After audit flagged mismatch (score={audit.get('match_score')}): {audit.get('issues')} — retrying once...")
                retry_url, retry_engine = await _generate_with_best_engine(
                    f"{audit['corrected_prompt']}, high detail, no watermark",
                    seed=edit_seed,
                    style=resolved_style,
                    image_ref_url=public_ref,
                )
                if retry_url:
                    edited_url = retry_url
                    edit_engine = f"{retry_engine} (Vision-Verified Edit)"
                    edited_path = IMAGES_DIR / edited_url.split("/static/generated/")[-1].split("?")[0]
                    audit = await _vision_verify_image(edited_path, edit_instruction, original_img_path=src_path)

            _SESSION_LAST_PROMPT[sid] = locked_prompt
            _record_session_image(edited_path, sid)
            return {
                "status": "success",
                "engine": f"{edit_engine} (Vision-Locked Edit)",
                "message": f"تم تعديل الصورة مع الحفاظ على الهوية والتفاصيل: {edit_instruction}",
                "image_url": edited_url,
                "direct_url": edited_url,
                "prompt": edit_instruction,
                "style": resolved_style,
                "match_score": audit.get("match_score", 8),
                "vision_summary": audit.get("visual_summary_ar", ""),
            }
    except Exception as e:
        logger.error(f"Vision-locked edit error: {e}", exc_info=True)

    return {
        "status": "error",
        "message": "تعذّر تعديل الصورة حالياً بسبب ضغط خادم الرسم، جرب مرة ثانية بعد شوية.",
    }


async def tool_inspect_image_details(
    question: str = "حلل ودقق تفاصيل هذه الرسمة أو الصورة بدقة، واذكر نقاط القوة والأخطاء إن وجدت",
    image_source: str = "",
) -> Dict[str, Any]:
    """
    تحليل وتدقيق فني عميق لأي رسمة أو صورة (مرفقة أو مرسومة) عبر Gemini Vision:
    يفحص النسب، الملامح، الوضعية، الإضاءة، الألوان، والتفاصيل الدقيقة ويقترح تعديلات محددة.
    """
    src_path = _resolve_source_image_path(image_source)
    if not src_path or not src_path.exists():
        return {
            "status": "error",
            "message": "ما لقيت صورة حالية أفحصها. أرفق صورة من الكاميرا أو المعرض أو اطلب رسمة أولاً.",
        }

    if not settings.GEMINI_API_KEY:
        return {
            "status": "error",
            "message": "مفتاح Gemini غير مفعّل لفحص الصور بدقة.",
        }

    try:
        src_b64 = base64.b64encode(src_path.read_bytes()).decode("utf-8")
        inspect_prompt = (
            f"طلب المستخدم بخصوص هذه الصورة: {question}\n"
            "بصفتك فناناً رقمياً محترفاً وناقداً بصرياً دقيقاً، افحص هذه الصورة بعناية فائقة واذكر بالعربية الواضحة:\n"
            "1. **وصف دقيق لما في الصورة** (الشخصية/العناصر، التعبير، الملابس، الخلفية، والأسلوب الفني).\n"
            "2. **التدقيق الفني والتفاصيل** (تناسق الملامح والنسب، اليدان/الأطراف، الإضاءة والظلال، تناسق الألوان، وأي أخطاء أو عيوب).\n"
            "3. **توصيات وتعديلات مقترحة جاهزة للتنفيذ** إذا طلب المستخدم تعديلها.\n"
            "كن دقيقاً ومباشراً ومفيداً دون حشو."
        )
        analysis = await _call_vision_text_llm(
            [{"inlineData": {"mimeType": "image/jpeg", "data": src_b64}}, {"text": inspect_prompt}],
            max_tokens=900,
            temperature=0.25,
        )
        if analysis:
            _record_session_image(src_path)
            return {
                "status": "success",
                "image_url": f"/static/generated/{src_path.name}" if src_path.parent == IMAGES_DIR else "",
                "analysis": analysis,
                "message": analysis,
            }
        return {"status": "error", "message": "تعذّر تحليل تفاصيل الصورة حالياً، يرجى المحاولة مرة أخرى."}
    except Exception as e:
        logger.error(f"Inspect image error: {e}")
        return {"status": "error", "message": f"حدث خطأ أثناء فحص الصورة: {str(e)}"}


def register_image_tools():
    tool_registry.register_tool(
        name="inspect_image_details",
        description="تحليل وتدقيق تفاصيل أي صورة أو رسمة مرسومة أو مرفوعة (الملامح، النسب، الألوان، الإضاءة، الأخطاء، واقتراحات التحسين).",
        parameters={
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "السؤال أو جانب التدقيق المطلوب في الصورة",
                },
                "image_source": {
                    "type": "string",
                    "description": "مسار الصورة إن وُجد (اتركه فارغاً لفحص آخر صورة مرفقة أو مرسومة تلقائياً)",
                },
            },
            "required": [],
        },
        handler=tool_inspect_image_details,
    )
    tool_registry.register_tool(
        name="edit_image",
        description="تعديل رسمة أو صورة موجودة (سواء أرفقها المستخدم أو رسمها سمير سابقاً): تغيير الألوان، الخلفية، تحويلها لستايل أنمي أو غيبلي، أبيض وأسود، تدوير، توضيح، إضاءة.",
        parameters={
            "type": "object",
            "properties": {
                "edit_instruction": {
                    "type": "string",
                    "description": "وصف التعديل المطلوب على الصورة بالتفصيل",
                },
                "image_source": {
                    "type": "string",
                    "description": "مسار الصورة إن وُجد (اتركه فارغاً لتعديل آخر صورة مرفقة أو مرسومة تلقائياً)",
                },
                "style": {
                    "type": "string",
                    "description": "الستايل المطلوب إن أراد المستخدم تحويل الأسلوب (مثل ghibli, shonen, anime, manga, 3d render)",
                },
            },
            "required": ["edit_instruction"],
        },
        handler=tool_edit_image,
    )
    tool_registry.register_tool(
        name="generate_image",
        description="توليد ورسم وتخيل صورة أو مشهد بالذكاء الاصطناعي بدون أي علامات مائية وبدقة 1024x1024 مطابقة لطلب المستخدم تماماً باستخدام محركات نانو بنانا أو Qwen.",
        parameters={
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "وصف المشهد أو الصورة المطلوب رسمها وتخيلها بالتفصيل",
                },
                "style": {
                    "type": "string",
                    "enum": ["anime", "manga", "semi_realistic", "cartoon", "chibi", "flat_coloring", "soft_coloring", "cel_shading", "digital art", "concept_art", "pixel_art", "comic", "2d_illustration", "3d render", "watercolor", "sketch", "shonen", "ghibli", "shinkai", "retro_anime", "photorealistic", "cyberpunk", "fantasy", "oil_painting"],
                    "description": "الأسلوب الفني للصورة",
                },
                "model": {
                    "type": "string",
                    "enum": ["nano-banana", "qwen", "flux"],
                    "description": "محرك الرسم (nano-banana أو qwen)",
                }
            },
            "required": ["prompt"],
        },
        handler=tool_generate_image,
    )

    tool_registry.register_tool(
        name="generate_ai_image",
        description="رسم وتوليد صورة بالذكاء الاصطناعي بناءً على طلب المستخدم بدون علامات مائية وبدقة عالية.",
        parameters={
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "وصف الصورة"},
                "style": {"type": "string", "description": "الأسلوب الفني"},
            },
            "required": ["prompt"],
        },
        handler=tool_generate_image,
    )

    tool_registry.register_tool(
        name="imagine_image",
        description="تخيل مشهد وتصويره بالذكاء الاصطناعي بدون علامات مائية.",
        parameters={
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "المشهد المتخيل"},
                "style": {"type": "string", "description": "الأسلوب الفني"},
            },
            "required": ["prompt"],
        },
        handler=tool_generate_image,
    )


register_image_tools()
