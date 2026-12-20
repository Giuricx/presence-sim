from datetime import date
from zoneinfo import ZoneInfo

from presence_sim.sunset import sunset_local

ROME = ZoneInfo("Europe/Rome")
LONDON = ZoneInfo("Europe/London")
NEW_YORK = ZoneInfo("America/New_York")
OSLO = ZoneInfo("Europe/Oslo")


def minutes_of_day(value):
    return value.hour * 60 + value.minute + value.second / 60.0


def test_london_june_sunset():
    # Londra, 21 giugno: tramonto intorno alle 21:21 ora locale.
    result = sunset_local(date(2026, 6, 21), 51.5074, -0.1278, LONDON)
    assert result is not None
    assert result.date() == date(2026, 6, 21)
    assert abs(minutes_of_day(result) - (21 * 60 + 21)) <= 5


def test_london_december_sunset():
    # Londra, 21 dicembre: tramonto intorno alle 15:53 ora locale.
    result = sunset_local(date(2026, 12, 21), 51.5074, -0.1278, LONDON)
    assert result is not None
    assert abs(minutes_of_day(result) - (15 * 60 + 53)) <= 5


def test_milan_summer_sunset():
    # Milano, 21 giugno: tramonto intorno alle 21:15 (ora legale).
    result = sunset_local(date(2026, 6, 21), 45.4642, 9.19, ROME)
    assert result is not None
    assert result.utcoffset().total_seconds() == 2 * 3600
    assert abs(minutes_of_day(result) - (21 * 60 + 15)) <= 8


def test_new_york_summer_sunset_stays_on_local_day():
    # New York, 21 giugno: tramonto intorno alle 20:31 (ora legale).
    result = sunset_local(date(2026, 6, 21), 40.7128, -74.006, NEW_YORK)
    assert result is not None
    assert result.date() == date(2026, 6, 21)
    assert abs(minutes_of_day(result) - (20 * 60 + 31)) <= 8


def test_midnight_sun_has_no_sunset():
    # Tromsø, 21 giugno: il sole non tramonta.
    assert sunset_local(date(2026, 6, 21), 69.6492, 18.9553, OSLO) is None
