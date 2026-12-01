"""Inventory a drive, then recycle only reviewed files that still match the scan."""

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from time import monotonic

from send2trash import send2trash

from .categories import get_categories
from .logger import write_action

STAGES = ("Temporary files and caches", "Games", "Documents and other files")


@dataclass(frozen=True, slots=True)
class Entry:
    path: Path
    stage: int
    size: int
    modified: int
    identity: tuple[int, int]
    installed: bool = False


@dataclass
class Inventory:
    groups: list[list[Entry]] = field(default_factory=lambda: [[], [], []])
    skipped: int = 0


def inside(path, roots):
    return any(path.is_relative_to(root) for root in roots)


def safe_stat(path):
    info = path.lstat()
    # System files, reparse points, offline and recall-on-access placeholders.
    mask = 0x441400 if path == Path(path.anchor) else 0x441404
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & mask:
        raise ValueError("System, linked or cloud-managed path")
    return info


def installed_game(path):
    return path.parent.name.casefold() in {"epic games", "gog games", "xboxgames"} or tuple(
        p.casefold() for p in path.parent.parts[-2:]
    ) == ("steamapps", "common")


def folder_size(path, cancel=None):
    """Calculate a directory's visible file size without following links."""
    total = 0
    pending = [path]
    while pending and not (cancel and cancel.is_set()):
        current = pending.pop()
        try:
            with os.scandir(current) as children:
                for child in children:
                    child_path = Path(child.path)
                    try:
                        info = safe_stat(child_path)
                        if stat.S_ISDIR(info.st_mode):
                            pending.append(child_path)
                        elif stat.S_ISREG(info.st_mode):
                            total += info.st_size
                    except (OSError, ValueError):
                        continue
        except OSError:
            continue
    return total


class DrivePolicy:
    def __init__(self, root: Path, exclusions=()):
        self.root = root.absolute()
        self.excluded = tuple(Path(p).absolute() for p in exclusions if p)
        profile = Path.home()
        local = Path(os.environ.get("LOCALAPPDATA", profile / "AppData/Local"))
        windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
        self.profile = profile
        self.protected = (
            tuple(
                self.root / name
                for name in (
                    "Windows",
                    "Program Files",
                    "Program Files (x86)",
                    "ProgramData",
                    "Recovery",
                    "Boot",
                    "EFI",
                    "WindowsApps",
                    "WpSystem",
                )
            )
            + (windows, profile / "AppData", local)
            + tuple(
                Path(os.environ[k])
                for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA")
                if os.environ.get(k)
            )
        )
        self.caches, self.thumbs = set(), set()
        for category in get_categories().values():
            if not category.safe:
                continue
            for path in category.paths():
                if not path.is_relative_to(self.root) or path == self.root:
                    continue
                if category.id == "temp" and path not in (local / "Temp", windows / "Temp"):
                    continue
                (self.thumbs if category.id == "thumbs" else self.caches).add(path)

    def blocked(self, path):
        return (
            inside(path, self.excluded)
            or any(
                p.casefold() in {"$recycle.bin", "system volume information"} for p in path.parts
            )
            or (
                self.profile.parent.name.casefold() == "users"
                and path.is_relative_to(self.profile.parent)
                and path != self.profile.parent
                and not path.is_relative_to(self.profile)
            )
        )

    def stage(self, path):
        if not path.is_relative_to(self.root) or self.blocked(path):
            return None
        if inside(path, self.caches) or path in self.thumbs:
            return 0
        if inside(path, self.protected) or path.suffix.lower() in {".sys", ".efi"}:
            return None
        if path.parent == Path(path.anchor) and path.suffix.lower() in {"", ".ini", ".dat", ".bin"}:
            return None
        if any(
            p.casefold()
            in {"games", "saved games", "steamapps", "epic games", "gog games", "xboxgames"}
            for p in path.parent.parts
        ):
            return 1
        return 2

    def inspect(self, path):
        if ".." in path.parts or not path.is_relative_to(self.root) or self.blocked(path):
            raise ValueError("Outside review scope")
        for parent in reversed(path.parents):
            if parent.is_relative_to(self.root):
                safe_stat(parent)
        return safe_stat(path)


def inventory(policy: DrivePolicy, cancel: Event, progress) -> Inventory:
    result = Inventory()
    pending = [policy.root]
    extras = policy.caches | policy.thumbs
    for base in policy.protected:
        if base.name.casefold() in {"program files", "program files (x86)"}:
            extras.update(
                base / sub for sub in ("Steam/steamapps/common", "Epic Games", "GOG Games")
            )
    for start in extras:
        if not start.is_relative_to(policy.root) or not inside(start, policy.protected):
            continue
        try:
            info = policy.inspect(start)
            if stat.S_ISDIR(info.st_mode):
                pending.append(start)
            elif start in policy.thumbs and stat.S_ISREG(info.st_mode):
                result.groups[0].append(
                    Entry(start, 0, info.st_size, info.st_mtime_ns, (info.st_dev, info.st_ino))
                )
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            result.skipped += 1
    visited = set()
    scanned = 0
    last_update = 0.0
    while pending and not cancel.is_set():
        folder = pending.pop()
        if folder in visited:
            continue
        visited.add(folder)
        try:
            policy.inspect(folder)
            with os.scandir(folder) as children:
                for child in children:
                    if cancel.is_set():
                        break
                    path = Path(child.path)
                    scanned += 1
                    if monotonic() - last_update > 0.2:
                        progress(scanned, str(folder))
                        last_update = monotonic()
                    try:
                        info = safe_stat(path)
                        directory = stat.S_ISDIR(info.st_mode)
                        game = directory and installed_game(path)
                        if policy.blocked(path):
                            result.skipped += 1
                            continue
                        if directory and not game:
                            if inside(path, policy.protected) and not inside(path, policy.caches):
                                result.skipped += 1
                            else:
                                pending.append(path)
                            continue
                        stage = 1 if game else policy.stage(path)
                        if stage is not None and (game or stat.S_ISREG(info.st_mode)):
                            size = folder_size(path, cancel) if game else info.st_size
                            result.groups[stage].append(
                                Entry(
                                    path,
                                    stage,
                                    size,
                                    info.st_mtime_ns,
                                    (info.st_dev, info.st_ino),
                                    game,
                                )
                            )
                    except (OSError, ValueError):
                        result.skipped += 1
        except (OSError, ValueError):
            result.skipped += 1
    return result


def recycle(policy, entries, cancel, progress):
    done, failed = [], []
    for index, item in enumerate(entries):
        if cancel.is_set():
            break
        try:
            info = policy.inspect(item.path)
            if (
                item.installed
                or policy.stage(item.path) != item.stage
                or not stat.S_ISREG(info.st_mode)
                or info.st_size != item.size
                or info.st_mtime_ns != item.modified
                or (info.st_dev, info.st_ino) != item.identity
            ):
                raise ValueError("File changed or protected. Scan again.")
            write_action(item.path, item.size, "recycle-request", True)
            send2trash(str(item.path))
            done.append(item)
            write_action(item.path, item.size, "recycle-bin", True)
        except (OSError, ValueError) as exc:
            failed.append(f"{item.path}: {exc}")
        if index % 100 == 0:
            progress(index + 1, str(item.path))
    return done, failed
