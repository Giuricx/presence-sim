"""Calcolo dell'ora del tramonto, senza librerie esterne.

Usa l'algoritmo NOAA semplificato (zenit 90.833°, tramonto ufficiale).
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

_ZENITH_DEGREES = 90.833


def sunset_local(day: date, latitude: float, longitude: float, tz: ZoneInfo) -> datetime | None:
    """Tramonto del giorno `day` (data locale) nel fuso `tz`.

    Ritorna None se il sole non tramonta quel giorno (per esempio d'estate
    oltre il circolo polare).
    """
    utc_hours = _sunset_utc_hours(day, latitude, longitude)
    if utc_hours is None:
        return None
    noon = datetime.combine(day, time(12, 0), tzinfo=tz)
    offset = noon.utcoffset() or timedelta(0)
    local_hours = (utc_hours + offset.total_seconds() / 3600.0) % 24.0
    return datetime.combine(day, time(0, 0), tzinfo=tz) + timedelta(hours=local_hours)


def _sunset_utc_hours(day: date, latitude: float, longitude: float) -> float | None:
    """Ora del tramonto in UTC, in ore decimali dopo la mezzanotte UTC.

    Ritorna None se il sole non sorge o non tramonta.
    """
    day_number = day.timetuple().tm_yday
    longitude_hour = longitude / 15.0
    t = day_number + ((18.0 - longitude_hour) / 24.0)
    mean_anomaly = (0.9856 * t) - 3.289
    sun_longitude = (
        mean_anomaly
        + (1.916 * math.sin(math.radians(mean_anomaly)))
        + (0.020 * math.sin(math.radians(2.0 * mean_anomaly)))
        + 282.634
    ) % 360.0

    right_ascension = (
        math.degrees(math.atan(0.91764 * math.tan(math.radians(sun_longitude)))) % 360.0
    )
    longitude_quadrant = math.floor(sun_longitude / 90.0) * 90.0
    ascension_quadrant = math.floor(right_ascension / 90.0) * 90.0
    right_ascension = (right_ascension + longitude_quadrant - ascension_quadrant) / 15.0

    sin_declination = 0.39782 * math.sin(math.radians(sun_longitude))
    cos_declination = math.cos(math.asin(sin_declination))
    cos_hour_angle = (
        math.cos(math.radians(_ZENITH_DEGREES))
        - sin_declination * math.sin(math.radians(latitude))
    ) / (cos_declination * math.cos(math.radians(latitude)))
    if cos_hour_angle > 1.0 or cos_hour_angle < -1.0:
        return None

    hour_angle = math.degrees(math.acos(cos_hour_angle)) / 15.0
    local_sunset_time = hour_angle + right_ascension - (0.06571 * t) - 6.622
    return (local_sunset_time - longitude_hour) % 24.0
