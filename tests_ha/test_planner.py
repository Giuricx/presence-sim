"""Test del pianificatore dell'estensione Home Assistant (senza Home Assistant)."""

from __future__ import annotations

import itertools
import random
from datetime import datetime, time
from zoneinfo import ZoneInfo

from custom_components.presence_sim.planner import (
    ACTION_OFF,
    ACTION_ON,
    RoomPlan,
    evening_window,
    plan_evening,
)

TZ = ZoneInfo("Europe/Rome")
NOW = datetime(2030, 6, 20, 17, 0, tzinfo=TZ)
START = datetime(2030, 6, 20, 18, 0, tzinfo=TZ)
BEDTIME = datetime(2030, 6, 20, 23, 30, tzinfo=TZ)


def test_fixed_evening_window():
    start, bedtime = evening_window(
        NOW,
        timezone=TZ,
        latitude=45.4642,
        longitude=9.19,
        use_sunset=False,
        evening_start=time(18, 30),
        bedtime=time(23, 30),
    )
    assert start == datetime(2030, 6, 20, 18, 30, tzinfo=TZ)
    assert bedtime == BEDTIME


def test_sunset_evening_window():
    start, bedtime = evening_window(
        NOW,
        timezone=TZ,
        latitude=45.4642,
        longitude=9.19,
        use_sunset=True,
        evening_start=time(18, 0),
        bedtime=time(23, 30),
    )
    assert start.date() == NOW.date()
    assert start.hour == 21  # tramonto a Milano il 20 giugno
    assert start.second == 0
    assert bedtime == BEDTIME


def test_events_stay_inside_window_and_cover_all_rooms():
    rooms = [
        RoomPlan("soggiorno", ("light.a", "light.b")),
        RoomPlan("cucina", ("light.c",)),
        RoomPlan("camera", ("light.d",)),
    ]
    events = plan_evening(rooms, START, BEDTIME, NOW, random.Random(3))
    assert events
    assert all(START <= event.at <= BEDTIME for event in events)

    for room in rooms:
        room_events = [event for event in events if event.room == room.name]
        assert [event.action for event in room_events] == [ACTION_ON, ACTION_OFF]
        on_event, off_event = room_events
        assert on_event.lamps == room.lamps == off_event.lamps
        minutes_on = (off_event.at - on_event.at).total_seconds() / 60.0
        assert 30.0 <= minutes_on <= 90.0

    on_times = sorted(event.at for event in events if event.action == ACTION_ON)
    gaps = [(b - a).total_seconds() / 60.0 for a, b in itertools.pairwise(on_times)]
    assert all(5.0 <= gap <= 20.0 for gap in gaps)
    first_delay = (on_times[0] - START).total_seconds() / 60.0
    assert 1.0 <= first_delay <= 8.0


def test_nothing_is_planned_after_bedtime():
    rooms = [RoomPlan("cucina", ("light.c",))]
    assert plan_evening(rooms, BEDTIME, BEDTIME, BEDTIME, random.Random(1)) == []


def test_room_start_mid_evening_uses_current_time():
    now = datetime(2030, 6, 20, 20, 0, tzinfo=TZ)
    rooms = [RoomPlan("cucina", ("light.c",))]
    events = plan_evening(rooms, START, BEDTIME, now, random.Random(4))
    assert events
    assert events[0].at >= now


def test_500_lamps_in_50_rooms_are_planned_within_bedtime():
    rooms = [
        RoomPlan(f"stanza{i}", tuple(f"light.l{i}_{j}" for j in range(10)))
        for i in range(50)
    ]
    events = plan_evening(rooms, START, BEDTIME, NOW, random.Random(9))
    assert events
    assert all(event.at <= BEDTIME for event in events)
    planned_lamps = [
        lamp for event in events if event.action == ACTION_ON for lamp in event.lamps
    ]
    # Ogni stanza programmata è completa (10 lampade) e nessuna lampada si ripete.
    assert len(planned_lamps) == len(set(planned_lamps))
    assert len(planned_lamps) % 10 == 0
    assert 0 < len(planned_lamps) <= 500


def test_single_room_with_500_lamps():
    lamps = tuple(f"light.lampada_{index}" for index in range(500))
    events = plan_evening(
        [RoomPlan("casa", lamps)], START, BEDTIME, NOW, random.Random(1)
    )
    assert [event.action for event in events] == [ACTION_ON, ACTION_OFF]
    assert events[0].lamps == lamps == events[1].lamps
