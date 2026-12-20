"""Modelli di base: lampade, stanze e configurazione della casa."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Lamp:
    """Una lampada controllabile tramite Home Assistant."""

    entity_id: str
    name: str
    brightness: int | None = None


@dataclass(frozen=True)
class Room:
    """Un gruppo di lampade che si accendono e si spengono insieme."""

    name: str
    lamps: tuple[Lamp, ...]
    min_on_minutes: int = 30
    max_on_minutes: int = 90


@dataclass(frozen=True)
class HomeConfig:
    latitude: float
    longitude: float
    timezone: ZoneInfo
    evening_start: time | None  # None = al tramonto
    bedtime: time


@dataclass(frozen=True)
class Config:
    home_assistant_url: str
    home: HomeConfig
    rooms: tuple[Room, ...]
    seed: int | None = None
