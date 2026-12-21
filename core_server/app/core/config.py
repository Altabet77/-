import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.core.paths import data_path, env_file_path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    SECRET_KEY: str = "samir_secret_jwt_key_2026"
    ALLOWED_ORIGINS: str = "*"

    # AI Provider
    DEFAULT_AI_PROVIDER: str = "gemini"
    GROQ_API_KEY: str = ""
    GROQ_CHAT_MODEL: str = "openai/gpt-oss-120b"
    GROQ_STT_MODEL: str = "whisper-large-v3"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Anthropic / Claude
    ANTHROPIC_API_KEY: str = ""
    CLAUDE_API_KEY: str = ""
    CLAUDE_MODEL: str = "claude-sonnet-4-5"

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o"
    OPENAI_BASE_URL: str = ""

    # Qwen (Alibaba Cloud DashScope / Qwen)
    QWEN_API_KEY: str = ""
    QWEN_BASE_URL: str = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
    QWEN_MODEL: str = "qwen2.5-72b-instruct"

    # xAI Grok (Aurora / Grok Image Generation)
    XAI_API_KEY: str = ""
    XAI_IMAGE_MODEL: str = "grok-2-image"

    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_ENABLED: bool = False
    OLLAMA_MODEL: str = "qwen3.5:2b"
    LOCAL_STT_ENABLED: bool = False
    LOCAL_STT_MODEL: str = "base"

    # DuckDuckGo AI (duck.ai) — مجاني بدون مفتاح API
    DUCKAI_MODEL: str = "gpt-4o-mini"
    DUCKAI_ENABLED: bool = True

    # Fish Audio & ElevenLabs Voice Settings
    FISH_AUDIO_API_KEY: str = ""
    FISH_AUDIO_MODEL: str = "s2.1-pro-free"
    ELEVENLABS_API_KEY: str = ""
    ELEVENLABS_MODEL_ID: str = "eleven_multilingual_v2"
    DEFAULT_TTS_VOICE: str = "fish:10c5c2a37a284a81bb0cf3c53955d795"  # Fish Audio Studio-Clean Arabic
    TTS_RATE: str = "+0%"
    TTS_PITCH: str = "+0Hz"
    TTS_VOLUME: str = "+0%"

    # Storage
    DB_PATH: str = str(data_path("samir.db"))

    # Cloudflare Tunnel for Remote Mobile Access
    ENABLE_TUNNEL: bool = True

    model_config = SettingsConfigDict(
        env_file=str(env_file_path()),
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

# Ensure data directory exists
os.makedirs(os.path.dirname(settings.DB_PATH), exist_ok=True)
