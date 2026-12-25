"""
Bridge to the standalone official Freefall Windows app (`walidboulanouar/freefall` v0.3.1).
Lets Samir detect, launch/stop `freefall serve`, and dispatch tasks to `freefall-windows.exe`
while syncing with Samir's visible Freefall-style companion cursor overlay.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Optional

from app.tools import pilot_cursor

logger = logging.getLogger("samir.tools.freefall_app")

_BRAIN_PROC: Optional[subprocess.Popen] = None
_DEFAULT_BRAIN_URL = os.getenv("FREEFALL_BRAIN_URL", "ws://127.0.0.1:8765/v1/session")

_PROJECT_FREEFALL_DIR = Path(__file__).resolve().parent.parent.parent.parent / "tools" / "freefall" / "PFiles64" / "Freefall"

_CANDIDATE_DIRS = [
    _PROJECT_FREEFALL_DIR / "bin",
    _PROJECT_FREEFALL_DIR,
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Freefall" / "bin",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Freefall" / "bin",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Freefall" / "bin",
]


def _find_binary(name: str) -> Optional[Path]:
    hit = shutil.which(name)
    if hit:
        return Path(hit)
    for d in _CANDIDATE_DIRS:
        for cand_name in (name, f"{name}.exe", f"{name}.cmd"):
            cand = d / cand_name
            if cand.exists():
                return cand
    return None


def find_freefall_binaries() -> Dict[str, Optional[str]]:
    win_cli = _find_binary("freefall-windows.exe") or _find_binary("freefall-windows")
    py_cli = _find_binary("freefall.cmd") or _find_binary("freefall.exe") or _find_binary("freefall")
    return {
        "freefall_windows": str(win_cli) if win_cli else None,
        "freefall_cli": str(py_cli) if py_cli else None,
    }


def is_brain_running() -> bool:
    return bool(_BRAIN_PROC is not None and _BRAIN_PROC.poll() is None)


def get_app_status() -> Dict[str, Any]:
    bins = find_freefall_binaries()
    return {
        "installed": bool(bins["freefall_windows"] or bins["freefall_cli"]),
        "freefall_windows": bins["freefall_windows"],
        "freefall_cli": bins["freefall_cli"],
        "brain_running": is_brain_running(),
        "brain_url": _DEFAULT_BRAIN_URL,
    }


def start_brain(provider: str = "fake:demo", host: str = "127.0.0.1", port: int = 8765) -> Dict[str, Any]:
    global _BRAIN_PROC
    if is_brain_running():
        return {"ok": True, "already_running": True, "brain_url": f"ws://{host}:{port}/v1/session"}

    bins = find_freefall_binaries()
    cli = bins["freefall_cli"]
    if not cli:
        return {
            "ok": False,
            "error": "تطبيق Freefall غير مثبّت بعد أو غير موجود في PATH.",
        }

    cmd = [cli, "brain", "--provider", provider, "--decider", "local", "--host", host, "--port", str(port)]
    if cli.lower().endswith(".cmd"):
        cmd = ["cmd.exe", "/c", cli, "brain", "--provider", provider, "--decider", "local", "--host", host, "--port", str(port)]
    try:
        _BRAIN_PROC = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        time.sleep(1.5)
        if _BRAIN_PROC.poll() is not None:
            return {"ok": False, "error": "توقف Freefall brain مباشرة بعد التشغيل."}
        pilot_cursor.show(label="Freefall • متصل", color="#00d4ff")
        pilot_cursor.pulse(label="Freefall • جاهز", color="#2ecc71")
        return {
            "ok": True,
            "pid": _BRAIN_PROC.pid,
            "provider": provider,
            "brain_url": f"ws://{host}:{port}/v1/session",
        }
    except Exception as exc:
        logger.exception("Failed starting Freefall brain")
        return {"ok": False, "error": str(exc)}


def stop_brain() -> Dict[str, Any]:
    global _BRAIN_PROC
    if _BRAIN_PROC is not None and _BRAIN_PROC.poll() is None:
        _BRAIN_PROC.terminate()
        try:
            _BRAIN_PROC.wait(timeout=4.0)
        except Exception:
            _BRAIN_PROC.kill()
    _BRAIN_PROC = None
    return {"ok": True, "brain_running": False}


def run_task(
    text: str,
    mode: str = "dry-run",
    private_app: Optional[str] = None,
    fake: bool = False,
    seconds: int = 30,
) -> Dict[str, Any]:
    bins = find_freefall_binaries()
    exe = bins["freefall_windows"]
    if not exe:
        return {"ok": False, "error": "ملف freefall-windows.exe غير مثبّت."}

    cmd = [exe, "--brain", _DEFAULT_BRAIN_URL, "--mode", mode, "--text", text, "--seconds", str(seconds)]
    if fake:
        cmd.append("--fake")
    if private_app:
        cmd.extend(["--private", private_app])

    pilot_cursor.show(label="Freefall • ينفّذ", color="#00d4ff")
    pilot_cursor.pulse(label=text[:18], color="#00d4ff")
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(10, seconds + 10),
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[-2000:],
            "stderr": (proc.stderr or "")[-1000:],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "انتهت مهلة تنفيذ مهمة Freefall."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
