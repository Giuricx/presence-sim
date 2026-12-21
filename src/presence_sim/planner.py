"""Pianificazione della serata: decide quando si accende e si spegne ogni stanza."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from .models import Config, HomeConfig, Lamp
from .sunset import sunset_local

ACTION_ON = "on"
ACTION_OFF = "off"

# Minuti di attesa prima della prima stanza e tra l'accensione di una stanza e la successiva.
FIRST_ON_DELAY_MINUTES = (1.0, 8.0)
NEXT_ROOM_GAP_MINUTES = (5.0, 20.0)

# Usato solo se il sole non tramonta (per esempio d'estate oltre il circolo polare).
FALLBACK_EVENING_START_HOUR = 18


@dataclass(frozen=True)
class Event:
    """Un'azione della serata: accendere o spegnere le lampade di una stanza."""

    at: datetime
    action: str
    room: str
    lamps: tuple[Lamp, ...]


def evening_bounds(home: HomeConfig, now: datetime) -> tuple[datetime, datetime]:
    """Ritorna (inizio finestra serale, ora di dormire) per il giorno locale di now."""
    day = now.astimezone(home.timezone).date()
    bedtime = datetime.combine(day, home.bedtime, tzinfo=home.timezone)
    if home.evening_start is not None:
        start = datetime.combine(day, home.evening_start, tzinfo=home.timezone)
    else:
        sunset = sunset_local(day, home.latitude, home.longitude, home.timezone)
        if sunset is None:
            sunset = datetime.combine(
                day, time(FALLBACK_EVENING_START_HOUR, 0), tzinfo=home.timezone
            )
        start = sunset.replace(second=0, microsecond=0)
    return start, bedtime


def plan_evening(
    config: Config,
    now: datetime,
    rng: random.Random,
    available: set[str] | None = None,
) -> list[Event]:
    """Crea gli eventi della serata.

    available: entità delle lampade spente adesso, che si possono usare.
    Se è None, vanno bene tutte (serve per l'anteprima del comando "plan").
    """
    start, bedtime = evening_bounds(config.home, now)
    local_now = now.astimezone(config.home.timezone)
    window_open = max(start, local_now)
    if window_open >= bedtime:
        return []

    rooms = list(config.rooms)
    rng.shuffle(rooms)
    events: list[Event] = []
    cursor = window_open
    for room in rooms:
        lamps = tuple(
            lamp for lamp in room.lamps if available is None or lamp.entity_id in available
        )
        if not lamps:
            continue
        if events:
            delay = rng.uniform(*NEXT_ROOM_GAP_MINUTES)
        else:
            delay = rng.uniform(*FIRST_ON_DELAY_MINUTES)
        on_at = cursor + timedelta(minutes=delay)
        if on_at >= bedtime:
            break
        duration = rng.uniform(room.min_on_minutes, room.max_on_minutes)
        off_at = min(on_at + timedelta(minutes=duration), bedtime)
        events.append(Event(at=on_at, action=ACTION_ON, room=room.name, lamps=lamps))
        events.append(Event(at=off_at, action=ACTION_OFF, room=room.name, lamps=lamps))
        cursor = on_at
    events.sort(key=lambda event: (event.at, 0 if event.action == ACTION_OFF else 1))
    return events
