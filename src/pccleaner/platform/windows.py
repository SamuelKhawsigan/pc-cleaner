from __future__ import annotations

import ctypes

from .base import PlatformAdapter


class WindowsAdapter(PlatformAdapter):
    def empty_recycle_bin(self) -> None:
        if not hasattr(ctypes, "windll"):
            raise NotImplementedError("Windows API is unavailable on this platform")
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x00000007)

