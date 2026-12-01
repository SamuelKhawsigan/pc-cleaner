from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

DEFAULTS = {
    "mode": "simple",
    "theme": "dark",
    "exclusions": [],
    "min_size": 0,
    "older_than_days": 180,
    "last_scan": {},
}


def settings_path() -> Path:
    return Path(os.environ.get("APPDATA", Path.home() / ".config")) / "PCCleaner" / "settings.json"


def load_settings() -> dict:
    try:
        with settings_path().open(encoding="utf-8") as handle:
            data = json.load(handle)
        return {**DEFAULTS, **data} if isinstance(data, dict) else DEFAULTS.copy()
    except (OSError, json.JSONDecodeError):
        return DEFAULTS.copy()


def save_settings(data: dict) -> None:
    target = settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({**DEFAULTS, **data}, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
