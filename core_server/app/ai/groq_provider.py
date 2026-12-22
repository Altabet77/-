import json
import logging
from typing import List, Dict, Any, Optional
from groq import AsyncGroq
from app.ai.base import AIProvider
from app.core.config import settings

logger = logging.getLogger("samir.ai.groq")

class GroqProvider(AIProvider):
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key or settings.GROQ_API_KEY
        self.model = model or settings.GROQ_CHAT_MODEL
        # max_retries=0 prevents Groq SDK from sleeping 30-45s on 429
        self.client = AsyncGroq(api_key=self.api_key, max_retries=0) if self.api_key else None

    @staticmethod
    def _compact_messages_for_groq(messages: List[Dict[str, Any]], max_sys_chars: int = 7500, max_history: int = 6) -> List[Dict[str, Any]]:
        """ضمان بقاء حجم الرسائل أقل من حد Groq (8000 TPM) مع الحفاظ على أوامر المستخدم والذاكرة"""
        if not messages:
            return messages
        out = [dict(m) for m in messages]
        if out[0].get("role") == "system" and isinstance(out[0].get("content"), str):
            sys_txt = out[0]["content"]
            if len(sys_txt) > max_sys_chars:
                head_len = int(max_sys_chars * 0.62)
                tail_len = max_sys_chars - head_len - 40
                out[0]["content"] = (
                    sys_txt[:head_len]
                    + "\n\n...[تم اختصار التعليمات التفصيلية للسرعة]...\n\n"
                    + sys_txt[-tail_len:]
                )
        if len(out) > (max_history + 1):
            out = [out[0]] + out[-max_history:]
        return out

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.5
    ) -> Dict[str, Any]:
        if not self.client:
            raise ValueError("Groq API key is not configured.")

        # عند المحادثات السريعة بدون أدوات: استخدام gpt-oss-20b مع reasoning_effort=low لاستجابة فورية (~0.4s)
        chosen_model = self.model
        is_fast_no_tools = (not tools or len(tools) == 0)
        if is_fast_no_tools and chosen_model == "openai/gpt-oss-120b":
            chosen_model = "openai/gpt-oss-20b"

        prepared_messages = self._compact_messages_for_groq(
            messages,
            max_sys_chars=7500 if is_fast_no_tools else 8500,
            max_history=4 if is_fast_no_tools else 6,
        )

        kwargs: Dict[str, Any] = {
            "model": chosen_model,
            "messages": prepared_messages,
            "temperature": temperature,
            "max_tokens": 900 if is_fast_no_tools else 1200,
        }
        if "gpt-oss" in chosen_model:
            kwargs["reasoning_effort"] = "low"

        if tools and len(tools) > 0:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await self.client.chat.completions.create(**kwargs)
            choice = response.choices[0].message

            parsed_tool_calls = []
            if choice.tool_calls:
                for tc in choice.tool_calls:
                    parsed_tool_calls.append({
                        "id": tc.id,
                        "name": tc.function.name,
                        "arguments": json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                    })

            if not (choice.content or "").strip() and not parsed_tool_calls:
                raise ValueError("Groq returned empty content")

            return {
                "content": choice.content or "",
                "tool_calls": parsed_tool_calls,
                "provider": "groq",
                "model": kwargs.get("model", self.model)
            }
        except Exception as e:
            err_str = str(e)
            logger.warning(f"Groq primary call error: {err_str[:120]}")

            # Fast fallback if 413 (payload/TPM too large), 429 rate limit, empty response, or model error
            if any(code in err_str for code in ("413", "429", "model_not_found", "404", "rate_limit_exceeded", "empty content")):
                # تقليص التاريخ عند تجاوز حد الرموز (TPM 8000) وتجربة نماذج Groq غير الاستنتاجية السريعة
                compact_msgs = self._compact_messages_for_groq(messages, max_sys_chars=5000, max_history=3)
                for fallback_model in ("allam-2-7b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"):
                    try:
                        logger.info(f"Groq retrying quickly with {fallback_model} (compact={len(compact_msgs)} msgs)...")
                        fb_kwargs = {
                            "model": fallback_model,
                            "messages": compact_msgs,
                            "temperature": temperature,
                            "max_tokens": 1200,
                        }
                        if tools and len(tools) > 0 and "413" not in err_str:
                            fb_kwargs["tools"] = tools
                            fb_kwargs["tool_choice"] = "auto"
                        response = await self.client.chat.completions.create(**fb_kwargs)
                        choice = response.choices[0].message
                        parsed_tool_calls = []
                        if choice.tool_calls:
                            for tc in choice.tool_calls:
                                parsed_tool_calls.append({
                                    "id": tc.id,
                                    "name": tc.function.name,
                                    "arguments": json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                                })
                        if not (choice.content or "").strip() and not parsed_tool_calls:
                            continue
                        return {
                            "content": choice.content or "",
                            "tool_calls": parsed_tool_calls,
                            "provider": "groq",
                            "model": fallback_model
                        }
                    except Exception as e2:
                        logger.warning(f"Groq fallback model {fallback_model} error: {str(e2)[:120]}")
                        continue
            raise e
