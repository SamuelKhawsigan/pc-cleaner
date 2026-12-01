"""Three-stage drive review with explicit per-file decisions."""

from pathlib import Path
from threading import Event

import psutil
from PySide6.QtCore import QAbstractTableModel, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from pccleaner.core.drive_review import STAGES, DrivePolicy, Inventory, inventory, recycle


class ReviewJob(QThread):
    progress = Signal(int, str)

    def __init__(self, task, parent):
        super().__init__(parent)
        self.task = task
        self.cancel = Event()
        self.result = None
        self.failure = ""

    def run(self):
        try:
            self.result = self.task(self.cancel, self.progress.emit)
        except Exception as exc:  # noqa: BLE001 - surface worker failures on the UI thread
            self.failure = str(exc)


class Choices(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []
        self.checked = set()

    def show_rows(self, rows):
        self.beginResetModel()
        self.rows = sorted(rows, key=lambda item: item.size, reverse=True)
        self.checked.clear()
        self.endResetModel()

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None):
        return 4

    def headerData(self, section, orientation, role):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return ("Decision", "Name", "Size", "Folder")[section]

    def flags(self, index):
        flags = super().flags(index)
        if index.isValid() and index.column() == 0 and not self.rows[index.row()].installed:
            flags |= Qt.ItemIsUserCheckable
        return flags

    def data(self, index, role):
        if not index.isValid():
            return None
        item = self.rows[index.row()]
        col = index.column()
        if role == Qt.CheckStateRole and col == 0 and not item.installed:
            return Qt.Checked if item in self.checked else Qt.Unchecked
        if role == Qt.DisplayRole:
            if col == 0:
                return (
                    "Installed game"
                    if item.installed
                    else ("Recycle" if item in self.checked else "Keep")
                )
            if col == 1:
                return item.path.name
            if col == 2:
                return f"{item.size / 1048576:,.2f} MiB"
            return str(item.path.parent)
        if role == Qt.ToolTipRole:
            return str(item.path)

    def setData(self, index, value, role):
        if role != Qt.CheckStateRole or not (self.flags(index) & Qt.ItemIsUserCheckable):
            return False
        item = self.rows[index.row()]
        if Qt.CheckState(value) == Qt.Checked:
            self.checked.add(item)
        else:
            self.checked.discard(item)
        self.dataChanged.emit(index, index)
        return True


class DriveReview(QWidget):
    report = Signal(str)

    def __init__(self, exclusions, parent=None):
        super().__init__(parent)
        self.exclusions = exclusions
        self.job = None
        self.inventory = Inventory()
        self.policy = None
        self.stage = 0
        self.decisions = [set() for _ in STAGES]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(QLabel("Drive review", objectName="title"))
        toolbar = QHBoxLayout()
        self.drives = QComboBox()
        for p in psutil.disk_partitions():
            if "cdrom" not in p.opts and p.fstype:
                self.drives.addItem(p.mountpoint)
        self.scan = QPushButton("Scan whole drive")
        self.scan.clicked.connect(self.start_scan)
        self.stop = QPushButton("Cancel")
        self.stop.clicked.connect(self.cancel)
        for widget in (self.drives, self.scan, self.stop):
            toolbar.addWidget(widget)
        layout.addLayout(toolbar)
        self.stages = QComboBox()
        self.stages.addItems(STAGES)
        self.stages.currentIndexChanged.connect(self.switch)
        layout.addWidget(self.stages)
        self.model = Choices(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setColumnWidth(1, 240)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.status = QLabel("Choose a drive to scan. Every file starts on Keep.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.select_temp = QPushButton("Check all temporary files")
        self.select_temp.clicked.connect(self.toggle_temp)
        self.apply = QPushButton("Recycle checked files")
        self.apply.clicked.connect(self.confirm)
        self.uninstall = QPushButton("Open installed apps")
        self.uninstall.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("ms-settings:appsfeatures"))
        )
        self.next = QPushButton("Next category")
        self.next.clicked.connect(lambda: self.stages.setCurrentIndex(self.stage + 1))
        for widget in (self.select_temp, self.apply, self.uninstall, self.next):
            buttons.addWidget(widget)
        layout.addLayout(buttons)
        self.model.dataChanged.connect(self.controls)
        self.drives.currentTextChanged.connect(self.reset_drive)
        self.controls()

    def reset_drive(self):
        self.policy = None
        self.inventory = Inventory()
        self.model.show_rows([])
        self.decisions = [set() for _ in STAGES]
        self.stages.setCurrentIndex(0)
        self.status.setText("Scan this drive to review its files.")
        self.controls()

    def toggle_temp(self):
        if self.stage != 0 or not self.model.rows or self.job:
            return
        if len(self.model.checked) == len(self.model.rows):
            self.model.checked.clear()
        else:
            self.model.checked.update(self.model.rows)
        self.model.dataChanged.emit(
            self.model.index(0, 0), self.model.index(len(self.model.rows) - 1, 0)
        )

    def controls(self, *_):
        idle = self.job is None
        ready = idle and self.policy is not None
        self.scan.setEnabled(idle and self.drives.count() > 0)
        self.stop.setVisible(not idle)
        self.drives.setEnabled(idle)
        self.table.setEnabled(ready)
        self.select_temp.setVisible(ready and self.stage == 0 and bool(self.model.rows))
        self.select_temp.setText(
            "Keep all temporary files"
            if self.model.rows and len(self.model.checked) == len(self.model.rows)
            else "Check all temporary files"
        )
        self.apply.setEnabled(ready and bool(self.model.checked))
        self.stages.setEnabled(ready)
        self.next.setEnabled(ready and self.stage < 2)
        self.uninstall.setVisible(ready and self.stage == 1)

    def switch(self, stage):
        self.decisions[self.stage] = self.model.checked.copy()
        self.stage = stage
        self.model.show_rows(self.inventory.groups[stage])
        self.model.checked.update(self.decisions[stage])
        self.controls()

    def launch(self, task, callback):
        self.job = ReviewJob(task, self)
        self.job.progress.connect(self.progress)
        self.callback = callback
        self.job.finished.connect(self.finished)
        self.controls()
        self.job.start()

    def progress(self, count, path):
        self.status.setText(f"{count:,} processed  ·  {path}")

    def cancel(self):
        if self.job:
            self.job.cancel.set()

    def finished(self):
        job, self.job = self.job, None
        if job.failure:
            self.status.setText(job.failure)
        else:
            self.callback(job.result, job.cancel.is_set())
        job.deleteLater()
        self.controls()

    def start_scan(self):
        if self.job or not self.drives.currentText():
            return
        root = Path(self.drives.currentText())
        self.policy = None
        self.inventory = Inventory()
        self.model.show_rows([])
        self.decisions = [set() for _ in STAGES]
        self.stages.setCurrentIndex(0)
        self.status.setText(f"Scanning {root}")

        def task(cancel, progress):
            policy = DrivePolicy(root, self.exclusions)
            return policy, inventory(policy, cancel, progress)

        self.launch(task, self.scanned)

    def scanned(self, result, cancelled):
        if cancelled:
            self.status.setText("Scan cancelled. Scan again to review files.")
            return
        self.policy, self.inventory = result
        self.switch(0)
        self.status.setText(
            f"{self.policy.root}  ·  {sum(map(len, self.inventory.groups)):,} "
            f"review items  ·  {self.inventory.skipped:,} protected or inaccessible entries skipped"
        )

    def confirm(self):
        items = list(self.model.checked)
        if self.job or not items:
            return
        size = sum(i.size for i in items)
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Confirm Recycle Bin")
        dialog.setText(
            f"Move {len(items):,} checked files ({size / 1048576:,.2f} MiB) to the Recycle Bin?"
        )
        dialog.setDetailedText("\n".join(str(i.path) for i in items))
        dialog.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        dialog.setDefaultButton(QMessageBox.Cancel)
        if dialog.exec() == QMessageBox.Ok:
            self.launch(
                lambda cancel, progress: recycle(self.policy, items, cancel, progress), self.cleaned
            )

    def cleaned(self, result, cancelled):
        done, failed = result
        removed = set(done)
        self.inventory.groups[self.stage] = [i for i in self.model.rows if i not in removed]
        self.model.checked.difference_update(removed)
        self.switch(self.stage)
        message = f"{'Cancelled. ' if cancelled else ''}{len(done):,} files moved to the Recycle Bin. {len(failed):,} errors."
        self.status.setText(message)
        self.report.emit("\n".join([message, *failed]))
