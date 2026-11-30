from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from pccleaner.ui.main_window import MainWindow


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_main_window_smoke(qapp):
    window = MainWindow()
    assert window.windowTitle() == "PC Cleaner"
    window.scan_button.click()
    assert window.pages.currentWidget() == window.review
    assert window.nav.count() == window.pages.count()
    window.close()

