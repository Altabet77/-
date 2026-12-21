# OpenUltron feature study → Samir implementation

This comparison is based on the OpenUltron repository README, voice-assistant setup guide, `voice_id.py`, `pilot_mode.py`, `ultron_safety.py`, and its orb state implementation. The integration keeps Samir's FastAPI/web-console architecture and does not copy OpenUltron's Stanford/OpenJarvis framework.

## What OpenUltron does

- Offline wake-word, speech recognition, voice output, and a local Ollama fallback; optional free cloud models.
- Owner Voice ID stored locally, plus a floating desktop orb and a HUD with listening/thinking/tool/speaking states.
- Pilot mode operates Windows UI Automation controls, runs one step at a time, and can be interrupted with Escape or mouse movement.
- Tool/action logging, sensitive-value redaction, and approval checks for destructive or external side effects.
- Optional local vision for screen questions, with explicit privacy boundaries.

## How Samir maps to it

| OpenUltron capability | Samir status |
| --- | --- |
| Orb/HUD and voice session states | Already present in `web_console` and WebSocket voice flow. |
| PC/browser actions | Samir already has Windows-agent and browser automation tools, plus tool-risk confirmation. It is not yet the same accessibility-tree-driven Pilot controller. |
| Local Ollama LLM fallback | Added as an opt-in OpenAI-compatible provider. When enabled, it participates in routing and is tried as the final fallback. |
| Local speech-to-text fallback | Added as an opt-in Faster-Whisper fallback after configured cloud STT. Audio is processed locally by this fallback. |
| Jarvis briefing/status | Added in `/api/v1/jarvis/*` and four Jarvis tools in the prior update. |
| Voice ID enrollment / owner-only recognition | Not implemented. Do not treat Samir's wake word as speaker authentication. |
| Full offline mode | Not guaranteed: TTS and other tools may still use cloud services. Enable local LLM/STT and use local-only features for a reduced offline mode. |
| Pilot interrupt controls and per-action visual confirmation | Not implemented as a dedicated mode. Existing Samir tools retain their own confirmation rules. |

## Enable local inference

1. Install Ollama, download a model, and verify Ollama is listening at `http://127.0.0.1:11434`.
2. In `core_server/.env`, set `OLLAMA_ENABLED=true` and choose `OLLAMA_MODEL` (default `qwen3.5:2b`). `OLLAMA_BASE_URL` defaults to loopback.
3. For local STT, install `faster-whisper`, set `LOCAL_STT_ENABLED=true`, and optionally choose `LOCAL_STT_MODEL` (default `base`). The Whisper model must be available locally; its first download may require internet.
4. Restart Samir. Local features are opt-in, so normal cloud provider behavior remains unchanged by default.

The server reports the Ollama provider as configured when enabled; that does not prove the Ollama daemon or selected model is reachable. Model downloads, memory needs, and tool-calling support depend on the chosen local model. Avoid enabling desktop control without supervision.
