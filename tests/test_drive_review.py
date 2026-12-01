from threading import Event

from PySide6.QtCore import Qt

from pccleaner.core import drive_review as engine
from pccleaner.ui.drive_review import DriveReview


def setup_drive(root, monkeypatch):
    monkeypatch.setattr(engine, "get_categories", dict)
    profile = root / "Users/Sam"
    monkeypatch.setattr(engine.Path, "home", lambda: profile)
    for key, value in (
        ("LOCALAPPDATA", profile / "AppData/Local"),
        ("APPDATA", profile / "AppData/Roaming"),
        ("WINDIR", root / "Windows"),
    ):
        monkeypatch.setenv(key, str(value))
    policy = engine.DrivePolicy(root)
    policy.caches.add(root / "Temp")
    for name in (
        "Temp/a",
        "Games/b.sav",
        "Documents/c.txt",
        "Windows/secret",
        "SteamLibrary/steamapps/common/Test Game/asset",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"123")
    return policy


def test_review_and_revalidation(tmp_path, monkeypatch):
    policy = setup_drive(tmp_path, monkeypatch)
    progress = lambda *_: None
    result = engine.inventory(policy, Event(), progress)
    assert [{i.path.name for i in g} for g in result.groups] == [
        {"a"},
        {"Test Game", "b.sav"},
        {"c.txt"},
    ]
    calls = []
    monkeypatch.setattr(engine, "write_action", lambda *_: None)
    monkeypatch.setattr(engine, "send2trash", calls.append)
    changed = result.groups[2][0]
    changed.path.write_bytes(b"changed")
    game = next(i for i in result.groups[1] if i.installed)
    done, failed = engine.recycle(policy, [changed, game, *result.groups[0]], Event(), progress)
    assert done == result.groups[0] and len(failed) == 2
    assert calls == [str(tmp_path / "Temp/a")]


def test_game_installation_reports_folder_size(tmp_path, monkeypatch):
    policy = setup_drive(tmp_path, monkeypatch)
    result = engine.inventory(policy, Event(), lambda *_: None)
    game = next(item for item in result.groups[1] if item.installed)
    assert game.size == 3


def test_excluded_folder_is_not_reviewed(tmp_path, monkeypatch):
    policy = setup_drive(tmp_path, monkeypatch)
    policy.excluded = (tmp_path / "Documents",)
    result = engine.inventory(policy, Event(), lambda *_: None)
    assert all(item.path.name != "c.txt" for group in result.groups for item in group)


def test_scan_review_keep_and_recycle(qtbot, tmp_path, monkeypatch):
    policy = setup_drive(tmp_path, monkeypatch)
    monkeypatch.setattr("pccleaner.ui.drive_review.DrivePolicy", lambda *_: policy)
    view = DriveReview([])
    qtbot.addWidget(view)
    view.drives.addItem(str(tmp_path))
    view.drives.setCurrentText(str(tmp_path))
    view.scan.click()
    qtbot.waitUntil(lambda: view.job is None)
    assert not view.apply.isEnabled() and view.model.rowCount() == 1
    view.select_temp.click()
    assert view.apply.isEnabled()
    view.next.click()
    assert view.stage == 1 and not view.apply.isEnabled()
    view.next.click()
    assert view.model.rows[0].path.name == "c.txt"
    view.stages.setCurrentIndex(0)
    assert view.model.data(view.model.index(0, 0), Qt.CheckStateRole) == Qt.Checked
    from PySide6.QtWidgets import QMessageBox

    calls = []
    monkeypatch.setattr(engine, "send2trash", calls.append)
    monkeypatch.setattr(engine, "write_action", lambda *_: None)
    monkeypatch.setattr(QMessageBox, "exec", lambda _: QMessageBox.Cancel)
    view.apply.click()
    assert calls == [] and len(view.model.checked) == 1
    monkeypatch.setattr(QMessageBox, "exec", lambda _: QMessageBox.Ok)
    view.apply.click()
    qtbot.waitUntil(lambda: view.job is None)
    assert calls == [str(tmp_path / "Temp/a")] and view.model.rowCount() == 0
