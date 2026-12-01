from __future__ import annotations

import os
from pathlib import Path

from .models import Category


def _env(name: str, fallback: str | Path = "") -> Path:
    value = os.environ.get(name, str(fallback))
    return Path(value) if value else Path("__missing__")


def _chrome() -> tuple[Path, ...]:
    local = _env("LOCALAPPDATA")
    return (local / "Google/Chrome/User Data/Default/Cache",)


def _edge() -> tuple[Path, ...]:
    return (_env("LOCALAPPDATA") / "Microsoft/Edge/User Data/Default/Cache",)


def _firefox() -> tuple[Path, ...]:
    profiles = _env("LOCALAPPDATA") / "Mozilla/Firefox/Profiles"
    if not profiles.exists():
        return ()
    return tuple(path / "cache2" for path in profiles.iterdir() if path.is_dir())


def _thumbnails() -> tuple[Path, ...]:
    explorer = _env("LOCALAPPDATA") / "Microsoft/Windows/Explorer"
    if not explorer.exists():
        return ()
    return tuple(explorer.glob("thumbcache_*.db"))


def _brave() -> tuple[Path, ...]:
    return (_env("LOCALAPPDATA") / "BraveSoftware/Brave-Browser/User Data/Default/Cache",)


def get_categories() -> dict[str, Category]:
    local = _env("LOCALAPPDATA")
    windir = _env("WINDIR", r"C:\Windows")
    appdata = _env("APPDATA")
    categories = [
        Category("temp", "User Temp", "Temporary files", True, allowed_roots=(_env("TEMP"),)),
        Category(
            "windows-temp",
            "Windows Temp",
            "Windows temporary files",
            True,
            True,
            (windir / "Temp",),
        ),
        Category(
            "thumbs", "Thumbnail Cache", "Windows Explorer thumbnails", True, resolver=_thumbnails
        ),
        Category(
            "chrome-cache", "Chrome Cache", "Chrome cache files only", True, allowed_roots=_chrome()
        ),
        Category("edge-cache", "Edge Cache", "Edge cache files only", True, allowed_roots=_edge()),
        Category(
            "firefox-cache",
            "Firefox Cache",
            "Firefox cache files only",
            True,
            allowed_roots=_firefox(),
        ),
        Category(
            "brave-cache", "Brave Cache", "Brave cache files only", True, allowed_roots=_brave()
        ),
        Category(
            "windows-update",
            "Windows Update Download",
            "Downloaded update packages",
            True,
            True,
            (windir / "SoftwareDistribution/Download",),
        ),
        Category(
            "crash-dumps",
            "Crash Dumps",
            "Application crash dumps",
            True,
            allowed_roots=(local / "CrashDumps",),
        ),
        Category(
            "wer",
            "Error Reports",
            "Windows Error Reporting files",
            True,
            allowed_roots=(local / "Microsoft/Windows/WER",),
        ),
        Category(
            "npm", "npm Cache", "Node package cache", False, allowed_roots=(local / "npm-cache",)
        ),
        Category(
            "pip", "pip Cache", "Python package cache", False, allowed_roots=(local / "pip/Cache",)
        ),
        Category(
            "gradle",
            "Gradle Cache",
            "Gradle dependency cache",
            False,
            allowed_roots=(Path.home() / ".gradle/caches",),
        ),
        Category(
            "nuget",
            "NuGet Cache",
            "NuGet package cache",
            False,
            allowed_roots=(appdata / "NuGet/Cache",),
        ),
    ]
    return {category.id: category for category in categories}
