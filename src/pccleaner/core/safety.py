from __future__ import annotations

import os
import re
from pathlib import Path

from .models import Category


def _norm(path: Path) -> str:
    value = os.path.normcase(os.path.abspath(str(path)))
    return value.rstrip("\\/")


def _inside(path: Path, root: Path) -> bool:
    try:
        Path(path).relative_to(root)
        return True
    except ValueError:
        return False


def _has_reparse_point(path: Path) -> bool:
    try:
        return bool(getattr(path.stat(), "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def protected_roots() -> tuple[Path, ...]:
    system_drive = Path(os.environ.get("SystemDrive", "C:"))
    windir = Path(os.environ.get("WINDIR", system_drive / "Windows"))
    program_data = Path(os.environ.get("ProgramData", system_drive / "ProgramData"))
    profile = Path(os.environ.get("USERPROFILE", Path.home()))
    return (
        windir,
        system_drive / "Program Files",
        system_drive / "Program Files (x86)",
        program_data,
        profile,
        system_drive / "System Volume Information",
        system_drive / "$Recycle.Bin",
        system_drive / "pagefile.sys",
        system_drive / "hiberfil.sys",
        system_drive / "swapfile.sys",
    )


def _user_protected(path: Path) -> bool:
    profile = Path(os.environ.get("USERPROFILE", Path.home()))
    appdata = Path(os.environ.get("APPDATA", profile / "AppData/Roaming"))
    local_appdata = Path(os.environ.get("LOCALAPPDATA", profile / "AppData/Local"))
    return _norm(path) in {_norm(profile), _norm(appdata), _norm(local_appdata)} or any(
        _inside(path, root) for root in protected_roots() if _norm(root) not in {_norm(profile)}
    )


def _allowed_exception(path: Path, category: Category) -> bool:
    return any(_inside(path, root) for root in category.allowed_roots)


def is_safe_to_delete(path: Path, category: Category) -> tuple[bool, str]:
    """Validate a deletion against category allow-lists and protected roots."""
    candidate = Path(path)
    if not candidate.is_absolute():
        return False, "path is not absolute"
    if any(part in ("", ".", "..") for part in candidate.parts):
        return False, "path contains unsafe traversal components"
    if re.search(r"[ .]$", candidate.name):
        return False, "path has trailing dot or space"
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as exc:
        return False, f"cannot resolve path: {exc}"
    if candidate.is_symlink() or _has_reparse_point(candidate):
        return False, "symlink or junction is not allowed"
    if not _allowed_exception(resolved, category):
        return False, "outside category allow-list"
    if any(_inside(resolved, root) for root in protected_roots()) and not _allowed_exception(
        resolved, category
    ):
        return False, "protected system path"
    return True, "allowed"


def is_safe_user_path(path: Path, scan_root: Path) -> tuple[bool, str]:
    """Validate a user-file path while keeping it inside the requested root."""
    candidate = Path(path)
    root = Path(scan_root)
    if not candidate.is_absolute() or not root.is_absolute():
        return False, "path and root must be absolute"
    try:
        resolved = candidate.resolve(strict=False)
        resolved_root = root.resolve(strict=False)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError):
        return False, "path escapes scan root"
    if candidate.is_symlink() or _has_reparse_point(candidate):
        return False, "symlink or junction is not allowed"
    if _user_protected(resolved):
        return False, "protected system path"
    return True, "allowed"

