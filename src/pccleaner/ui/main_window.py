from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path

import psutil
from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pccleaner.core.categories import get_categories
from pccleaner.core.logger import recent_actions
from pccleaner.core.settings import load_settings, save_settings

from .drive_review import DriveReview
from .theme import DARK_QSS, LIGHT_QSS
from .workers import CleanWorker, ScanWorker, UserFileScanWorker


def card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    return frame


def title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("title")
    return label


class SortableItem(QTableWidgetItem):
    def __init__(self, text: str, sort_value=None):
        super().__init__(text)
        self.sort_value = text if sort_value is None else sort_value

    def __lt__(self, other):
        if isinstance(other, SortableItem):
            return self.sort_value < other.sort_value
        return super().__lt__(other)


class ConfirmDialog(QDialog):
    def __init__(self, count: int, size: int, method: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Confirm cleanup")
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(f"You are about to process {count:,} item(s) ({size / 1_000_000:.2f} MB).")
        )
        layout.addWidget(QLabel(f"Method: {method}"))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PC Cleaner")
        self.resize(1180, 760)
        self.settings = load_settings()
        self.categories = get_categories()
        self.thread_pool = QThreadPool.globalInstance()
        self.scan_results = []
        self.active_worker = None
        self.scan_started_at = None
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(250)
        self.scan_timer.timeout.connect(self.update_scan_elapsed)
        self.setStyleSheet(DARK_QSS if self.settings.get("theme") == "dark" else LIGHT_QSS)
        self._build()

    def _build(self) -> None:
        root = QWidget()
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        side_layout = QVBoxLayout(sidebar)
        brand = QLabel("PC Cleaner")
        brand.setObjectName("brand")
        side_layout.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        for name in ("Dashboard", "Quick Clean", "My Files", "Report", "Settings", "Drive Review"):
            self.nav.addItem(QListWidgetItem(name))
        self.nav.currentRowChanged.connect(
            self.pages.setCurrentIndex if hasattr(self, "pages") else lambda _: None
        )
        side_layout.addWidget(self.nav)
        side_layout.addStretch()
        shell.addWidget(sidebar)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._dashboard_page())
        self.pages.addWidget(self._quick_clean_page())
        self.pages.addWidget(self._my_files_page())
        self.pages.addWidget(self._report_page())
        self.pages.addWidget(self._settings_page())
        self.review = DriveReview(self.settings.get("exclusions", []))
        self.pages.addWidget(self.review)
        self.review.report.connect(self.report_text.setText)
        shell.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

    def _dashboard_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.addWidget(title("Dashboard"))
        layout.addWidget(QLabel("A calm, safe way to reclaim space.", objectName="muted"))
        drives = QHBoxLayout()
        for partition in psutil.disk_partitions(all=False):
            if os.name == "nt" and "cdrom" in partition.opts.lower():
                continue
            try:
                usage = psutil.disk_usage(partition.mountpoint)
            except OSError:
                continue
            box = card()
            box_layout = QVBoxLayout(box)
            box_layout.addWidget(QLabel(f"Drive {partition.device}"))
            bar = QProgressBar()
            bar.setValue(int(usage.percent))
            bar.setFormat(f"{usage.percent:.0f}% used · {usage.free / 1_000_000_000:.1f} GB free")
            box_layout.addWidget(bar)
            drives.addWidget(box)
        layout.addLayout(drives)
        action = card()
        action_layout = QVBoxLayout(action)
        action_layout.addWidget(
            QLabel("Review temporary files, games, then documents and other files.")
        )
        self.dashboard_status = QLabel("Nothing scanned yet.", objectName="muted")
        action_layout.addWidget(self.dashboard_status)
        self.dashboard_progress = QProgressBar()
        self.dashboard_progress.setRange(0, 100)
        self.dashboard_progress.setValue(0)
        self.dashboard_progress.setVisible(False)
        action_layout.addWidget(self.dashboard_progress)
        self.dashboard_elapsed = QLabel("", objectName="muted")
        action_layout.addWidget(self.dashboard_elapsed)
        self.scan_button = QPushButton("Review a drive")
        self.scan_button.setObjectName("primary")
        self.scan_button.clicked.connect(
            lambda: self.nav.setCurrentRow(self.pages.indexOf(self.review))
        )
        action_layout.addWidget(self.scan_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(action)
        layout.addStretch()
        return page

    def _quick_clean_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.addWidget(title("Quick Clean"))
        self.quick_summary = QLabel("Scan to see what can be safely cleaned.", objectName="muted")
        layout.addWidget(self.quick_summary)
        self.quick_scan_status = QLabel("", objectName="muted")
        self.quick_scan_status.setWordWrap(True)
        layout.addWidget(self.quick_scan_status)
        self.quick_progress = QProgressBar()
        self.quick_progress.setVisible(False)
        layout.addWidget(self.quick_progress)
        self.quick_elapsed = QLabel("", objectName="muted")
        layout.addWidget(self.quick_elapsed)
        self.category_table = QTableWidget(0, 5)
        self.category_table.setHorizontalHeaderLabels(
            ["Use", "Category", "Description", "Size", "Items"]
        )
        self.category_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.category_table)
        row = QHBoxLayout()
        self.quick_scan_button = QPushButton("Scan")
        self.quick_scan_button.setObjectName("primary")
        self.quick_scan_button.clicked.connect(self.start_scan)
        self.quick_clean_button = QPushButton("Clean selected")
        self.quick_clean_button.setObjectName("danger")
        self.quick_clean_button.clicked.connect(self.confirm_clean)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setVisible(False)
        self.cancel_button.clicked.connect(self.cancel_scan)
        row.addWidget(self.quick_scan_button)
        row.addWidget(self.quick_clean_button)
        row.addWidget(self.cancel_button)
        row.addStretch()
        layout.addLayout(row)
        return page

    def _my_files_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.addWidget(title("My Files"))
        controls = QHBoxLayout()
        self.scope = QComboBox()
        self.scope.addItems(["Downloads", "Documents", "Desktop", "Custom folder"])
        self.min_size = QSpinBox()
        self.min_size.setSuffix(" MB minimum")
        self.min_size.setRange(0, 1_000_000)
        self.older_days = QSpinBox()
        self.older_days.setSuffix(" days old")
        self.older_days.setRange(0, 36_500)
        self.older_days.setSpecialValueText("Any age")
        self.file_extensions = QLineEdit()
        self.file_extensions.setPlaceholderText("Extensions: .pdf, .zip")
        self.file_search = QLineEdit()
        self.file_search.setPlaceholderText("Name contains…")
        browse = QPushButton("Scan files")
        browse.clicked.connect(self.scan_files)
        controls.addWidget(self.scope)
        controls.addWidget(self.min_size)
        controls.addWidget(self.older_days)
        controls.addWidget(self.file_extensions)
        controls.addWidget(self.file_search)
        controls.addWidget(browse)
        layout.addLayout(controls)
        self.file_table = QTableWidget(0, 4)
        self.file_table.setHorizontalHeaderLabels(["Name", "Folder", "Size", "Modified"])
        self.file_table.setSortingEnabled(True)
        layout.addWidget(self.file_table)
        return page

    def _report_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.addWidget(title("Report"))
        self.report_text = QLabel("No cleanup report yet.", objectName="muted")
        self.report_text.setWordWrap(True)
        layout.addWidget(self.report_text)
        history_buttons = QHBoxLayout()
        refresh_history = QPushButton("Refresh history")
        refresh_history.clicked.connect(self.refresh_history)
        open_recycle_bin = QPushButton("Open Recycle Bin")
        open_recycle_bin.clicked.connect(self.open_recycle_bin)
        history_buttons.addWidget(refresh_history)
        history_buttons.addWidget(open_recycle_bin)
        history_buttons.addStretch()
        layout.addLayout(history_buttons)
        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(["Time", "Action", "Path", "Size", "Status"])
        self.history_table.setSortingEnabled(True)
        self.history_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.history_table)
        self.refresh_history()
        layout.addStretch()
        return page

    def refresh_history(self) -> None:
        if not hasattr(self, "history_table"):
            return
        self.history_table.setSortingEnabled(False)
        records = recent_actions()
        self.history_table.setRowCount(len(records))
        for row, record in enumerate(records):
            timestamp = str(record.get("timestamp", ""))[:19].replace("T", " ")
            method = str(record.get("method", ""))
            path = str(record.get("path", ""))
            size = int(record.get("size", 0) or 0)
            success = bool(record.get("success", False))
            values = (
                timestamp,
                method,
                path,
                f"{size / 1_000_000:.2f} MB",
                "Success" if success else f"Failed: {record.get('reason', '')}",
            )
            for column, value in enumerate(values):
                self.history_table.setItem(row, column, QTableWidgetItem(value))
        self.history_table.setSortingEnabled(True)

    def open_recycle_bin(self) -> None:
        if os.name != "nt":
            QMessageBox.information(
                self, "Windows only", "The Recycle Bin shortcut is available on Windows."
            )
            return
        try:
            os.startfile("shell:RecycleBinFolder")
        except OSError as exc:
            QMessageBox.warning(self, "Could not open Recycle Bin", str(exc))

    def _settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.addWidget(title("Settings"))
        theme = QComboBox()
        theme.addItems(["dark", "light"])
        theme.setCurrentText(self.settings.get("theme", "dark"))
        theme.currentTextChanged.connect(self.change_theme)
        layout.addWidget(QLabel("Theme"))
        layout.addWidget(theme, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(QLabel("Always keep these folders"))
        layout.addWidget(
            QLabel(
                "Excluded folders will not appear in Drive Review or be considered for cleanup.",
                objectName="muted",
            )
        )
        self.exclusion_list = QListWidget()
        self.refresh_exclusions()
        layout.addWidget(self.exclusion_list)
        exclusion_buttons = QHBoxLayout()
        add_exclusion = QPushButton("Add folder")
        add_exclusion.clicked.connect(self.add_exclusion)
        remove_exclusion = QPushButton("Remove selected")
        remove_exclusion.clicked.connect(self.remove_exclusion)
        exclusion_buttons.addWidget(add_exclusion)
        exclusion_buttons.addWidget(remove_exclusion)
        exclusion_buttons.addStretch()
        layout.addLayout(exclusion_buttons)
        layout.addWidget(
            QLabel(
                "Simple mode only includes categories marked safe. Advanced mode will expose additional categories in a later iteration.",
                objectName="muted",
            )
        )
        layout.addStretch()
        return page

    def refresh_exclusions(self) -> None:
        self.exclusion_list.clear()
        for path in self.settings.get("exclusions", []):
            self.exclusion_list.addItem(path)

    def add_exclusion(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder to always keep")
        if not folder:
            return
        path = str(Path(folder).absolute())
        exclusions = self.settings.setdefault("exclusions", [])
        if path not in exclusions:
            exclusions.append(path)
            exclusions.sort(key=str.casefold)
            save_settings(self.settings)
            self.refresh_exclusions()
            self.review.exclusions = exclusions

    def remove_exclusion(self) -> None:
        selected = {item.text() for item in self.exclusion_list.selectedItems()}
        if not selected:
            return
        self.settings["exclusions"] = [
            path for path in self.settings.get("exclusions", []) if path not in selected
        ]
        save_settings(self.settings)
        self.refresh_exclusions()
        self.review.exclusions = self.settings["exclusions"]

    def start_scan(self) -> None:
        if self.active_worker is not None:
            return
        safe_categories = [category for category in self.categories.values() if category.safe]
        worker = ScanWorker(safe_categories)
        self.active_worker = worker
        self.scan_started_at = time.monotonic()
        self.scan_timer.start()
        self.dashboard_progress.setRange(0, 0)
        self.dashboard_progress.setVisible(True)
        self.dashboard_elapsed.setText("Elapsed: 0s")
        self.quick_progress.setRange(0, 0)
        self.quick_progress.setVisible(True)
        self.quick_elapsed.setText("Elapsed: 0s")
        self.cancel_button.setVisible(True)
        self.cancel_button.setEnabled(True)
        self.quick_scan_button.setEnabled(False)
        worker.signals.progress.connect(self.scan_progress)
        worker.signals.finished.connect(self.scan_finished)
        worker.signals.error.connect(self.show_error)
        self.thread_pool.start(worker)

    def scan_progress(self, count: int, path: str) -> None:
        status = f"Scanning {count:,} files\n{path}"
        self.dashboard_status.setText(status)
        self.quick_scan_status.setText(status)

    def update_scan_elapsed(self) -> None:
        if self.scan_started_at is not None:
            elapsed = int(time.monotonic() - self.scan_started_at)
            value = f"Elapsed: {elapsed // 60}m {elapsed % 60:02d}s"
            self.dashboard_elapsed.setText(value)
            self.quick_elapsed.setText(value)

    def cancel_scan(self) -> None:
        if self.active_worker is None:
            return
        self.active_worker.cancel.set()
        self.cancel_button.setEnabled(False)
        self.dashboard_status.setText("Cancelling scan…")

    def scan_finished(self, results: list) -> None:
        cancelled = bool(self.active_worker and self.active_worker.cancel.is_set())
        self.active_worker = None
        self.scan_timer.stop()
        self.dashboard_progress.setRange(0, 100)
        self.dashboard_progress.setValue(0 if cancelled else 100)
        self.dashboard_progress.setVisible(False)
        self.dashboard_elapsed.setText("")
        self.quick_progress.setRange(0, 100)
        self.quick_progress.setValue(0 if cancelled else 100)
        self.quick_progress.setVisible(False)
        self.quick_elapsed.setText("")
        self.cancel_button.setVisible(False)
        self.quick_scan_button.setEnabled(True)
        if cancelled:
            self.scan_results = []
            self.category_table.setRowCount(0)
            self.quick_summary.setText("Scan cancelled. No cleanup selection was created.")
            self.dashboard_status.setText("Scan cancelled.")
            self.quick_scan_status.setText("Scan cancelled.")
            return
        self.scan_results = results
        total = sum(result.total_size for result in results)
        self.quick_summary.setText(
            f"{total / 1_000_000_000:.2f} GB can be reclaimed from safe categories."
        )
        self.category_table.setRowCount(len(results))
        for row, result in enumerate(results):
            category = self.categories[result.category_id]
            use_item = QTableWidgetItem()
            use_item.setFlags(use_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            use_item.setCheckState(Qt.CheckState.Checked)
            self.category_table.setItem(row, 0, use_item)
            for col, value in enumerate(
                (
                    category.name,
                    category.description,
                    f"{result.total_size / 1_000_000:.2f} MB",
                    str(len(result.items)),
                ),
                1,
            ):
                self.category_table.setItem(row, col, QTableWidgetItem(value))
        self.dashboard_status.setText(
            f"Last scanned: {datetime.now():%Y-%m-%d %H:%M} · {total / 1_000_000:.1f} MB found"
        )
        self.quick_scan_status.setText("Scan complete.")

    def confirm_clean(self) -> None:
        items = [item for result in self.scan_results for item in result.items]
        if not items:
            QMessageBox.information(self, "Nothing to clean", "Run a scan first.")
            return
        dialog = ConfirmDialog(
            len(items),
            sum(item.size for item in items),
            "Permanent delete for approved cache categories",
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        groups = []
        for result in self.scan_results:
            row = self.scan_results.index(result)
            checkbox = self.category_table.item(row, 0)
            if result.items and checkbox and checkbox.checkState() == Qt.CheckState.Checked:
                groups.append((result.items, self.categories[result.category_id]))
        if not groups:
            QMessageBox.information(
                self, "Nothing selected", "Select at least one category to clean."
            )
            return
        worker = CleanWorker(groups)
        worker.signals.finished.connect(self.clean_finished)
        worker.signals.error.connect(self.show_error)
        self.thread_pool.start(worker)

    def clean_finished(self, result) -> None:
        self.report_text.setText(
            f"Cleanup complete. Processed {result.deleted_count:,} item(s), freeing {result.freed_bytes / 1_000_000:.2f} MB. Failures: {len(result.failed)}."
        )
        self.refresh_history()
        self.pages.setCurrentIndex(3)

    def scan_files(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder")
        if folder:
            extensions = {
                extension if extension.startswith(".") else f".{extension}"
                for value in self.file_extensions.text().split(",")
                for extension in (value.strip().lower(),)
                if extension
            }
            worker = UserFileScanWorker(
                Path(folder),
                self.min_size.value() * 1_000_000,
                self.older_days.value() or None,
                extensions,
                self.file_search.text(),
            )
            worker.signals.progress.connect(
                lambda _, text: self.report_text.setText(f"Scanning: {text}")
            )
            worker.signals.finished.connect(self.user_files_finished)
            worker.signals.error.connect(self.show_error)
            self.thread_pool.start(worker)

    def user_files_finished(self, result) -> None:
        self.file_table.setSortingEnabled(False)
        self.file_table.setRowCount(len(result.items))
        for row, item in enumerate(result.items):
            values = (
                SortableItem(item.path.name, item.path.name.casefold()),
                SortableItem(str(item.path.parent), str(item.path.parent).casefold()),
                SortableItem(f"{item.size / 1_000_000:.2f} MB", item.size),
                SortableItem(item.mtime.strftime("%Y-%m-%d %H:%M"), item.mtime),
            )
            for col, value in enumerate(values):
                self.file_table.setItem(row, col, value)
        self.file_table.setSortingEnabled(True)
        self.report_text.setText(
            f"Found {len(result.items):,} matching user file(s), totaling {result.total_size / 1_000_000:.2f} MB."
        )
        self.refresh_history()

    def change_theme(self, theme: str) -> None:
        self.settings["theme"] = theme
        save_settings(self.settings)
        self.setStyleSheet(DARK_QSS if theme == "dark" else LIGHT_QSS)

    def closeEvent(self, event):
        if self.active_worker is not None:
            self.active_worker.cancel.set()
            self.statusBar().showMessage("Cancelling scan. Close again when it finishes.")
            event.ignore()
            return
        if self.review.job is not None:
            self.review.cancel()
            self.review.status.setText("Cancelling. Close once the operation finishes.")
            event.ignore()
            return
        super().closeEvent(event)

    def show_error(self, message: str) -> None:
        self.active_worker = None
        self.scan_timer.stop()
        self.dashboard_progress.setVisible(False)
        self.quick_progress.setVisible(False)
        self.cancel_button.setVisible(False)
        self.quick_scan_button.setEnabled(True)
        QMessageBox.critical(self, "Operation failed", message)
