from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from pccleaner.core.cleaner import clean
from pccleaner.core.models import Category, CleanResult, ScanItem
from pccleaner.core.scanner_system import scan_category
from pccleaner.core.scanner_userfiles import scan_user_files


class WorkerSignals(QObject):
    progress = Signal(int, str)
    finished = Signal(object)
    error = Signal(str)


class ScanWorker(QRunnable):
    def __init__(self, categories: list[Category]):
        super().__init__()
        self.categories = categories
        self.cancel = threading.Event()
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            results = []
            total = len(self.categories)
            for index, category in enumerate(self.categories):
                if self.cancel.is_set():
                    break
                result = scan_category(category, self.signals.progress.emit, self.cancel)
                results.append(result)
                self.signals.progress.emit(int((index + 1) * 100 / max(total, 1)), category.name)
            self.signals.finished.emit(results)
        except Exception as exc:  # noqa: BLE001 - worker errors must reach the UI
            self.signals.error.emit(str(exc))


class CleanWorker(QRunnable):
    def __init__(self, groups: list[tuple[list[ScanItem], Category]]):
        super().__init__()
        self.groups = groups
        self.cancel = threading.Event()
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = CleanResult(dry_run=False)
            for items, category in self.groups:
                if self.cancel.is_set():
                    break
                current = clean(
                    items,
                    category,
                    dry_run=False,
                    progress_cb=self.signals.progress.emit,
                    cancel=self.cancel,
                )
                result.freed_bytes += current.freed_bytes
                result.deleted_count += current.deleted_count
                result.failed.extend(current.failed)
            self.signals.finished.emit(result)
        except Exception as exc:  # noqa: BLE001 - worker errors must reach the UI
            self.signals.error.emit(str(exc))


class UserFileScanWorker(QRunnable):
    def __init__(
        self,
        root,
        min_size: int,
        older_than_days: int | None,
        extensions: set[str],
        name_contains: str,
    ):
        super().__init__()
        self.root = root
        self.min_size = min_size
        self.older_than_days = older_than_days
        self.extensions = extensions
        self.name_contains = name_contains
        self.cancel = threading.Event()
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = scan_user_files(
                self.root,
                min_size=self.min_size,
                older_than_days=self.older_than_days,
                extensions=self.extensions,
                name_contains=self.name_contains,
                progress_cb=self.signals.progress.emit,
                cancel=self.cancel,
            )
            self.signals.finished.emit(result)
        except Exception as exc:  # noqa: BLE001 - worker errors must reach the UI
            self.signals.error.emit(str(exc))
