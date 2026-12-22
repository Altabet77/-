import logging
import asyncio
from typing import Dict, Any, List, Optional
import httpx
from app.tools.base_tool import tool_registry
from app.core.config import settings

logger = logging.getLogger("samir.tools.web_search")


async def _search_via_gemini(query: str) -> Optional[Dict[str, Any]]:
    """البحث المباشر عبر Gemini مع تفعيل Google Search Grounding"""
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        return None

    models_to_try = [
        settings.GEMINI_MODEL or "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-3.6-flash",
    ]
    # إزالة التكرار مع الحفاظ على الترتيب
    seen = set()
    models = [m for m in models_to_try if not (m in seen or seen.add(m))]

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"ابحث عن أحدث المعلومات وأدقها حول: {query}\n"
                            "قدم ملخصاً واضحاً ومنظماً باللغة العربية مع ذكر أهم الحقائق والأرقام والتواريخ."
                        )
                    }
                ],
            }
        ],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024},
    }

    async with httpx.AsyncClient(timeout=18.0) as client:
        for model in models:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                resp = await client.post(url, json=payload)
                if resp.status_code != 200:
                    logger.warning(f"Gemini search ({model}) returned {resp.status_code}")
                    continue
                data = resp.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    continue

                cand = candidates[0]
                parts = cand.get("content", {}).get("parts", [])
                answer_text = "".join(p.get("text", "") for p in parts if "text" in p).strip()

                grounding = cand.get("groundingMetadata", {})
                chunks = grounding.get("groundingChunks", []) or []
                sources: List[Dict[str, str]] = []
                for ch in chunks:
                    web = ch.get("web") or {}
                    if web.get("uri"):
                        sources.append({
                            "title": web.get("title", "مصدر ويب"),
                            "snippet": "",
                            "url": web.get("uri", ""),
                        })

                if answer_text:
                    return {
                        "engine": "gemini_google_search",
                        "model": model,
                        "summary": answer_text,
                        "results": sources,
                    }
            except Exception as e:
                logger.warning(f"Gemini search error on {model}: {e}")
                continue
    return None


async def _search_via_ddg(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """جلب نتائج الويب الحية عبر DuckDuckGo"""
    def _run_ddg():
        from duckduckgo_search import DDGS
        out: List[Dict[str, str]] = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                out.append({
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", ""),
                })
        return out

    try:
        return await asyncio.to_thread(_run_ddg)
    except Exception as e:
        logger.warning(f"DuckDuckGo search error: {e}")
        return []


async def _synthesize_via_groq(query: str, ddg_results: List[Dict[str, str]], gemini_summary: str = "") -> Optional[str]:
    """تلخيص ودمج نتائج البحث بسرعة فائقة عبر Groq"""
    api_key = (settings.GROQ_API_KEY or "").strip()
    if not api_key:
        return None

    try:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=api_key, max_retries=0)
        snippets_text = "\n".join(
            f"- {r['title']}: {r['snippet'][:240]} ({r['url']})"
            for r in ddg_results[:5]
        )
        prompt = (
            f"سؤال البحث: {query}\n\n"
            + (f"نتائج Google/Gemini:\n{gemini_summary}\n\n" if gemini_summary else "")
            + (f"نتائج DuckDuckGo:\n{snippets_text}\n\n" if snippets_text else "")
            + "لخّص الإجابة النهائية بدقة ووضوح باللغة العربية في نقاط مركزة."
        )
        resp = await client.chat.completions.create(
            model=settings.GROQ_CHAT_MODEL or "llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "أنت محرك بحث ذكي. لخص النتائج بدقة وبدون اختلاق."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=700,
        )
        return (resp.choices[0].message.content or "").strip() or None
    except Exception as e:
        logger.warning(f"Groq search synthesis error: {e}")
        return None


async def tool_web_search(query: str, max_results: int = 5) -> Dict[str, Any]:
    """البحث الذكي في الإنترنت عبر Gemini (Google Search) + Groq + DuckDuckGo"""
    try:
        # تشغيل بحث Gemini وبحث DuckDuckGo بالتوازي لأقصى سرعة ودقة
        gemini_task = asyncio.create_task(_search_via_gemini(query))
        ddg_task = asyncio.create_task(_search_via_ddg(query, max_results=max_results))
        gemini_res, ddg_results = await asyncio.gather(gemini_task, ddg_task)

        engines_used: List[str] = []
        all_results: List[Dict[str, str]] = []
        seen_urls = set()

        if gemini_res:
            engines_used.append(f"Gemini ({gemini_res['model']})")
            for r in gemini_res.get("results", []):
                u = r.get("url", "")
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    all_results.append(r)

        if ddg_results:
            engines_used.append("DuckDuckGo")
            for r in ddg_results:
                u = r.get("url", "")
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    all_results.append(r)

        gemini_summary = gemini_res["summary"] if gemini_res else ""

        # إذا توفر Groq ندمج أو نلخص النتائج عبر Groq (أو نستخدم ملخص Gemini مباشرة إذا كان كافياً)
        groq_summary = None
        if ddg_results and not gemini_summary:
            groq_summary = await _synthesize_via_groq(query, ddg_results)
            if groq_summary:
                engines_used.append("Groq")
        elif ddg_results and gemini_summary:
            # دمج سريع عبر Groq لدمج مصادر DuckDuckGo مع Gemini
            groq_summary = await _synthesize_via_groq(query, ddg_results, gemini_summary=gemini_summary)
            if groq_summary:
                engines_used.append("Groq")

        final_summary = groq_summary or gemini_summary
        if not final_summary and ddg_results:
            final_summary = "\n".join(
                f"{i}. {r['title']}: {r['snippet'][:200].strip()}"
                for i, r in enumerate(ddg_results[:3], 1)
                if r.get("snippet")
            )

        if not final_summary and not all_results:
            return {
                "found": False,
                "query": query,
                "message": "ما لقيت نتائج للبحث عن: " + query,
            }

        return {
            "found": True,
            "query": query,
            "engines_used": engines_used,
            "results_count": len(all_results),
            "summary": final_summary,
            "results": all_results[:max_results],
        }

    except Exception as e:
        logger.error(f"Web search error: {e}", exc_info=True)
        return {
            "found": False,
            "error": str(e),
            "message": "ما قدرتش أبحث في الإنترنت حالياً.",
        }


def register_web_search_tools():
    tool_registry.register_tool(
        name="web_search",
        description=(
            "البحث في الإنترنت عن معلومات حديثة، أخبار، أسعار، مواصفات، أو أي شيء "
            "لا تجده في معلوماتك الموجودة. استخدم هذه الأداة عندما يسأل المستخدم "
            "عن معلومات تحتاج تأكيد حديث أو عن أحداث جارية."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "نص البحث (مثال: 'سعر الذهب اليوم', 'آخر إصدار iPhone', 'طريقة عمل VPN')",
                },
                "max_results": {
                    "type": "integer",
                    "description": "عدد النتائج المطلوبة (افتراضي: 5)",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
        handler=tool_web_search,
    )


register_web_search_tools()
