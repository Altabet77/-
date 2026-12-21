# ruff: noqa: E501
"""Ultron (Arabic) — Windows one-file installer / launcher.

This small program is compiled to ``Ultron-Arabic-Setup.exe`` with PyInstaller
(see ``.github/workflows/build-ultron-arabic-exe.yml``).  The Ultron source tree
(``ultron-src.zip``) is embedded in the executable.  On first run it:

1. extracts the source to ``%LOCALAPPDATA%\\UltronArabic\\openultron``,
2. downloads ``uv`` and lets it install Python 3.12 + all Python packages,
3. uses the system Node.js (>= 22) or downloads a portable copy, and installs
   the HUD front-end dependencies,
4. installs OmniRoute (the free model router) when possible,
5. creates a desktop shortcut and a keys file template, then launches Ultron
   in Arabic.

Later runs detect the finished installation and simply launch Ultron.

Only the Python standard library is used so the PyInstaller bundle stays tiny
and dependable.  ``--unattended --dir X --no-launch`` is used by CI to exercise
the whole installation on a Windows runner.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import traceback
import urllib.request
import zipfile
from pathlib import Path

APP_NAME = "Ultron (Arabic)"
UV_URL = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
NODE_INDEX = "https://nodejs.org/dist/index.json"
NODE_FALLBACK = "v22.22.0"
NODE_MAJOR = 22
PYTHON_VERSION = os.environ.get("ULTRON_SETUP_PYTHON", "3.12")
UV_EXTRAS = ["desktop", "ultron-desktop", "browser", "inference-cloud"]
NPM_MIN = (11, 19, 0)  # frontend/.npmrc has engine-strict=true

IS_WIN = os.name == "nt"
NOWIN = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW


# ---------------------------------------------------------------- helpers ---


def resource(name: str) -> Path:
    """Path of a file bundled next to the script / inside the PyInstaller exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def default_install_dir() -> Path:
    if IS_WIN:
        return (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            / "UltronArabic"
        )
    return Path.home() / ".local" / "share" / "UltronArabic"


def config_dir() -> Path:
    env_home = os.environ.get("OPENJARVIS_HOME")
    if env_home:
        return Path(env_home).expanduser()
    return Path.home() / ".openjarvis"


class Reporter:
    """Collects log lines + progress; the GUI (or the console) drains the queue."""

    def __init__(self, logfile: Path | None = None) -> None:
        self.q: queue.Queue[tuple[str, object]] = queue.Queue()
        self.logfile = logfile
        if logfile is not None:
            try:
                logfile.parent.mkdir(parents=True, exist_ok=True)
                logfile.write_text("", encoding="utf-8")
            except OSError:
                self.logfile = None

    def log(self, msg: str) -> None:
        self.q.put(("log", msg))
        if self.logfile is not None:
            try:
                with open(self.logfile, "a", encoding="utf-8") as f:
                    f.write(msg + "\n")
            except OSError:
                pass

    def step(self, title: str, done: int, total: int) -> None:
        self.q.put(("step", (title, done, total)))

    def finished(self, ok: bool, msg: str) -> None:
        self.q.put(("done", (ok, msg)))


def run(
    cmd: list[str],
    rep: Reporter,
    cwd: Path | None = None,
    env: dict | None = None,
    check: bool = True,
) -> int:
    rep.log("> " + " ".join(str(c) for c in cmd))
    proc = subprocess.Popen(  # noqa: S603 - fixed commands assembled by this installer
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NOWIN,
    )
    assert proc.stdout is not None
    tail: list[str] = []
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            rep.log("  " + line)
            tail.append(line)
            del tail[:-15]
    code = proc.wait()
    if check and code != 0:
        shown = " ".join(str(c) for c in cmd[:3])
        raise RuntimeError(f"الأمر فشل (رمز {code}): {shown}\n" + "\n".join(tail))
    return code


def download(url: str, dest: Path, rep: Reporter) -> None:
    rep.log(f"تنزيل {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "UltronArabicSetup/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:  # noqa: S310 - https URLs only
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        last = -1
        while True:
            chunk = r.read(1 << 18)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                pct = got * 100 // total
                if pct // 10 != last:
                    last = pct // 10
                    rep.log(f"  {pct}% ({got // (1 << 20)} MB)")
    tmp.replace(dest)


def which(*names: str) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def version_tuple(text: str) -> tuple[int, ...]:
    text = text.strip().lstrip("v")
    out = []
    for part in text.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if not digits:
            break
        out.append(int(digits))
    return tuple(out)


# ---------------------------------------------------------------- install ---


class Installer:
    def __init__(
        self,
        install_dir: Path,
        rep: Reporter,
        *,
        skip_omniroute: bool = False,
        offline_node: bool = False,
        portable_node: bool = False,
    ):
        self.dir = install_dir
        self.rep = rep
        self.root = install_dir / "openultron"  # ROOT of the Ultron source tree
        self.tools = install_dir / "tools"
        self.skip_omniroute = skip_omniroute
        self.offline_node = offline_node
        self.portable_node = (
            portable_node  # ignore the system Node.js (CI exercises the download path)
        )
        self.node_dir: Path | None = None  # portable node when the system has none
        self.env = dict(os.environ)
        self.env.setdefault("SETUPTOOLS_SCM_PRETEND_VERSION", "1.0.0")
        self.env.setdefault("UV_PYTHON_PREFERENCE", "managed")
        self.env.setdefault("UV_LINK_MODE", "copy")
        self.env.setdefault("PYTHONUTF8", "1")

    # -- state -------------------------------------------------------------
    @property
    def build_id(self) -> str:
        try:
            return resource("BUILD_ID").read_text(encoding="utf-8").strip()
        except OSError:
            return "dev"

    @property
    def marker(self) -> Path:
        return self.dir / "installed.json"

    def is_installed(self) -> bool:
        try:
            info = json.loads(self.marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return (
            info.get("build_id") == self.build_id
            and (self.root / ".venv" / "Scripts" / "pythonw.exe").exists()
            and (self.root / "frontend" / "node_modules").exists()
        )

    def launcher(self) -> Path:
        return self.dir / "Ultron (Arabic).cmd"

    # -- steps -------------------------------------------------------------
    def install(self) -> None:
        steps = [
            ("استخراج ملفات ألترون", self.extract_source),
            ("تجهيز uv وPython", self.setup_uv),
            ("تثبيت حزم Python (قد يستغرق عدة دقائق)", self.sync_python),
            ("تجهيز Node.js", self.setup_node),
            ("تثبيت واجهة ألترون (npm)", self.install_frontend),
            ("تثبيت موجّه النماذج المجاني OmniRoute", self.install_omniroute),
            ("إنشاء الاختصارات وملف المفاتيح", self.finish),
        ]
        for i, (title, fn) in enumerate(steps):
            self.rep.step(title, i, len(steps))
            self.rep.log("")
            self.rep.log(f"=== {title} ===")
            fn()
        self.rep.step("اكتمل التثبيت", len(steps), len(steps))

    def stop_running(self) -> None:
        """Stop a running Ultron (orb, server, HUD) from this install so the update takes effect."""
        if not IS_WIN or not self.root.exists():
            return
        self.rep.log("إيقاف ألترون إن كان يعمل…")
        needle = str(self.root).replace("'", "''")
        script = (
            "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*"
            + needle
            + "*' -and $_.ProcessId -ne "
            + str(os.getpid())
            + " } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        try:
            run(
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    script,
                ],
                self.rep,
                env=self.env,
                check=False,
            )
        except OSError as e:
            self.rep.log(f"تعذّر إيقاف العمليات: {e}")

    def extract_source(self) -> None:
        src_zip = resource("ultron-src.zip")
        if not src_zip.exists():
            raise RuntimeError(f"ملف المصدر غير موجود: {src_zip}")
        self.stop_running()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.root.mkdir(parents=True, exist_ok=True)
        # Refresh the source files but keep .venv / node_modules from a previous install.
        with zipfile.ZipFile(src_zip) as z:
            names = z.namelist()
            self.rep.log(f"استخراج {len(names)} ملفًا إلى {self.root}")
            z.extractall(self.root)
        self.rep.log("تم.")

    def setup_uv(self) -> None:
        self.uv = self.tools / "uv.exe" if IS_WIN else Path(which("uv") or "uv")
        if IS_WIN and not self.uv.exists():
            system_uv = which("uv.exe", "uv")
            if system_uv:
                self.uv = Path(system_uv)
                self.rep.log(f"استخدام uv الموجود: {self.uv}")
            else:
                zip_path = self.tools / "uv.zip"
                download(UV_URL, zip_path, self.rep)
                with zipfile.ZipFile(zip_path) as z:
                    z.extractall(self.tools)
                zip_path.unlink(missing_ok=True)
        run([self.uv, "--version"], self.rep, env=self.env)
        if self.env.get("UV_PYTHON_PREFERENCE") == "managed":
            self.rep.log(f"تنزيل Python {PYTHON_VERSION} (إن لم يكن موجودًا)…")
            run([self.uv, "python", "install", PYTHON_VERSION], self.rep, env=self.env)

    def sync_python(self) -> None:
        cmd = [self.uv, "sync", "--python", PYTHON_VERSION, "--no-dev"]
        for extra in UV_EXTRAS:
            cmd += ["--extra", extra]
        run(cmd, self.rep, cwd=self.root, env=self.env)
        py = self.root / ".venv" / ("Scripts" if IS_WIN else "bin") / "python.exe"
        if not IS_WIN:
            py = py.with_suffix("")
        run(
            [
                py,
                "-c",
                "import ultron, ultron.i18n; print('ultron', ultron.__version__ if hasattr(ultron, '__version__') else 'ok')",
            ],
            self.rep,
            cwd=self.root,
            env=self.env,
        )

    def _node_ok(self, node: str) -> bool:
        try:
            out = subprocess.run(
                [node, "--version"],
                capture_output=True,
                text=True,
                timeout=20,
                creationflags=NOWIN,
            ).stdout  # noqa: S603
        except (OSError, subprocess.SubprocessError):
            return False
        v = version_tuple(out)
        self.rep.log(f"Node.js الموجود: {out.strip()}")
        return bool(v) and v[0] >= NODE_MAJOR

    def setup_node(self) -> None:
        node = None if self.portable_node else which("node.exe", "node")
        if node and self._node_ok(node):
            self.rep.log("سيُستخدم Node.js المثبّت على الجهاز.")
            return
        portable = self.tools / "node"
        if not (portable / ("node.exe" if IS_WIN else "bin/node")).exists():
            if self.offline_node:
                raise RuntimeError("Node.js 22 غير موجود ولا يمكن تنزيله في هذا الوضع.")
            version = NODE_FALLBACK
            try:
                with urllib.request.urlopen(NODE_INDEX, timeout=60) as r:  # noqa: S310
                    for entry in json.load(r):
                        if entry.get("version", "").startswith(f"v{NODE_MAJOR}."):
                            version = entry["version"]
                            break
            except Exception as e:  # noqa: BLE001 - fall back to a known version
                self.rep.log(f"تعذّر قراءة قائمة إصدارات Node ({e}); سيُستخدم {version}")
            name = f"node-{version}-win-x64"
            zip_path = self.tools / f"{name}.zip"
            download(
                f"https://nodejs.org/dist/{version}/{name}.zip", zip_path, self.rep
            )
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(self.tools)
            zip_path.unlink(missing_ok=True)
            if portable.exists():
                shutil.rmtree(portable)
            (self.tools / name).rename(portable)
        self.node_dir = portable
        self.env["PATH"] = str(portable) + os.pathsep + self.env.get("PATH", "")
        self.rep.log(f"Node.js محمول في {portable}")

    def _npm(self) -> str:
        if self.node_dir:
            return str(self.node_dir / ("npm.cmd" if IS_WIN else "bin/npm"))
        return which("npm.cmd", "npm") or "npm"

    def install_frontend(self) -> None:
        npm = self._npm()
        frontend = self.root / "frontend"
        run([npm, "--version"], self.rep, env=self.env)
        run(
            [
                npm,
                "install",
                "--no-audit",
                "--no-fund",
                "--engine-strict=false",
                "--loglevel=error",
            ],
            self.rep,
            cwd=frontend,
            env=self.env,
        )

    def install_omniroute(self) -> None:
        if self.skip_omniroute:
            self.rep.log("تم التخطي.")
            return
        npm = self._npm()
        appdata_npm = Path(os.environ.get("APPDATA", "")) / "npm"
        if (appdata_npm / "omniroute.cmd").exists():
            self.rep.log("OmniRoute مثبّت بالفعل.")
            return
        cmd = [
            npm,
            "install",
            "-g",
            "omniroute",
            "--no-audit",
            "--no-fund",
            "--loglevel=error",
        ]
        if self.node_dir:  # ultron_desktop looks for %APPDATA%\npm\omniroute.cmd
            cmd += ["--prefix", str(appdata_npm)]
        try:
            run(cmd, self.rep, env=self.env)
        except (
            RuntimeError
        ) as e:  # optional: Ultron still works with Ollama / direct providers
            self.rep.log(f"تعذّر تثبيت OmniRoute (اختياري): {e}")

    def finish(self) -> None:
        # Launcher: puts the portable Node on PATH, then runs the Arabic start script.
        lines = ["@echo off", "chcp 65001 >nul"]
        if self.node_dir:
            lines.append(f'set "PATH={self.node_dir};%PATH%"')
        lines += [
            f'cd /d "{self.root}"',
            'call "Start Ultron (Arabic).cmd"',
        ]
        self.launcher().write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")

        keys = config_dir() / "cloud-keys.env"
        if not keys.exists():
            keys.parent.mkdir(parents=True, exist_ok=True)
            keys.write_text(
                "# مفاتيح ألترون — يُقرأ هذا الملف عند التشغيل ولا يُرسل لأي مكان.\n"
                "# احصل على مفتاح مجاني من https://build.nvidia.com (يبدأ بـ nvapi-)\n"
                "NVIDIA_API_KEY=\n"
                "OPENROUTER_API_KEY=\n"
                "# أو استخدم مزوّدًا مباشرة: ULTRON_PROVIDER=gemini مع GEMINI_API_KEY=...\n"
                "# ULTRON_PROVIDER=\n"
                "# GEMINI_API_KEY=\n"
                "# اسمك (اختياري)\n"
                "ULTRON_CREATOR=\n",
                encoding="utf-8",
            )
            self.rep.log(f"أُنشئ ملف المفاتيح: {keys}")

        if IS_WIN:
            self._desktop_shortcut()
        self.marker.write_text(
            json.dumps(
                {
                    "build_id": self.build_id,
                    "root": str(self.root),
                    "node": str(self.node_dir or "system"),
                },
                indent=1,
            ),
            encoding="utf-8",
        )

    def _desktop_shortcut(self) -> None:
        icon = self.root / "installer" / "ultron.ico"
        ps1 = self.dir / "make-shortcut.ps1"
        ps1.write_text(
            "$ws = New-Object -ComObject WScript.Shell\n"
            "$desktop = [Environment]::GetFolderPath('Desktop')\n"
            f"$s = $ws.CreateShortcut((Join-Path $desktop 'Ultron (Arabic).lnk'))\n"
            f"$s.TargetPath = '{self.launcher()}'\n"
            f"$s.WorkingDirectory = '{self.root}'\n"
            f"$s.IconLocation = '{icon}'\n"
            "$s.Description = 'Ultron - Arabic voice assistant'\n"
            "$s.Save()\n",
            encoding="utf-8-sig",
        )
        try:
            run(
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ps1),
                ],
                self.rep,
                env=self.env,
            )
            self.rep.log("أُنشئ اختصار على سطح المكتب: Ultron (Arabic)")
        except RuntimeError as e:
            self.rep.log(f"تعذّر إنشاء الاختصار: {e}")

    # -- launch ------------------------------------------------------------
    def launch(self) -> None:
        if not IS_WIN:
            self.rep.log("التشغيل متاح على ويندوز فقط.")
            return
        self.rep.log("تشغيل ألترون…")
        subprocess.Popen(  # noqa: S603
            ["cmd", "/c", str(self.launcher())],
            cwd=str(self.root),
            creationflags=NOWIN | 0x00000008,  # DETACHED_PROCESS
            close_fds=True,
        )


# -------------------------------------------------------------------- GUI ---


def run_gui(install_dir: Path, *, skip_omniroute: bool, no_launch: bool) -> int:
    import tkinter as tk
    from tkinter import scrolledtext, ttk

    rep = Reporter(install_dir / "setup.log")
    inst = Installer(install_dir, rep, skip_omniroute=skip_omniroute)

    win = tk.Tk()
    win.title("ألترون بالعربية — التثبيت والتشغيل")
    win.geometry("760x520")
    win.minsize(600, 400)
    try:
        win.iconbitmap(str(resource("ultron.ico")))
    except Exception:  # noqa: BLE001 - icon is cosmetic
        pass

    head = ttk.Label(
        win,
        text="ألترون بالعربية",
        font=("Segoe UI", 18, "bold"),
        anchor="e",
        justify="right",
    )
    head.pack(fill="x", padx=16, pady=(14, 2))
    sub = ttk.Label(
        win,
        text="مساعد صوتي يرد بالعربية ويتحكم بجهازك. التثبيت الأول ينزّل Python وNode.js والحزم (قد يستغرق 5–15 دقيقة حسب سرعة الإنترنت).",
        anchor="e",
        justify="right",
        wraplength=720,
    )
    sub.pack(fill="x", padx=16)
    status = ttk.Label(win, text="", anchor="e", justify="right", font=("Segoe UI", 11))
    status.pack(fill="x", padx=16, pady=(10, 2))
    bar = ttk.Progressbar(win, mode="determinate", maximum=100)
    bar.pack(fill="x", padx=16)
    log = scrolledtext.ScrolledText(
        win, height=14, font=("Consolas", 9), state="disabled"
    )
    log.pack(fill="both", expand=True, padx=16, pady=10)
    btn_row = ttk.Frame(win)
    btn_row.pack(fill="x", padx=16, pady=(0, 12))
    close_btn = ttk.Button(btn_row, text="إغلاق", command=win.destroy, state="disabled")
    close_btn.pack(side="right")
    folder_btn = ttk.Button(
        btn_row,
        text="فتح مجلد التثبيت",
        command=lambda: os.startfile(str(install_dir)) if IS_WIN else None,
    )  # type: ignore[attr-defined]
    folder_btn.pack(side="right", padx=8)

    def append(msg: str) -> None:
        log.configure(state="normal")
        log.insert("end", msg + "\n")
        log.see("end")
        log.configure(state="disabled")

    def work() -> None:
        try:
            if inst.is_installed():
                rep.log("ألترون مثبّت بالفعل — جارٍ التشغيل.")
                rep.step("تشغيل ألترون", 1, 1)
            else:
                inst.install()
            if not no_launch:
                inst.launch()
                rep.finished(
                    True,
                    "تم! ألترون يعمل الآن (ابحث عن الكرة الحمراء وأيقونة الدرج بجانب الساعة). أضف مفتاح NVIDIA في ملف cloud-keys.env للردود السحابية المجانية.",
                )
            else:
                rep.finished(True, "اكتمل التثبيت.")
        except Exception as e:  # noqa: BLE001 - shown to the user
            rep.log(traceback.format_exc())
            rep.finished(False, f"فشل التثبيت: {e}")

    def pump() -> None:
        try:
            while True:
                kind, payload = rep.q.get_nowait()
                if kind == "log":
                    append(str(payload))
                elif kind == "step":
                    title, done, total = payload  # type: ignore[misc]
                    status.configure(text=f"{title}  ({done}/{total})")
                    bar.configure(value=done * 100 / max(total, 1))
                elif kind == "done":
                    ok, msg = payload  # type: ignore[misc]
                    status.configure(
                        text=msg, foreground="#1b7f3b" if ok else "#b00020"
                    )
                    bar.configure(value=100 if ok else bar["value"])
                    close_btn.configure(state="normal")
                    append(msg)
                    if ok and not no_launch:
                        win.after(8000, win.destroy)
        except queue.Empty:
            pass
        win.after(100, pump)

    threading.Thread(target=work, daemon=True).start()
    win.after(100, pump)
    win.mainloop()
    return 0


def _say(text: str) -> None:
    """print() that survives cp1252 consoles (Arabic text) and windowed builds."""
    out = sys.stdout
    if out is None:
        return
    try:
        out.write(text + "\n")
    except UnicodeEncodeError:
        enc = getattr(out, "encoding", None) or "ascii"
        out.write(text.encode(enc, "replace").decode(enc, "replace") + "\n")
    try:
        out.flush()
    except OSError:
        pass


def run_console(
    install_dir: Path,
    *,
    skip_omniroute: bool,
    no_launch: bool,
    force: bool,
    portable_node: bool,
    extract_only: bool,
) -> int:
    rep = Reporter(install_dir / "setup.log")
    inst = Installer(
        install_dir, rep, skip_omniroute=skip_omniroute, portable_node=portable_node
    )

    def drain() -> tuple[bool, str] | None:
        result = None
        while True:
            try:
                kind, payload = rep.q.get_nowait()
            except queue.Empty:
                return result
            if kind == "log":
                _say(str(payload))
            elif kind == "step":
                title, done, total = payload  # type: ignore[misc]
                _say(f"[{done}/{total}] {title}")
            elif kind == "done":
                result = payload  # type: ignore[assignment]

    try:
        if extract_only:
            inst.extract_source()
        elif inst.is_installed() and not force:
            rep.log("already installed")
        else:
            inst.install()
        if not no_launch and not extract_only:
            inst.launch()
        drain()
        return 0
    except Exception as e:  # noqa: BLE001
        rep.log("FAILED: " + str(e))
        rep.log(traceback.format_exc())
        drain()
        return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=APP_NAME + " installer")
    ap.add_argument(
        "--dir", type=Path, default=default_install_dir(), help="installation folder"
    )
    ap.add_argument(
        "--unattended",
        action="store_true",
        help="no window; print progress to the console",
    )
    ap.add_argument("--no-launch", action="store_true", help="install only")
    ap.add_argument(
        "--skip-omniroute",
        action="store_true",
        help="do not install the OmniRoute model router",
    )
    ap.add_argument("--force", action="store_true", help="reinstall even if up to date")
    ap.add_argument(
        "--portable-node",
        action="store_true",
        help="always download a portable Node.js",
    )
    ap.add_argument(
        "--extract-only",
        action="store_true",
        help="only unpack the bundled source (CI smoke test)",
    )
    args = ap.parse_args(argv)
    if args.unattended or args.extract_only or not IS_WIN:
        return run_console(
            args.dir,
            skip_omniroute=args.skip_omniroute,
            no_launch=args.no_launch,
            force=args.force,
            portable_node=args.portable_node,
            extract_only=args.extract_only,
        )
    return run_gui(
        args.dir, skip_omniroute=args.skip_omniroute, no_launch=args.no_launch
    )


def _crash_log(text: str) -> None:
    try:
        path = Path(os.environ.get("TEMP", ".")) / "UltronArabicSetup-crash.log"
        path.write_text(text, encoding="utf-8")
    except OSError:
        pass


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit as e:  # argparse --help / bad args
        code = int(e.code or 0) if not isinstance(e.code, str) else 2
    except BaseException:  # noqa: BLE001 - last resort: log, never block on a dialog
        _crash_log(traceback.format_exc())
        code = 1
    os._exit(code)
