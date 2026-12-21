from __future__ import annotations

import itertools
import random
from datetime import time, timedelta

from presence_sim.models import Lamp, Room
from presence_sim.planner import (
    ACTION_OFF,
    ACTION_ON,
    FIRST_ON_DELAY_MINUTES,
    NEXT_ROOM_GAP_MINUTES,
    evening_bounds,
    plan_evening,
)
from tests.helpers import at, make_config


def test_events_stay_inside_evening_window():
    config = make_config()
    now = at(17, 0)
    events = plan_evening(config, now, random.Random(1))
    window_start, bedtime = evening_bounds(config.home, now)
    assert window_start == at(18, 0)
    assert bedtime == at(23, 0)
    assert events
    assert all(window_start <= event.at <= bedtime for event in events)


def test_each_room_turns_on_then_off_with_a_realistic_duration():
    config = make_config()
    events = plan_evening(config, at(17, 0), random.Random(42))
    rooms = {room.name: room for room in config.rooms}
    assert {event.room for event in events} == set(rooms)

    for name, room in rooms.items():
        room_events = [event for event in events if event.room == name]
        assert [event.action for event in room_events] == [ACTION_ON, ACTION_OFF]
        on_event, off_event = room_events
        assert on_event.lamps == room.lamps
        assert off_event.lamps == room.lamps
        minutes_on = (off_event.at - on_event.at).total_seconds() / 60.0
        assert room.min_on_minutes <= minutes_on <= room.max_on_minutes


def test_rooms_start_one_after_another_with_a_random_gap():
    config = make_config()
    events = plan_evening(config, at(17, 0), random.Random(7))
    on_events = sorted((e for e in events if e.action == ACTION_ON), key=lambda e: e.at)
    assert len(on_events) == 3
    gaps = [
        (b.at - a.at).total_seconds() / 60.0 for a, b in itertools.pairwise(on_events)
    ]
    assert all(
        NEXT_ROOM_GAP_MINUTES[0] - 1e-6 <= gap <= NEXT_ROOM_GAP_MINUTES[1] + 1e-6 for gap in gaps
    )
    first_delay = (on_events[0].at - at(18, 0)).total_seconds() / 60.0
    assert FIRST_ON_DELAY_MINUTES[0] - 1e-6 <= first_delay <= FIRST_ON_DELAY_MINUTES[1] + 1e-6


def test_only_available_lamps_are_scheduled():
    config = make_config()
    events = plan_evening(
        config, at(17, 0), random.Random(3), available={"light.soggiorno", "light.cucina"}
    )
    assert {event.room for event in events} == {"soggiorno", "cucina"}
    assert all(
        lamp.entity_id in {"light.soggiorno", "light.cucina"}
        for event in events
        for lamp in event.lamps
    )


def test_room_without_available_lamps_is_skipped_but_other_lamps_are_used():
    config = make_config(
        rooms=(
            Room("salotto", (Lamp("light.a", "A"), Lamp("light.b", "B"))),
            Room("cucina", (Lamp("light.c", "C"),)),
        )
    )
    events = plan_evening(config, at(17, 0), random.Random(5), available={"light.b", "light.c"})
    on_lamps = {
        lamp.entity_id for event in events if event.action == ACTION_ON for lamp in event.lamps
    }
    assert on_lamps == {"light.b", "light.c"}


def test_nothing_is_planned_after_bedtime():
    config = make_config()
    assert plan_evening(config, at(23, 0), random.Random(1)) == []
    assert plan_evening(config, at(23, 30), random.Random(1)) == []


def test_start_in_the_middle_of_the_evening_uses_the_current_time():
    config = make_config()
    now = at(20, 0)
    events = plan_evening(config, now, random.Random(11))
    on_events = [event for event in events if event.action == ACTION_ON]
    assert len(on_events) == 3
    earliest = now + timedelta(minutes=FIRST_ON_DELAY_MINUTES[0])
    assert all(event.at >= earliest for event in on_events)


def test_last_room_is_switched_off_at_bedtime_at_the_latest():
    config = make_config(
        rooms=(Room("salotto", (Lamp("light.a", "A"),), min_on_minutes=60, max_on_minutes=80),),
        bedtime=time(19, 0),
    )
    events = plan_evening(config, at(17, 0), random.Random(2))
    off_event = next(event for event in events if event.action == ACTION_OFF)
    assert off_event.at == at(19, 0)


def test_sunset_is_used_as_window_start():
    config = make_config(evening_start=None)
    now = at(12, 0)
    events = plan_evening(config, now, random.Random(1))
    window_start, _ = evening_bounds(config.home, now)
    assert window_start.hour == 21  # tramonto a Milano il 20 giugno
    assert events[0].at >= window_start


def test_different_seeds_give_different_evenings():
    config = make_config()
    first = plan_evening(config, at(17, 0), random.Random(1))
    second = plan_evening(config, at(17, 0), random.Random(2))
    assert [(e.at, e.room) for e in first] != [(e.at, e.room) for e in second]
