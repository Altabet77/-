"""Ultron Arabic Standalone Desktop App (Native WebView2 window — Server + Ollama + HUD)."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

os.environ.setdefault("FOR_DISABLE_CONSOLE_CTRL_HANDLER", "1")

ROOT = Path(r"C:\Users\Ziad\AppData\Local\UltronArabic\openultron")
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
CONFIG_DIR = Path.home() / ".openjarvis"
HUD_URL = "http://localhost:5173/ultron"
NOWIN = 0x08000000

SPLASH_HTML = """<!doctype html>
<html dir="rtl" lang="ar">
<head>
<meta charset="utf-8" />
<style>
  html, body {
    margin: 0; height: 100%; background: #0a0a0d; color: #f2f2f7;
    font-family: 'Segoe UI', Tahoma, sans-serif;
    display: flex; align-items: center; justify-content: center; flex-direction: column;
    overflow: hidden;
  }
  .orb {
    width: 96px; height: 96px; border-radius: 50%;
    background: radial-gradient(circle at 35% 35%, #ff6b5e, #d91e18 55%, #3d0505 100%);
    box-shadow: 0 0 42px rgba(255, 59, 46, 0.75), inset 0 0 24px rgba(255, 180, 170, 0.4);
    animation: pulse 1.6s ease-in-out infinite;
    margin-bottom: 26px;
  }
  @keyframes pulse {
    0%, 100% { transform: scale(0.95); opacity: 0.85; }
    50% { transform: scale(1.06); opacity: 1; }
  }
  h1 { margin: 0 0 8px; font-size: 24px; letter-spacing: 2px; color: #ff453a; }
  p { margin: 0; font-size: 14px; color: #a8a8b8; }
</style>
</head>
<body>
  <div class="orb"></div>
  <h1>ULTRON</h1>
  <p id="status">جاري تشغيل الخادم و Ollama والواجهة...</p>
</body>
</html>
"""


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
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


def ensure_services() -> None:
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
        out = open(CONFIG_DIR / "app-server.out.log", "ab")
        err = open(CONFIG_DIR / "app-server.err.log", "ab")
        subprocess.Popen(
            [str(VENV_PY), "-m", "ultron.cli", "serve", "--port", "8000"],
            cwd=ROOT,
            env=clean_env(),
            stdout=out,
            stderr=err,
            creationflags=NOWIN,
        )
    if not port_open(5173) and VENV_PY.exists():
        out = open(CONFIG_DIR / "app-hud.out.log", "ab")
        err = open(CONFIG_DIR / "app-hud.err.log", "ab")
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


def wait_and_load(window) -> None:
    ensure_services()
    for _ in range(90):
        if port_open(8000) and port_open(5173):
            time.sleep(0.5)
            window.load_url(HUD_URL)
            return
        time.sleep(0.5)
    try:
        window.evaluate_js(
            "document.getElementById('status').textContent = 'تعذّر الاتصال بالخادم على المنفذ 8000/5173';"
        )
    except Exception:
        pass


def main() -> None:
    import webview

    window = webview.create_window(
        "Ultron Arabic — ألترون",
        html=SPLASH_HTML,
        width=1280,
        height=820,
        min_size=(900, 620),
        background_color="#0a0a0d",
    )
    threading.Thread(target=wait_and_load, args=(window,), daemon=True).start()
    webview.start(gui="edgechromium", private_mode=False)


if __name__ == "__main__":
    main()
