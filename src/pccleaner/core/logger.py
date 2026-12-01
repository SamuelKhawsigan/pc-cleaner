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


def recent_actions(limit: int = 100) -> list[dict]:
    """Read recent cleanup actions without failing on damaged log lines."""
    records = []
    directory = log_path().parent
    for path in sorted(directory.glob("*.jsonl"), reverse=True):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
                if len(records) >= limit:
                    return records
    return records
