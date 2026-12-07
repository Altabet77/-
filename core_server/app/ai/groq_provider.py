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

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.5
    ) -> Dict[str, Any]:
        if not self.client:
            raise ValueError("Groq API key is not configured.")

        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 1200,
        }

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
                compact_msgs = messages
                if len(messages) > 5:
                    compact_msgs = [messages[0]] + messages[-4:]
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
