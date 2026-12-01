from __future__ import annotations

import heapq
import os
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from .models import ScanItem, ScanResult
from .safety import is_safe_user_path


def scan_user_files(
    root: Path,
    min_size: int = 0,
    older_than_days: int | None = None,
    extensions: set[str] | None = None,
    name_contains: str = "",
    top_n: int | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
    cancel: threading.Event | None = None,
) -> ScanResult:
    root = Path(root).absolute()
    result = ScanResult("user-files")
    cutoff = (
        datetime.now() - timedelta(days=older_than_days) if older_than_days is not None else None
    )
    heap: list[tuple[int, int, ScanItem]] = []
    count = 0
    try:
        for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
            if cancel and cancel.is_set():
                break
            current_path = Path(current)
            dirs[:] = [d for d in dirs if not (current_path / d).is_symlink()]
            for filename in files:
                if cancel and cancel.is_set():
                    break
                path = current_path / filename
                safe, reason = is_safe_user_path(path, root)
                if not safe:
                    result.skipped.append((path, reason))
                    continue
                try:
                    stat = path.stat()
                    mtime = datetime.fromtimestamp(stat.st_mtime)
                    if stat.st_size < min_size or (cutoff and mtime > cutoff):
                        continue
                    if extensions and path.suffix.lower() not in {e.lower() for e in extensions}:
                        continue
                    if name_contains.lower() not in path.name.lower():
                        continue
                    item = ScanItem(path, stat.st_size, mtime, "user-files")
                    result.total_size += item.size
                    count += 1
                    if top_n:
                        record = (item.size, count, item)
                        if len(heap) < top_n:
                            heapq.heappush(heap, record)
                        else:
                            heapq.heappushpop(heap, record)
                    else:
                        result.items.append(item)
                    if progress_cb:
                        progress_cb(count, str(path))
                except OSError as exc:
                    result.skipped.append((path, str(exc)))
    except OSError as exc:
        result.skipped.append((root, str(exc)))
    if top_n:
        result.items = [record[2] for record in sorted(heap, reverse=True)]
    return result
