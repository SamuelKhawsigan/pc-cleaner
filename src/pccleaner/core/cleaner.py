from __future__ import annotations

import os
import shutil
import threading
from pathlib import Path
from typing import Callable, Iterable

from send2trash import send2trash

from .logger import write_action
from .models import Category, CleanResult, ScanItem
from .safety import is_safe_to_delete


def clean(
    items: Iterable[ScanItem],
    category: Category,
    dry_run: bool = True,
    progress_cb: Callable[[int, str], None] | None = None,
    cancel: threading.Event | None = None,
) -> CleanResult:
    result = CleanResult(dry_run=dry_run)
    for index, item in enumerate(items, 1):
        if cancel and cancel.is_set():
            break
        try:
            safe, reason = is_safe_to_delete(item.path, category)
            if not safe:
                result.failed.append((item.path, reason))
                write_action(item.path, item.size, "blocked", False, reason)
                continue
            if dry_run:
                result.freed_bytes += item.size
                result.deleted_count += 1
            else:
                if item.path.is_dir():
                    shutil.rmtree(item.path)
                else:
                    os.remove(item.path)
                result.freed_bytes += item.size
                result.deleted_count += 1
            write_action(item.path, item.size, "permanent", True if not dry_run else True, "dry-run" if dry_run else "")
        except (OSError, PermissionError) as exc:
            result.failed.append((item.path, str(exc)))
            write_action(item.path, item.size, "permanent", False, str(exc))
        if progress_cb:
            progress_cb(index, str(item.path))
    return result


def recycle_user_files(items: Iterable[ScanItem], dry_run: bool = True) -> CleanResult:
    result = CleanResult(dry_run=dry_run)
    for item in items:
        try:
            if not dry_run:
                send2trash(str(item.path))
            result.freed_bytes += item.size
            result.deleted_count += 1
            write_action(item.path, item.size, "recycle-bin", True, "dry-run" if dry_run else "")
        except OSError as exc:
            result.failed.append((item.path, str(exc)))
            write_action(item.path, item.size, "recycle-bin", False, str(exc))
    return result

