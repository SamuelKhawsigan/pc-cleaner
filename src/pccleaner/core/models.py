from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    description: str
    safe: bool
    needs_admin: bool = False
    allowed_roots: tuple[Path, ...] = ()
    resolver: Callable[[], tuple[Path, ...]] | None = None

    def paths(self) -> tuple[Path, ...]:
        return self.resolver() if self.resolver else self.allowed_roots


@dataclass(frozen=True)
class ScanItem:
    path: Path
    size: int
    mtime: datetime
    category_id: str


@dataclass
class ScanResult:
    category_id: str
    items: list[ScanItem] = field(default_factory=list)
    total_size: int = 0
    skipped: list[tuple[Path, str]] = field(default_factory=list)


@dataclass
class CleanResult:
    freed_bytes: int = 0
    deleted_count: int = 0
    failed: list[tuple[Path, str]] = field(default_factory=list)
    dry_run: bool = True
