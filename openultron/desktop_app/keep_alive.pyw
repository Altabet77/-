"""Ultron Arabic Keep-Alive Watchdog — keeps Ollama (:11434), API (:8000), and HUD (:5173) alive."""

from __future__ import annotations

import ctypes
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

os.environ.setdefault("FOR_DISABLE_CONSOLE_CTRL_HANDLER", "1")

ROOT = Path(r"C:\Users\Ziad\AppData\Local\UltronArabic\openultron")
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
CONFIG_DIR = Path.home() / ".openjarvis"
NOWIN = 0x08000000


def single_instance() -> bool:
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\UltronArabicKeepAlive")
    return ctypes.windll.kernel32.GetLastError() != 183


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def find_ollama() -> str | None:
    p = shutil.which("ollama")
    if p:
        return p
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return str(cand) if cand.exists() else None


def clean_env() -> dict[str, str]:
    env = os.environ.copy()
    env["ULTRON_LANG"] = "ar"
    env["ULTRON_PROVIDER"] = "gemini"
    env["ULTRON_BRAIN_MODEL"] = "gemini-3.5-flash-lite"
    env["OMNIROUTE_LOCAL_FALLBACK"] = "qwen3.5:4b"
    env["FOR_DISABLE_CONSOLE_CTRL_HANDLER"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("TCL_LIBRARY", None)
    env.pop("TK_LIBRARY", None)
    return env


def ensure_all() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not port_open(11434):
        exe = find_ollama()
        if exe:
            try:
                subprocess.Popen(
                    [exe, "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=NOWIN,
                )
            except Exception:
                pass
    if not port_open(8000) and VENV_PY.exists():
        out = open(CONFIG_DIR / "keepalive-server.out.log", "ab")
        err = open(CONFIG_DIR / "keepalive-server.err.log", "ab")
        subprocess.Popen(
            [str(VENV_PY), "-m", "ultron.cli", "serve", "--port", "8000"],
            cwd=ROOT,
            env=clean_env(),
            stdout=out,
            stderr=err,
            creationflags=NOWIN,
        )
    if not port_open(5173) and VENV_PY.exists():
        out = open(CONFIG_DIR / "keepalive-hud.out.log", "ab")
        err = open(CONFIG_DIR / "keepalive-hud.err.log", "ab")
        subprocess.Popen(
            [
                str(VENV_PY),
                "-m",
                "ultron.cli",
                "gui",
                "--no-browser",
                "--no-server",
                "--api-port",
                "8000",
                "--frontend-port",
                "5173",
            ],
            cwd=ROOT,
            env=clean_env(),
            stdout=out,
            stderr=err,
            creationflags=NOWIN,
        )


def main() -> None:
    if not single_instance():
        return
    # Wait briefly between checks; restart any service that drops immediately.
    while True:
        try:
            ensure_all()
        except Exception:
            pass
        time.sleep(5)


if __name__ == "__main__":
    main()
