"""Samir Image Engine V2 — Free-only Model Router, Progress/Cancel Tracker & Lanczos Upscaler."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

_LOCK = threading.Lock()
_CANCEL = threading.Event()

# Provider cooldowns and lightweight latency/success stats (in-memory).
_COOLDOWNS: Dict[str, float] = {}
_STATS: Dict[str, Dict[str, float]] = {}

JOB: Dict[str, Any] = {
    "running": False,
    "prompt": "",
    "provider": "",
    "status": "idle",
    "started_at": 0.0,
    "elapsed_s": 0.0,
    "estimated_total_s": 0.0,
    "estimated_remaining_s": None,
    "last_error": "",
    "image_url": "",
}

_ESTIMATES_S: Dict[str, float] = {
    "gemini_image": 9.0,
    "sd35_turbo": 18.0,
    "flux_merged": 20.0,
    "flux_realtime": 12.0,
    "midjourney_space": 22.0,
    "pollinations": 14.0,
    "ai_horde": 35.0,
}


def route_providers(
    *,
    has_reference_image: bool = False,
    style: str = "auto",
) -> List[str]:
    """Return ordered list of FREE image providers suited for the request."""
    st = (style or "auto").lower()
    if has_reference_image:
        order = ["gemini_image", "flux_merged", "sd35_turbo", "pollinations", "ai_horde"]
    elif st in ("photorealistic", "realistic", "cinematic", "concept_art", "3d render"):
        order = ["sd35_turbo", "flux_merged", "gemini_image", "pollinations", "flux_realtime", "ai_horde"]
    elif st in ("anime", "manga", "cartoon", "chibi", "ghibli", "shinkai", "comic", "pixel_art"):
        order = ["flux_merged", "midjourney_space", "gemini_image", "flux_realtime", "pollinations", "ai_horde"]
    else:
        order = ["gemini_image", "flux_merged", "sd35_turbo", "flux_realtime", "pollinations", "ai_horde"]

    now = time.time()
    healthy = [p for p in order if now >= _COOLDOWNS.get(p, 0.0)]
    cooling = [p for p in order if p not in healthy]
    return healthy + cooling


def mark_result(provider: str, ok: bool, elapsed_s: float, cooldown_s: float = 0.0) -> None:
    with _LOCK:
        st = _STATS.setdefault(provider, {"ok": 0.0, "fail": 0.0, "avg_s": _ESTIMATES_S.get(provider, 15.0)})
        if ok:
            st["ok"] += 1.0
            st["avg_s"] = round(st["avg_s"] * 0.6 + elapsed_s * 0.4, 2)
            _COOLDOWNS.pop(provider, None)
        else:
            st["fail"] += 1.0
            if cooldown_s > 0:
                _COOLDOWNS[provider] = time.time() + cooldown_s


def begin_job(prompt: str, provider: str) -> None:
    _CANCEL.clear()
    est = _STATS.get(provider, {}).get("avg_s") or _ESTIMATES_S.get(provider, 15.0)
    with _LOCK:
        JOB.update(
            {
                "running": True,
                "prompt": prompt[:140],
                "provider": provider,
                "status": "generating",
                "started_at": time.time(),
                "elapsed_s": 0.0,
                "estimated_total_s": round(est, 1),
                "estimated_remaining_s": round(est, 1),
                "last_error": "",
                "image_url": "",
            }
        )


def update_provider(provider: str) -> None:
    est = _STATS.get(provider, {}).get("avg_s") or _ESTIMATES_S.get(provider, 15.0)
    with _LOCK:
        JOB["provider"] = provider
        JOB["estimated_total_s"] = round(est, 1)


def finish_job(status: str, image_url: str = "", error: str = "") -> None:
    with _LOCK:
        elapsed = round(time.time() - JOB["started_at"], 2) if JOB["started_at"] else 0.0
        JOB.update(
            {
                "running": False,
                "status": status,
                "elapsed_s": elapsed,
                "estimated_remaining_s": 0.0 if status == "done" else None,
                "image_url": image_url,
                "last_error": error,
            }
        )


def cancel_job() -> Dict[str, Any]:
    _CANCEL.set()
    with _LOCK:
        JOB["status"] = "cancelled"
        JOB["running"] = False
        JOB["estimated_remaining_s"] = None
    return get_status()


def is_cancelled() -> bool:
    return _CANCEL.is_set()


def get_status() -> Dict[str, Any]:
    with _LOCK:
        snap = dict(JOB)
        if snap["running"] and snap["started_at"]:
            elapsed = round(time.time() - snap["started_at"], 1)
            snap["elapsed_s"] = elapsed
            rem = snap["estimated_total_s"] - elapsed
            snap["estimated_remaining_s"] = round(max(1.0, rem), 1)
        snap["stats"] = {k: dict(v) for k, v in _STATS.items()}
        snap["free_only"] = True
        return snap


def upscale_image(image_path: str | Path, scale: int = 2) -> Path:
    """Free local high-quality Lanczos upscaling (zero extra ML packages needed)."""
    p = Path(image_path)
    if not p.exists():
        raise FileNotFoundError(f"Image not found: {p}")
    factor = max(2, min(3, int(scale)))
    with Image.open(p) as img:
        new_size = (img.width * factor, img.height * factor)
        up = img.convert("RGB").resize(new_size, Image.Resampling.LANCZOS)
        out_path = p.with_name(f"{p.stem}_x{factor}{p.suffix}")
        up.save(out_path, quality=94)
        return out_path
