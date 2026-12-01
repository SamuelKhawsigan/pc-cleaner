from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path


def log_path() -> Path:
    directory = Path(os.environ.get("APPDATA", Path.home() / ".config")) / "PCCleaner" / "logs"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{datetime.now():%Y-%m-%d}.jsonl"


def write_action(path: Path, size: int, method: str, success: bool, reason: str = "") -> None:
    record = {
        "timestamp": datetime.now().isoformat(),
        "path": str(path),
        "size": size,
        "method": method,
        "success": success,
        "reason": reason,
    }
    with log_path().open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
