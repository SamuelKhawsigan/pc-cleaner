from __future__ import annotations

from abc import ABC, abstractmethod


class PlatformAdapter(ABC):
    @abstractmethod
    def empty_recycle_bin(self) -> None:
        raise NotImplementedError

