"""Local Ollama provider using its OpenAI-compatible chat endpoint.

This provider is opt-in. Ollama must be installed and running locally, and the
selected model must already be pulled. It keeps prompts and tool results local.
"""
from app.ai.openai_provider import OpenAICompatibleProvider
from app.core.config import settings


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(self):
        base = (settings.OLLAMA_BASE_URL or "http://127.0.0.1:11434").rstrip("/")
        super().__init__(
            api_key="ollama-local",
            base_url=f"{base}/v1",
            model=settings.OLLAMA_MODEL,
            provider_name="ollama",
        )
