"""Paths for persistent Samir data.

Desktop builds point SAMIR_DATA_DIR at Electron's per-user writable app-data
folder; development retains the historical core_server/data location.
"""
import os
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(os.environ.get("SAMIR_DATA_DIR", str(CORE_DIR / "data"))).expanduser()


def data_path(*parts: str) -> Path:
    """Resolve a path under Samir's writable data directory."""
    return DATA_DIR.joinpath(*parts)


def env_file_path() -> Path:
    """Return the user-writable environment/config file path."""
    return Path(os.environ.get("SAMIR_ENV_FILE", str(CORE_DIR / ".env"))).expanduser()
