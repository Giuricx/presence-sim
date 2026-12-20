"""Pianificazione della serata per l'estensione Home Assistant."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .sunset import sunset_local

ACTION_ON = "on"
ACTION_OFF = "off"

# Minuti di attesa prima della prima stanza e tra l'accensione di una stanza e la successiva.
FIRST_ON_DELAY_MINUTES = (1.0, 8.0)
NEXT_ROOM_GAP_MINUTES = (5.0, 20.0)
# Durata di una stanza accesa, in minuti.
ROOM_ON_MINUTES = (30.0, 90.0)

# Usato solo se il sole non tramonta (per esempio d'estate oltre il circolo polare).
FALLBACK_EVENING_START_HOUR = 18


@dataclass(frozen=True)
class RoomPlan:
    """Un gruppo di lampade che si accendono e si spengono insieme."""

    name: str
    lamps: tuple[str, ...]


@dataclass(frozen=True)
class Event:
    """Un'azione della serata: accendere o spegnere le lampade di una stanza."""

    at: datetime
    action: str
    room: str
    lamps: tuple[str, ...]


def evening_window(
    now: datetime,
    *,
    timezone: ZoneInfo,
    latitude: float,
    longitude: float,
    use_sunset: bool,
    evening_start: time | None,
    bedtime: time,
) -> tuple[datetime, datetime]:
    """Ritorna (inizio finestra serale, ora di dormire) per il giorno locale di now."""
    day: date = now.astimezone(timezone).date()
    bedtime_at = datetime.combine(day, bedtime, tzinfo=timezone)
    if use_sunset:
        sunset = sunset_local(day, latitude, longitude, timezone)
        if sunset is None:
            sunset = datetime.combine(
                day, time(FALLBACK_EVENING_START_HOUR, 0), tzinfo=timezone
            )
        start = sunset.replace(second=0, microsecond=0)
    else:
        fallback = time(FALLBACK_EVENING_START_HOUR, 0)
        start = datetime.combine(day, evening_start or fallback, tzinfo=timezone)
    return start, bedtime_at


def plan_evening(
    rooms: list[RoomPlan],
    start: datetime,
    bedtime: datetime,
    now: datetime,
    rng: random.Random,
) -> list[Event]:
    """Crea gli eventi della serata a partire dalle stanze disponibili."""
    window_open = max(start, now.astimezone(start.tzinfo))
    if not rooms or window_open >= bedtime:
        return []

    shuffled = list(rooms)
    rng.shuffle(shuffled)
    events: list[Event] = []
    cursor = window_open
    for room in shuffled:
        if events:
            delay = rng.uniform(*NEXT_ROOM_GAP_MINUTES)
        else:
            delay = rng.uniform(*FIRST_ON_DELAY_MINUTES)
        on_at = cursor + timedelta(minutes=delay)
        if on_at >= bedtime:
            break
        duration = rng.uniform(*ROOM_ON_MINUTES)
        off_at = min(on_at + timedelta(minutes=duration), bedtime)
        events.append(Event(at=on_at, action=ACTION_ON, room=room.name, lamps=room.lamps))
        events.append(Event(at=off_at, action=ACTION_OFF, room=room.name, lamps=room.lamps))
        cursor = on_at
    events.sort(key=lambda event: (event.at, 0 if event.action == ACTION_OFF else 1))
    return events
