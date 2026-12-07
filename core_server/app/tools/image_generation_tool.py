import os
import re
import time
import base64
import random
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


def set_latest_user_image_bytes(img_bytes: bytes) -> Optional[Path]:
    """حفظ آخر صورة أرفقها المستخدم مؤقتاً لتسهيل تعديلها بأمر تعديل الصور."""
    global _LATEST_USER_IMAGE_PATH
    try:
        out = IMAGES_DIR / "latest_user_upload.jpg"
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        im.save(out, "JPEG", quality=92)
        _LATEST_USER_IMAGE_PATH = out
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


def _detect_style_preset(prompt: str, requested_style: str = "photorealistic") -> tuple[str, str, bool]:
    """اكتشاف الأسلوب الفني أو ستايل الأنمي من النص والاختيار وإرجاع (اسم_الستايل، وسم_الوصف، هل_هو_انمي)."""
    combined = f"{requested_style or ''} {prompt or ''}".lower()
    priority_order = [
        "shonen", "ghibli", "shinkai", "retro_anime", "chibi", "manga",
        "cel_shading", "flat_coloring", "soft_coloring", "semi_realistic",
        "cartoon", "comic", "concept_art", "2d_illustration", "sketch",
        "pixel_art", "watercolor", "oil_painting", "3d render", "cyberpunk",
        "anime", "fantasy", "digital art", "photorealistic"
    ]
    for key in priority_order:
        preset = STYLE_PRESETS[key]
        if requested_style and requested_style.lower().strip() == key:
            return key, preset["tags"], bool(preset["is_anime"])
        if any(kw in combined for kw in preset["keywords"]):
            return key, preset["tags"], bool(preset["is_anime"])
    fallback = STYLE_PRESETS.get(requested_style or "digital art", STYLE_PRESETS["digital art"])
    return requested_style or "digital art", fallback["tags"], bool(fallback["is_anime"])


def _clean_and_save_image(image_bytes: bytes, filename: str, strip_watermark_bar: bool = False) -> Optional[Path]:
    """
    معالجة الصورة وحفظها بدقة 1024x1024، مع قص الشريط السفلي فقط للمحركات التي تضيف شعاراً (مثل Pollinations)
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

        final_img = img.convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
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


async def _build_english_search_query(arabic_prompt: str) -> str:
    """تحويل طلب الرسم العربي إلى استعلام بحث إنجليزي دقيق عن الشكل البصري للشخصية أو الموضوع."""
    if settings.GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            req_text = (
                f"User wants to draw: {arabic_prompt}\n"
                "Write the exact English name or short 2-5 word search query for this subject/character (e.g. 'Yuji Itadori Jujutsu Kaisen'). "
                "Output ONLY the query."
            )
            payload = {
                "contents": [{"role": "user", "parts": [{"text": req_text}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 120, "thinkingConfig": {"thinkingBudget": 0}}
            }
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.post(url, json=payload)
                if r.status_code == 200:
                    parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    q = "".join(pt.get("text", "") for pt in parts if "text" in pt).strip().strip("\"'`")
                    if q:
                        return q
        except Exception:
            pass
    return f"{arabic_prompt} character appearance"


async def _research_visual_subject(arabic_prompt: str) -> str:
    """
    البحث السريع عن الشكل البصري الدقيق للموضوع المطلوب رسمه (الجنس، الألوان، الملامح، الملابس، التصميم)
    عبر Wikipedia API + محرك البحث الهجين قبل توليد الرسمة.
    """
    import asyncio
    search_query = await _build_english_search_query(arabic_prompt)
    logger.info(f"[ImageGen] Researching visual details with query: '{search_query}'")

    # 1. بحث فوري عبر Wikipedia API (سريع جداً ومجاني بدون قيود)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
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
                            return extract[:800]
    except Exception as e:
        logger.debug(f"Wikipedia visual lookup skipped: {e}")

    # 2. بحث احتياطي عبر محرك البحث الهجين
    try:
        from app.tools.web_search_tool import tool_web_search
        res = await asyncio.wait_for(
            tool_web_search(f"{search_query} appearance gender hair outfit", max_results=3),
            timeout=7.0,
        )
        if res and res.get("found") and res.get("summary"):
            return res["summary"][:750]
    except Exception as e:
        logger.debug(f"Visual research skipped/timed out: {e}")
    return ""


async def _enrich_prompt_with_qwen_or_gemini(arabic_prompt: str, style: str) -> tuple[str, str]:
    """
    البحث عن تفاصيل الرسمة أولاً ثم استخدام Gemini/Groq لصياغة برومبت إيجابي دقيق وبرومبت سلبي يمنع الأخطاء (مثل عكس الجنس).
    """
    research_context = await _research_visual_subject(arabic_prompt)
    research_note = f"\nResearched visual details:\n{research_context}\n" if research_context else ""

    prompt_instruction = (
        f"User wants an image of: {arabic_prompt}\n"
        f"Requested Style: {style}\n"
        f"{research_note}"
        "Based on the user's request and the researched details, write an accurate English image-generation prompt.\n"
        "CRITICAL RULES:\n"
        "1. Explicitly state gender/subject tags first if it's a character/person (e.g., '1boy, male teenager' or '1girl, female').\n"
        "2. Describe exact hair color & style, eye color, exact outfit/colors, pose, and art style (e.g., anime style / photorealistic).\n"
        "3. On a second line starting with 'NEG:', list what MUST NOT appear (for a male character include: 'girl, female, woman, long hair, dress'; for female include: 'boy, male, man, beard').\n"
        "Output format:\n"
        "POS: <detailed positive prompt, no watermark, no text, no logo>\n"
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

    if settings.GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            payload = {
                "contents": [{"role": "user", "parts": [{"text": prompt_instruction}]}],
                "generationConfig": {"temperature": 0.3, "maxOutputTokens": 600, "thinkingConfig": {"thinkingBudget": 0}}
            }
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.post(url, json=payload)
                if r.status_code == 200:
                    cand = r.json().get("candidates", [])
                    if cand:
                        parts = cand[0].get("content", {}).get("parts", [])
                        res = "".join(pt.get("text", "") for pt in parts if "text" in pt).strip()
                        if res and len(res) > 10:
                            pos, neg = _parse_pos_neg(res)
                            logger.info(f"Research+Gemini enhanced prompt: {pos[:95]}... | NEG: {neg[:50]}")
                            return pos, neg
        except Exception as e:
            logger.debug(f"Gemini prompt enrichment skipped: {e}")

    if settings.GROQ_API_KEY:
        try:
            from groq import AsyncGroq
            groq_client = AsyncGroq(api_key=settings.GROQ_API_KEY, max_retries=0)
            resp = await groq_client.chat.completions.create(
                model=settings.GROQ_CHAT_MODEL or "openai/gpt-oss-120b",
                messages=[{"role": "user", "content": prompt_instruction}],
                temperature=0.3,
                max_tokens=600,
            )
            result = (resp.choices[0].message.content or "").strip()
            if result and len(result) > 10:
                pos, neg = _parse_pos_neg(result)
                logger.info(f"Research+Groq enhanced prompt: {pos[:95]}...")
                return pos, neg
        except Exception as e:
            logger.debug(f"Groq prompt enrichment skipped: {e}")

    return arabic_prompt, ""


async def _try_generate_nano_banana(prompt: str) -> Optional[str]:
    """
    توليد الصورة عبر نموذج Google Nano Banana (gemini-2.5-flash-image)
    """
    if not settings.GEMINI_API_KEY:
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        resp = client.models.generate_content(
            model="gemini-2.5-flash-image",
            contents=f"Generate image: {prompt}. High resolution, masterpiece, no watermark, clean composition.",
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"]
            )
        )
        if resp.candidates and resp.candidates[0].content and resp.candidates[0].content.parts:
            for p in resp.candidates[0].content.parts:
                if p.inline_data and p.inline_data.data:
                    raw_data = p.inline_data.data
                    img_bytes = raw_data if isinstance(raw_data, bytes) else base64.b64decode(raw_data)
                    timestamp = int(time.time() * 1000)
                    filename = f"samir_nanobanana_{timestamp}.jpg"
                    saved_path = _clean_and_save_image(img_bytes, filename)
                    if saved_path:
                        logger.info(f"Successfully generated image with Nano Banana: {saved_path}")
                        return f"/static/generated/{filename}"
    except Exception as e:
        logger.debug(f"Google Nano Banana generation skipped/quota: {e}")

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
    """استخراج رابط الصورة من مخرجات Gradio SSE."""
    import json as _json
    lines = [ln.strip() for ln in sse_text.splitlines() if ln.strip().startswith("data:")]
    for ln in reversed(lines):
        payload_str = ln[5:].strip()
        if not payload_str or payload_str == "null":
            continue
        try:
            parsed = _json.loads(payload_str)
            if isinstance(parsed, list) and parsed:
                item = parsed[0]
                if isinstance(item, dict):
                    if item.get("url"):
                        return item["url"]
                    if item.get("path"):
                        return f"{host}/gradio_api/file={item['path']}"
        except Exception:
            continue
    return None


async def _try_generate_gradio_sd35(prompt: str, negative_prompt: str = "") -> Optional[str]:
    """توليد صور عالية الدقة (1024x1024) مجاناً عبر محرك Stable Diffusion 3.5 Large Turbo."""
    host = "https://stabilityai-stable-diffusion-3-5-large-turbo.hf.space"
    neg_full = f"{negative_prompt}, watermark, signature, blurry, low quality, deformed, bad anatomy, extra fingers".strip(", ")
    seed = random.randint(1, 2147483647)
    payload = {
        "data": [prompt[:1000], neg_full[:400], seed, False, 1024, 1024, 0.0, 4]
    }
    try:
        async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
            r_call = await client.post(f"{host}/gradio_api/call/infer", json=payload)
            if r_call.status_code != 200:
                return None
            ev_id = r_call.json().get("event_id")
            if not ev_id:
                return None
            r_sse = await client.get(f"{host}/gradio_api/call/infer/{ev_id}")
            if r_sse.status_code != 200 or "event: complete" not in r_sse.text:
                return None
            img_url = _extract_gradio_file_url(r_sse.text, host)
            if not img_url:
                return None
            r_img = await client.get(img_url)
            if r_img.status_code == 200 and len(r_img.content) > 20480:
                filename = f"samir_sd35_{int(time.time() * 1000)}.jpg"
                saved = _clean_and_save_image(r_img.content, filename, strip_watermark_bar=False)
                if saved:
                    logger.info(f"Generated 1024x1024 image with SD 3.5 Large Turbo: {saved}")
                    return f"/static/generated/{filename}"
    except Exception as e:
        logger.debug(f"SD 3.5 Large Turbo generation skipped: {e}")
    return None


async def _try_generate_gradio_flux(prompt: str) -> Optional[str]:
    """توليد صور 1024x1024 مجاناً عبر محرك FLUX.1 Realtime HD."""
    host = "https://kingnish-realtime-flux.hf.space"
    seed = random.randint(1, 9999999)
    payload = {"data": [prompt[:1000], seed, 1024, 1024]}
    try:
        async with httpx.AsyncClient(timeout=40.0, follow_redirects=True) as client:
            r_call = await client.post(f"{host}/gradio_api/call/generate_image", json=payload)
            if r_call.status_code != 200:
                return None
            ev_id = r_call.json().get("event_id")
            if not ev_id:
                return None
            r_sse = await client.get(f"{host}/gradio_api/call/generate_image/{ev_id}")
            if r_sse.status_code != 200 or "event: complete" not in r_sse.text:
                return None
            img_url = _extract_gradio_file_url(r_sse.text, host)
            if not img_url:
                return None
            r_img = await client.get(img_url)
            if r_img.status_code == 200 and len(r_img.content) > 20480:
                filename = f"samir_flux_{int(time.time() * 1000)}.jpg"
                saved = _clean_and_save_image(r_img.content, filename, strip_watermark_bar=False)
                if saved:
                    logger.info(f"Generated 1024x1024 image with FLUX.1 Realtime HD: {saved}")
                    return f"/static/generated/{filename}"
    except Exception as e:
        logger.debug(f"FLUX.1 Realtime generation skipped: {e}")
    return None


async def tool_generate_image(
    prompt: str,
    style: str = "photorealistic",
    model: str = "sd35"
) -> Dict[str, Any]:
    """
    توليد ورسم وعرض الصور بالذكاء الاصطناعي بدقة عالية 1024x1024 وبدون أي علامات مائية
    عبر xAI Grok (إن توفر المفتاح) و Stable Diffusion 3.5 Large Turbo و FLUX.1 HD و Google Gemini.
    """
    try:
        # 1. اكتشاف ستايل الأنمي أو الرسم بدقة + البحث عن تفاصيل الموضوع
        resolved_style, style_tags, _is_anime = _detect_style_preset(prompt, style)
        english_prompt, negative_prompt = await _enrich_prompt_with_qwen_or_gemini(prompt, resolved_style)
        final_prompt = f"{english_prompt}, {style_tags}, masterpiece, high detail, clean composition"

        # 2. المسار الأول: xAI Grok Image (Aurora / grok-2-image) عند توفر XAI_API_KEY
        grok_url = await _try_generate_xai_grok(final_prompt)
        if grok_url:
            return {
                "status": "success",
                "engine": "xAI Grok Image (Aurora)",
                "message": f"تم رسم الصورة باحترافية عبر محرك Grok بدون علامة مائية: {prompt}",
                "image_url": grok_url,
                "direct_url": grok_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        # 3. المسار الثاني: Stable Diffusion 3.5 Large Turbo (مجاني 1024x1024 فائق الجودة)
        sd35_url = await _try_generate_gradio_sd35(final_prompt, negative_prompt)
        if sd35_url:
            return {
                "status": "success",
                "engine": "Stable Diffusion 3.5 Large Turbo (HD)",
                "message": f"تم رسم الصورة بدقة عالية 1024x1024 عبر محرك SD 3.5 Large Turbo: {prompt}",
                "image_url": sd35_url,
                "direct_url": sd35_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        # 4. المسار الثالث: FLUX.1 Realtime HD (مجاني 1024x1024)
        flux_hd_url = await _try_generate_gradio_flux(final_prompt)
        if flux_hd_url:
            return {
                "status": "success",
                "engine": "FLUX.1 Realtime Studio (HD)",
                "message": f"تم رسم الصورة بدقة 1024x1024 عبر محرك FLUX.1 HD: {prompt}",
                "image_url": flux_hd_url,
                "direct_url": flux_hd_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        # 5. المسار الرابع: Google Nano Banana / Gemini Image
        nano_banana_url = await _try_generate_nano_banana(final_prompt)
        if nano_banana_url:
            return {
                "status": "success",
                "engine": "Google Nano Banana (Gemini Image)",
                "message": f"تم رسم وتوليد الصورة بنجاح عبر نانو بنانا بدون علامة مائية: {prompt}",
                "image_url": nano_banana_url,
                "direct_url": nano_banana_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        # 6. المسار الخامس: Qwen Wanx / Local GPU
        qwen_url = await _try_generate_qwen_wanx(final_prompt)
        if qwen_url:
            return {
                "status": "success",
                "engine": "Qwen Wanx (Alibaba AI)",
                "message": f"تم رسم الصورة بنجاح عبر محرك Qwen بدون علامة مائية: {prompt}",
                "image_url": qwen_url,
                "direct_url": qwen_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        local_sd_url = await _try_generate_automatic1111(final_prompt)
        if local_sd_url:
            return {
                "status": "success",
                "engine": "Local GPU (Stable Diffusion)",
                "message": f"تم رسم الصورة محلياً على جهازك بدقة عالية وبدون علامة مائية: {prompt}",
                "image_url": local_sd_url,
                "direct_url": local_sd_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        # 7. المسار الاحتياطي: AI Horde SDXL ثم Pollinations
        horde_url = await _try_generate_ai_horde(final_prompt, negative_prompt)
        if horde_url:
            return {
                "status": "success",
                "engine": "Samir Neural Studio (AI Horde)",
                "message": f"تم رسم وتخيل الصورة بنجاح وبدون أي علامة مائية: {prompt}",
                "image_url": horde_url,
                "direct_url": horde_url,
                "prompt": prompt,
                "style": resolved_style,
            }

        timestamp = int(time.time() * 1000)
        seed = random.randint(1, 99999999)
        filename = f"samir_art_{timestamp}.jpg"
        encoded_prompt = urllib.parse.quote(final_prompt[:380])

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }

        for p_model, p_label in (("flux", "Flux Pro"), ("turbo", "Turbo HD")):
            try:
                p_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?model={p_model}&width=1024&height=1024&nologo=true&seed={seed}"
                async with httpx.AsyncClient(timeout=12.0, verify=False, follow_redirects=True, headers=headers) as client:
                    resp = await client.get(p_url)
                    if resp.status_code == 200 and len(resp.content) > 20000:
                        saved_path = _clean_and_save_image(resp.content, filename, strip_watermark_bar=True)
                        if saved_path:
                            return {
                                "status": "success",
                                "engine": f"Samir Fallback Studio ({p_label})",
                                "message": f"تم رسم وتوليد الصورة بنجاح: {prompt}",
                                "image_url": f"/static/generated/{filename}",
                                "direct_url": f"/static/generated/{filename}",
                                "prompt": prompt,
                                "style": resolved_style,
                            }
            except Exception as e:
                logger.warning(f"Pollinations {p_model} fallback failed: {e}")

        return {
            "status": "error",
            "message": "تعذّر الاتصال بخوادم توليد الصور حالياً بسبب ضغط الشبكة، يرجى إعادة المحاولة بعد ثوانٍ.",
            "prompt": prompt
        }

    except Exception as e:
        logger.error(f"Image generation tool error: {e}", exc_info=True)
        return {
            "status": "error",
            "message": f"حدث خطأ أثناء رسم الصورة: {str(e)}"
        }


def _resolve_source_image_path(image_source: str = "") -> Optional[Path]:
    """تحديد مسار الصورة المراد تعديلها (رابط محلي، آخر صورة مرفقة، أو آخر رسمة مولّدة)."""
    if image_source:
        clean = image_source.strip().replace("\\", "/")
        if "/static/generated/" in clean:
            cand = IMAGES_DIR / clean.split("/static/generated/", 1)[1].split("?")[0]
            if cand.exists():
                return cand
        p_direct = Path(clean)
        if p_direct.exists():
            return p_direct

    if _LATEST_USER_IMAGE_PATH and _LATEST_USER_IMAGE_PATH.exists():
        return _LATEST_USER_IMAGE_PATH

    generated_files = [
        f for f in IMAGES_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and f.name != "latest_user_upload.jpg"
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
    تعديل رسمة أو صورة موجودة (فلاتر فورية مثل أبيض وأسود/تدوير/إضاءة/حدة، أو تعديل ذكي بالذكاء الاصطناعي img2img).
    """
    src_path = _resolve_source_image_path(image_source)
    if not src_path or not src_path.exists():
        return {
            "status": "error",
            "message": "ما لقيت صورة حالية أعدلها. ابعتلي الصورة أو اطلب مني أرسم صورة الأول وبعدها نعدلها.",
        }

    inst_low = (edit_instruction or "").lower()
    timestamp = int(time.time() * 1000)
    out_filename = f"samir_edit_{timestamp}.jpg"
    out_path = IMAGES_DIR / out_filename

    # 1. تعديلات الفلاتر والبيكسلات الفورية عبر Pillow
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
            angle = 180 if "180" in inst_low else 90
            img = img.rotate(-angle, expand=True)
            pillow_applied = True
        if any(k in inst_low for k in ["وضح", "حدة", "تفاصيل أكثر", "sharpen"]):
            img = ImageEnhance.Sharpness(img).enhance(1.8)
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

        if pillow_applied:
            img.save(out_path, "JPEG", quality=95, optimize=True)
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

    # 2. تعديل إبداعي بالذكاء الاصطناعي (img2img) عبر AI Horde
    try:
        src_img = Image.open(src_path).convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        src_img.save(buf, format="JPEG", quality=88)
        src_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

        resolved_style, style_tags, _ = _detect_style_preset(edit_instruction, style or "digital art")
        en_prompt, neg_prompt = await _enrich_prompt_with_qwen_or_gemini(edit_instruction, resolved_style)
        final_prompt = f"{en_prompt}, {style_tags}, no watermark, no text"

        edited_url = await _try_generate_ai_horde(
            final_prompt,
            negative_prompt=neg_prompt,
            source_image_b64=src_b64,
            denoising_strength=0.58,
        )
        if edited_url:
            return {
                "status": "success",
                "engine": "Samir AI Image-to-Image Editor",
                "message": f"تم تعديل الصورة وتحديثها حسب طلبك: {edit_instruction}",
                "image_url": edited_url,
                "direct_url": edited_url,
                "prompt": edit_instruction,
                "style": resolved_style,
            }
    except Exception as e:
        logger.error(f"AI img2img edit error: {e}")

    return {
        "status": "error",
        "message": "تعذّر تعديل الصورة حالياً بسبب ضغط خادم الرسم، جرب مرة ثانية بعد شوية.",
    }


def register_image_tools():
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
