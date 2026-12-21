# ruff: noqa: E501
"""Pack the Ultron source tree into ``installer/ultron-src.zip`` for the Windows installer.

Usage: ``python installer/make_src_zip.py [--out installer/ultron-src.zip] [--build-id SHA]``
Run from anywhere; paths are resolved relative to the ``openultron`` folder.
Heavy / irrelevant folders (node_modules, .venv, tests, docs, Tauri shell, images)
are left out so the embedded archive stays around 20-30 MB.
"""

from __future__ import annotations

import argparse
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INCLUDE_DIRS = ["src", "frontend", "rust", "configs", "scripts", "installer"]
INCLUDE_FILES = [
    "pyproject.toml",
    "uv.lock",
    "README.md",
    "README_AR.md",
    "LICENSE",
    "NOTICE",
    "Start Ultron.cmd",
    "Start Ultron (Arabic).cmd",
    "Start Ultron (English).cmd",
]
EXCLUDE_DIR_NAMES = {
    "node_modules",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "target",
    "src-tauri",  # desktop shell: not needed by the Python/HUD runtime
}
EXCLUDE_FILE_NAMES = {"ultron-src.zip", "tsconfig.tsbuildinfo", ".DS_Store"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".part"}


def should_skip(path: Path) -> bool:
    if path.name in EXCLUDE_FILE_NAMES or path.suffix in EXCLUDE_SUFFIXES:
        return True
    return any(part in EXCLUDE_DIR_NAMES for part in path.relative_to(ROOT).parts[:-1])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "installer" / "ultron-src.zip")
    ap.add_argument("--build-id", default=os.environ.get("GITHUB_SHA", "dev")[:12])
    args = ap.parse_args()

    files: list[Path] = []
    for d in INCLUDE_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and not should_skip(p):
                files.append(p)
    for f in INCLUDE_FILES:
        p = ROOT / f
        if p.exists():
            files.append(p)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, p.relative_to(ROOT).as_posix())
        z.writestr("BUILD_ID", args.build_id + "\n")
    (args.out.parent / "BUILD_ID").write_text(args.build_id + "\n", encoding="utf-8")
    print(
        f"{args.out}: {len(files)} files, {args.out.stat().st_size / (1 << 20):.1f} MB, build {args.build_id}"
    )


if __name__ == "__main__":
    main()
