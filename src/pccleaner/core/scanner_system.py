from __future__ import annotations

import os
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .models import Category, ScanItem, ScanResult
from .safety import is_safe_to_delete


def scan_category(
    category: Category,
    progress_cb: Callable[[int, str], None] | None = None,
    cancel: threading.Event | None = None,
) -> ScanResult:
    result = ScanResult(category.id)
    count = 0
    for root in category.paths():
        if cancel and cancel.is_set():
            break
        if not root.exists():
            continue
        pending = [root]
        while pending:
            current = pending.pop()
            try:
                if current.is_file():
                    entries = [None]
                else:
                    entries = os.scandir(current)
            except OSError as exc:
                result.skipped.append((current, str(exc)))
                continue
            if entries == [None]:
                entry_data = [(current, None)]
            else:
                with entries as iterator:
                    entry_data = [(Path(entry.path), entry) for entry in iterator]
            for path, entry in entry_data:
                if cancel and cancel.is_set():
                    break
                try:
                    if entry is not None and entry.is_dir(follow_symlinks=False):
                        if not path.is_symlink():
                            pending.append(path)
                        continue
                    if entry is not None and not entry.is_file(follow_symlinks=False):
                        continue
                    safe, reason = is_safe_to_delete(path, category)
                    if not safe:
                        result.skipped.append((path, reason))
                        continue
                    stat = path.stat() if entry is None else entry.stat(follow_symlinks=False)
                    item = ScanItem(
                        path, stat.st_size, datetime.fromtimestamp(stat.st_mtime), category.id
                    )
                    result.items.append(item)
                    result.total_size += item.size
                    count += 1
                    if progress_cb:
                        progress_cb(count, str(path))
                except OSError as exc:
                    result.skipped.append((path, str(exc)))
    return result
