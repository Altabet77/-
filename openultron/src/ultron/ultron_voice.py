"""Ultron's voice: a deep Edge neural voice plus a metallic, layered effect.

Used by the desktop app, the HUD (/v1/ultron/speak) and Telegram voice notes.
ponytail: plain numpy/scipy filters (comb + doubling + ring mod), no DSP library.
Tune with ULTRON_VOICE / ULTRON_PITCH / ULTRON_FX (0 = clean, 1 = default, 2 = heavy).
"""

from __future__ import annotations

import asyncio
import io
import os
import re
import threading

import httpx
import numpy as np

from ultron import i18n
from ultron.core.paths import get_config_dir

# Fish Audio Arabic voices imported from Samir (11 male, 5 female).
FISH_VOICES: list[dict[str, str]] = [
    {"id": "fish:10c5c2a37a284a81bb0cf3c53955d795", "name": "سلطان (افتراضي - هادئ)", "gender": "male"},
    {"id": "fish:fd176117735446968cca7911ee4da42b", "name": "راشد (عميق ستوديو)", "gender": "male"},
    {"id": "fish:c533f6b72d144c79a4101e6aeafec105", "name": "طارق (عميق وواثق)", "gender": "male"},
    {"id": "fish:b9a79210c4ac4ae79a1e261b08c24c53", "name": "عمران (عميق سردي)", "gender": "male"},
    {"id": "fish:f2abb5a820ea4680bd66302e2fcae4d4", "name": "وليد (جهوري فخم)", "gender": "male"},
    {"id": "fish:c5e29b662aa34473b289946d2c7345f6", "name": "باسل (عميق موزون)", "gender": "male"},
    {"id": "fish:3e5728b4258441a691ebcdb3b28fa921", "name": "آدم (تعليمي واضح)", "gender": "male"},
    {"id": "fish:4ae8035412204244b482d33a642a7c46", "name": "كريم (سلس ونقي)", "gender": "male"},
    {"id": "fish:e82e453034a84376a14bb8438fafe9a3", "name": "أحمد (تعليمي حيوي)", "gender": "male"},
    {"id": "fish:97fc56d653504dbdab60624563726bab", "name": "يوسف (شبابي طبيعي)", "gender": "male"},
    {"id": "fish:5d4de7399b2a467a9ef610f1902fee2d", "name": "فيصل (دافئ وودود)", "gender": "male"},
    {"id": "fish:4ac8915eb1e04bb5a46d1e1889222f75", "name": "شام (ناعمة - شامي)", "gender": "female"},
    {"id": "fish:17570988ac824a41906c75f1cb0c4fd8", "name": "سارة (هادئة - خليجي)", "gender": "female"},
    {"id": "fish:8c476d81a36a40d68975b5cd6640f028", "name": "عبير (دافئة - خليجي)", "gender": "female"},
    {"id": "fish:1d785d369dbf41589e421f4c72713629", "name": "ليلى (دافئة ومريحة)", "gender": "female"},
    {"id": "fish:866bfff1e980487f8daddca208e920be", "name": "ميرا (ناعمة وشبابية)", "gender": "female"},
]
DEFAULT_FISH_VOICE = "fish:10c5c2a37a284a81bb0cf3c53955d795"
_FISH_CLIENT: httpx.Client | None = None
_FISH_LOCK = threading.Lock()


def _cloud_env(name: str, default: str = "") -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    env_file = get_config_dir() / "cloud-keys.env"
    if env_file.exists():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == name:
                    return v.strip().strip('"').strip("'")
    return default


def _fish_client() -> httpx.Client:
    global _FISH_CLIENT
    with _FISH_LOCK:
        if _FISH_CLIENT is None or _FISH_CLIENT.is_closed:
            _FISH_CLIENT = httpx.Client(timeout=20.0)
        return _FISH_CLIENT


def _fish_synth(text: str, reference_id: str) -> tuple[np.ndarray, int]:
    """Synthesize natural Arabic/multilingual speech via Fish Audio API."""
    import soundfile as sf

    api_key = _cloud_env("FISH_AUDIO_API_KEY")
    if not api_key:
        raise RuntimeError("FISH_AUDIO_API_KEY is not configured")
    model_name = _cloud_env("FISH_AUDIO_MODEL", "s2.1-pro-free") or "s2.1-pro-free"
    payload = {
        "text": text,
        "reference_id": reference_id,
        "format": "mp3",
        "normalize": True,
        "latency": "balanced",
        "chunk_length": 150,
        "temperature": 0.35,
        "top_p": 0.5,
        "repetition_penalty": 1.1,
        "prosody": {"speed": 0.98, "volume": 0},
    }
    models = [model_name] if model_name == "s2.1-pro-free" else [model_name, "s2.1-pro-free"]
    client = _fish_client()
    last_err = ""
    for m in models:
        r = client.post(
            "https://api.fish.audio/v1/tts",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "model": m,
            },
            json=payload,
        )
        if r.status_code == 200 and r.content:
            data, sr = sf.read(io.BytesIO(r.content), dtype="float32")
            amount = float(os.environ.get("ULTRON_FISH_FX", "0"))
            return fx(data, sr, amount=amount), sr
        last_err = f"HTTP {r.status_code}: {r.text[:160]}"
    raise RuntimeError(f"Fish Audio TTS failed ({last_err})")


def list_voices() -> list[dict[str, str]]:
    return list(FISH_VOICES)


def active_voice() -> str:
    """Resolve current voice: desktop.json > ULTRON_VOICE > Fish default (if key set) > Edge."""
    try:
        import json

        cfg = get_config_dir() / "desktop.json"
        if cfg.exists():
            v = str(json.loads(cfg.read_text(encoding="utf-8")).get("voice") or "").strip()
            if v:
                return v
    except Exception:
        pass
    env_v = _cloud_env("ULTRON_VOICE")
    if env_v:
        return env_v
    if i18n.is_arabic_mode() and _cloud_env("FISH_AUDIO_API_KEY"):
        return DEFAULT_FISH_VOICE
    return i18n.ARABIC_VOICE if i18n.is_arabic_mode() else "en-US-ChristopherNeural"


# Arabic fork: the default voice is Fish Audio Arabic (if key configured) or Edge Arabic.
VOICE = os.environ.get("ULTRON_VOICE") or (
    i18n.ARABIC_VOICE if i18n.is_arabic_mode() else "en-US-ChristopherNeural"
)
# Arabic text read by an English voice is unintelligible: it always gets the Arabic voice.
ARABIC_VOICE = i18n.ARABIC_VOICE
PITCH = os.environ.get("ULTRON_PITCH", "-12Hz")
RATE = os.environ.get("ULTRON_RATE", "-6%")
# Hindi (Devanagari) read by an English voice comes out mangled: it gets a Hindi voice.
HINDI_VOICE = os.environ.get("ULTRON_HINDI_VOICE", "hi-IN-MadhurNeural")
# Hindi in Latin letters ("haan sir, koi aur baat") too: the model often writes it that
# way, and the Hindi voice reads it far better (Whisper check: 0.97 vs 0.78 match).
# ponytail: a word list, not a language model; grow it from what Ultron actually says.
_HINGLISH = set(
    "hai hain tha thi nahi nahin kya kyun kyon haan aur toh bhi abhi kuch koi baat kar karo "
    "karna karenge karunga raha rahi rahe gaya gayi bolo batao theek thik accha acha aap tum "
    "mujhe aapka aapki aapko kaise kaisa kab kahan yeh woh mein ka ki ke ko se ne lekin "
    "kyunki bahut zyada thoda thodi chahiye sakta sakte hoga hogi baad pehle aaj kal".split()
)


def is_hindi(text: str) -> bool:
    """Devanagari, or mostly Hindi words written in Latin letters."""
    if re.search("[\u0900-\u097f]", text):
        return True
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(w in _HINGLISH for w in words)
    return hits >= 2 and hits >= 0.25 * len(words)


def fx(audio: np.ndarray, sr: int, amount: float | None = None) -> np.ndarray:
    """Metallic resonance + a second, slightly late voice + a faint digital buzz."""
    from scipy.signal import butter, lfilter

    k = float(os.environ.get("ULTRON_FX", "1")) if amount is None else amount
    x = audio.mean(axis=1) if audio.ndim > 1 else audio
    x = x.astype(np.float32)
    if k <= 0:
        return x
    d = int(sr * 0.0085)  # ~118 Hz comb = hollow metal-mask ring
    a = np.zeros(d + 1)
    a[0], a[d] = 1.0, -0.5
    comb = lfilter([1.0], a, x)
    late = np.concatenate([np.zeros(int(sr * 0.021), np.float32), x])[
        : len(x)
    ]  # layered "many voices"
    b, a2 = butter(2, 260 / (sr / 2))
    low = lfilter(b, a2, x)
    t = np.arange(len(x)) / sr
    ring = x * np.sin(2 * np.pi * 46 * t)
    y = x + k * (0.32 * comb + 0.28 * late + 0.55 * low + 0.12 * ring)
    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak * 0.9).astype(np.float32)


def warm() -> None:
    """Import the voice libraries in the background so the first reply isn't late.

    scipy.signal alone took ~40 s to import on a busy PC, and the HUD waited on
    it before speaking the first sentence after every server start.
    """

    def load() -> None:
        import edge_tts  # noqa: F401
        import scipy.signal  # noqa: F401
        import soundfile  # noqa: F401

    threading.Thread(target=load, name="ultron-voice-warm", daemon=True).start()


def synth(text: str, voice: str | None = None) -> tuple[np.ndarray, int]:
    """Text -> (mono float32 audio, sample rate). Uses Fish Audio when selected/configured, else Edge TTS."""
    chosen = (voice or "").strip() or active_voice()
    if chosen.startswith("fish:"):
        ref_id = chosen.split(":", 1)[1].strip()
        try:
            return _fish_synth(text, ref_id)
        except Exception:
            pass

    import edge_tts
    import soundfile as sf

    edge_voice = chosen if chosen and not chosen.startswith("fish:") else (
        ARABIC_VOICE
        if i18n.is_arabic(text)
        else HINDI_VOICE
        if is_hindi(text)
        else ARABIC_VOICE if i18n.is_arabic_mode() else "en-US-ChristopherNeural"
    )

    async def grab() -> bytes:
        buf = b""
        async for chunk in edge_tts.Communicate(
            text,
            ARABIC_VOICE if i18n.is_arabic(text) and not (chosen and not chosen.startswith("fish:")) else edge_voice,
            rate=RATE,
            pitch=PITCH,
        ).stream():
            if chunk["type"] == "audio":
                buf += chunk["data"]
        return buf

    data, sr = sf.read(io.BytesIO(asyncio.run(grab())), dtype="float32")
    return fx(data, sr), sr


def wav_bytes(
    audio: np.ndarray, sr: int, fmt: str = "WAV", subtype: str | None = None
) -> bytes:
    import soundfile as sf

    out = io.BytesIO()
    sf.write(out, audio, sr, format=fmt, subtype=subtype)
    return out.getvalue()


if __name__ == "__main__":
    import sys

    sr = 24000
    tone = np.sin(2 * np.pi * 220 * np.arange(sr) / sr).astype(np.float32) * 0.5
    y = fx(tone, sr)
    assert (
        y.shape == tone.shape and np.max(np.abs(y)) <= 0.91 and not np.allclose(y, tone)
    )
    assert np.allclose(fx(tone, sr, 0), tone)
    assert is_hindi("Haan, sir, Vishal sir ne kiya hai. Koi aur baat?")
    assert is_hindi(
        "Aaj Hyderabad mein clear sky hai, temperature 23.7°C aur feels like 24.9°C."
    )
    assert is_hindi("नमस्ते सर")
    assert not is_hindi("It's 12:26 AM. Your latest email is from GitHub.")
    assert not is_hindi("Open my email and read the latest message to me.")
    print("ultron fx ok")
    if len(sys.argv) > 1:  # python -m ultron.ultron_voice out.wav "text"
        a, r = synth(
            sys.argv[2] if len(sys.argv) > 2 else "I am Ultron. How can I help, sir?"
        )
        open(sys.argv[1], "wb").write(wav_bytes(a, r))
        print("wrote", sys.argv[1])
