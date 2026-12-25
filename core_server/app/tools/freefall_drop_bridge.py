"""
Bridge between Samir AI and the native Rust Freefall Drop Windows Companion
(`D:\\سمير\\freefall_windows_companion\\target\\release\\freefall-drop-windows.exe`).

Communicates with the Rust companion's local control API on http://127.0.0.1:8766
so Samir flies the exact macOS-style Freefall Drop (quadratic Bezier arc, tilt,
fading trail, listening rings, thinking shimmer, done burst) over the desktop.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("samir.tools.freefall_drop_bridge")

_COMPANION_URL = os.getenv("FREEFALL_DROP_URL", "http://127.0.0.1:8766")
_EXE_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent
    / "freefall_windows_companion"
    / "target"
    / "release"
    / "freefall-drop-windows.exe"
)
_PROC: Optional[subprocess.Popen] = None


def _http_json(method: str, path: str, payload: Optional[Dict[str, Any]] = None, timeout_s: float = 0.35) -> Optional[Dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"{_COMPANION_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            return json.loads(raw) if raw else {"ok": True}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def is_available() -> bool:
    return _EXE_PATH.exists()


def is_running() -> bool:
    res = _http_json("GET", "/status", timeout_s=0.25)
    return bool(res and res.get("ok"))


def ensure_started() -> bool:
    global _PROC
    if is_running():
        return True
    if not _EXE_PATH.exists():
        return False
    try:
        _PROC = subprocess.Popen(
            [str(_EXE_PATH)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        for _ in range(12):
            time.sleep(0.15)
            if is_running():
                return True
    except Exception as exc:
        logger.debug("Failed launching Rust Freefall Drop companion: %s", exc)
    return False


def show(state: str = "working") -> bool:
    if not ensure_started():
        return False
    return bool(_http_json("POST", "/state", {"state": state}))


def hide() -> bool:
    if not is_running():
        return False
    return bool(_http_json("POST", "/hide", {}))


def fly(x: float, y: float, state: Optional[str] = None) -> bool:
    if not ensure_started():
        return False
    payload: Dict[str, Any] = {"x": float(x), "y": float(y)}
    if state:
        payload["state"] = state
    return bool(_http_json("POST", "/fly", payload))


def set_state(state: str, mic_level: Optional[float] = None) -> bool:
    if not ensure_started():
        return False
    payload: Dict[str, Any] = {"state": state}
    if mic_level is not None:
        payload["mic_level"] = float(mic_level)
    return bool(_http_json("POST", "/state", payload))


def stop() -> bool:
    ok = bool(_http_json("POST", "/quit", {}))
    return ok


def status() -> Dict[str, Any]:
    live = _http_json("GET", "/status", timeout_s=0.3)
    return {
        "exe_exists": _EXE_PATH.exists(),
        "exe_path": str(_EXE_PATH),
        "running": bool(live and live.get("ok")),
        "url": _COMPANION_URL,
        "live": live,
    }
