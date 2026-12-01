from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pccleaner.core.cleaner import clean, recycle_user_files
from pccleaner.core.logger import recent_actions, write_action
from pccleaner.core.models import Category, ScanItem
from pccleaner.core.safety import is_safe_to_delete, is_safe_user_path
from pccleaner.core.scanner_userfiles import scan_user_files
from pccleaner.core.settings import load_settings, save_settings


def category(root: Path) -> Category:
    return Category("test", "Test", "test", True, allowed_roots=(root,))


def test_user_scanner_filters_and_does_not_follow_symlink(tmp_path: Path) -> None:
    old = tmp_path / "old.bin"
    old.write_bytes(b"x" * 20)
    recent = tmp_path / "recent.txt"
    recent.write_text("small")
    try:
        (tmp_path / "link").symlink_to(old)
    except OSError:
        pass
    old.touch()
    import os

    os.utime(old, (datetime.now().timestamp() - 200 * 86400,) * 2)
    result = scan_user_files(tmp_path, min_size=10, older_than_days=180)
    assert [item.path for item in result.items] == [old]


def test_user_scanner_filters_extensions(tmp_path: Path) -> None:
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"pdf")
    zip_file = tmp_path / "archive.zip"
    zip_file.write_bytes(b"zip")
    result = scan_user_files(tmp_path, extensions={".pdf"})
    assert [item.path for item in result.items] == [pdf]


def test_safety_rejects_escape_and_accepts_allowed(tmp_path: Path) -> None:
    allowed = tmp_path / "cache"
    allowed.mkdir()
    file = allowed / "a.tmp"
    file.write_text("x")
    assert is_safe_to_delete(file, category(allowed))[0]
    assert not is_safe_to_delete(tmp_path / "outside.tmp", category(allowed))[0]
    assert is_safe_user_path(file, tmp_path)[0]


def test_clean_dry_run_and_real(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    file = root / "a.tmp"
    file.write_bytes(b"123")
    item = ScanItem(file, 3, datetime.now(), "test")
    result = clean([item], category(root), dry_run=True)
    assert result.freed_bytes == 3
    assert file.exists()
    result = clean([item], category(root), dry_run=False)
    assert result.deleted_count == 1
    assert not file.exists()


def test_recycle_dry_run_does_not_delete(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("hello")
    item = ScanItem(file, 5, datetime.now(), "user-files")
    result = recycle_user_files([item], dry_run=True)
    assert result.deleted_count == 1
    assert file.exists()


def test_settings_corrupt_falls_back(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    path = tmp_path / "PCCleaner" / "settings.json"
    path.parent.mkdir()
    path.write_text("not json")
    assert load_settings()["mode"] == "simple"
    save_settings({"mode": "advanced"})
    assert load_settings()["mode"] == "advanced"


def test_recent_actions_reads_newest_records(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    write_action(tmp_path / "one.txt", 12, "recycle-bin", True)
    write_action(tmp_path / "two.txt", 34, "permanent", False, "locked")
    records = recent_actions()
    assert [record["path"] for record in records[:2]] == [
        str(tmp_path / "two.txt"),
        str(tmp_path / "one.txt"),
    ]
