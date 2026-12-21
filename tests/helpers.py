"""Strumenti condivisi dai test: orologio finto e configurazioni pronte."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from presence_sim.models import Config, HomeConfig, Lamp, Room

TZ = ZoneInfo("Europe/Rome")


class FakeClock:
    """Orologio finto: sleep fa avanzare il tempo senza aspettare davvero."""

    def __init__(self, start: datetime) -> None:
        self.current = start
        self.on_sleep: Callable[[FakeClock], None] | None = None

    def now(self) -> datetime:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)
        if self.on_sleep is not None:
            self.on_sleep(self)


def at(hour: int, minute: int = 0, day: int = 20) -> datetime:
    """Un'ora del 20 giugno 2026 a Milano (ora legale)."""
    return datetime(2026, 6, day, hour, minute, tzinfo=TZ)


def make_config(rooms=None, evening_start=time(18, 0), bedtime=time(23, 0), seed=7) -> Config:
    """Configurazione di prova: 3 stanze con 1 lampada ciascuna, finestra 18:00-23:00."""
    if rooms is None:
        rooms = (
            Room(
                "soggiorno",
                (Lamp("light.soggiorno", "Soggiorno"),),
                min_on_minutes=40,
                max_on_minutes=80,
            ),
            Room("cucina", (Lamp("light.cucina", "Cucina"),), min_on_minutes=20, max_on_minutes=40),
            Room("camera", (Lamp("light.camera", "Camera"),), min_on_minutes=30, max_on_minutes=60),
        )
    return Config(
        home_assistant_url="http://homeassistant.local:8123",
        home=HomeConfig(
            latitude=45.4642,
            longitude=9.19,
            timezone=TZ,
            evening_start=evening_start,
            bedtime=bedtime,
        ),
        rooms=tuple(rooms),
        seed=seed,
    )
