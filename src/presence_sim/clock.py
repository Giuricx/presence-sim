"""Orologio reale e interfaccia per un orologio finto (usato nei test)."""

from __future__ import annotations

import time as _time
from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...

    def sleep(self, seconds: float) -> None: ...


class SystemClock:
    """Orologio vero: legge l'ora di sistema e aspetta davvero."""

    def now(self) -> datetime:
        return datetime.now().astimezone()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            _time.sleep(seconds)
