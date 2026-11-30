from __future__ import annotations

from .base import PlatformAdapter


class LinuxAdapter(PlatformAdapter):
    def empty_recycle_bin(self) -> None:
        raise NotImplementedError("Linux support is planned for a later phase")

