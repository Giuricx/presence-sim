"""Lettura e validazione del file di configurazione TOML."""

from __future__ import annotations

import tomllib
from datetime import time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import Config, HomeConfig, Lamp, Room


class ConfigError(ValueError):
    """Errore nel file di configurazione, con un messaggio per l'utente."""


def load_config(path: str | Path) -> Config:
    file = Path(path)
    try:
        raw = file.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Non riesco a leggere il file di configurazione {file}: {exc}") from exc
    try:
        data = tomllib.loads(raw)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"File TOML non valido ({file}): {exc}") from exc
    return parse_config(data)


def parse_config(data: dict[str, Any]) -> Config:
    home_assistant = data.get("home_assistant")
    if not isinstance(home_assistant, dict):
        raise ConfigError('Manca la sezione [home_assistant] con la voce url = "http://...".')
    url = home_assistant.get("url")
    if not isinstance(url, str) or not url.strip():
        raise ConfigError(
            'La voce url in [home_assistant] non può essere vuota. '
            'Esempio: url = "http://homeassistant.local:8123".'
        )

    home = data.get("home")
    if not isinstance(home, dict):
        raise ConfigError("Manca la sezione [home] con latitude, longitude, timezone e bedtime.")

    latitude = home.get("latitude")
    if not _is_number(latitude) or not -90 <= latitude <= 90:
        raise ConfigError("home.latitude deve essere un numero tra -90 e 90.")
    longitude = home.get("longitude")
    if not _is_number(longitude) or not -180 <= longitude <= 180:
        raise ConfigError("home.longitude deve essere un numero tra -180 e 180.")

    timezone_name = home.get("timezone")
    if not isinstance(timezone_name, str) or not timezone_name.strip():
        raise ConfigError(
            'home.timezone deve essere un nome di fuso orario, per esempio "Europe/Rome".'
        )
    try:
        timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(
            f'Fuso orario non valido: {timezone_name!r}. Esempio: "Europe/Rome".'
        ) from None

    evening_raw = home.get("evening_start", "sunset")
    if evening_raw == "sunset":
        evening_start: time | None = None
    else:
        evening_start = _parse_clock(evening_raw, 'home.evening_start ("sunset" oppure HH:MM)')

    if "bedtime" not in home:
        raise ConfigError(
            'Manca home.bedtime, l\'ora in cui la simulazione finisce (per esempio "23:30").'
        )
    bedtime = _parse_clock(home["bedtime"], "home.bedtime")

    rooms_raw = data.get("rooms")
    if not isinstance(rooms_raw, list) or not rooms_raw:
        raise ConfigError("Serve almeno una [[rooms]] con almeno una lampada in [[rooms.lamps]].")
    rooms: list[Room] = []
    room_names: set[str] = set()
    lamp_entities: set[str] = set()
    for index, room_raw in enumerate(rooms_raw, start=1):
        rooms.append(_parse_room(room_raw, index, room_names, lamp_entities))

    seed = data.get("seed")
    if seed is not None and not _is_int(seed):
        raise ConfigError("seed deve essere un numero intero (serve solo per test e prove).")

    return Config(
        home_assistant_url=url.strip(),
        home=HomeConfig(
            latitude=float(latitude),
            longitude=float(longitude),
            timezone=timezone,
            evening_start=evening_start,
            bedtime=bedtime,
        ),
        rooms=tuple(rooms),
        seed=seed,
    )


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _parse_clock(value: Any, field: str) -> time:
    if isinstance(value, str):
        parts = value.split(":")
        if len(parts) == 2 and all(part.isdigit() for part in parts):
            try:
                return time(int(parts[0]), int(parts[1]))
            except ValueError:
                pass
    raise ConfigError(
        f'{field} non è un orario valido: {value!r}. Usa il formato HH:MM, per esempio "23:30".'
    )


def _parse_room(raw: Any, index: int, room_names: set[str], lamp_entities: set[str]) -> Room:
    label = f"rooms[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{label} deve essere una tabella [[rooms]].")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(f'{label}: manca il nome della stanza (name = "...").')
    name = name.strip()
    if name in room_names:
        raise ConfigError(f"Stanza duplicata: {name!r}.")
    room_names.add(name)

    min_on = raw.get("min_on_minutes", 30)
    max_on = raw.get("max_on_minutes", 90)
    for key, value in (("min_on_minutes", min_on), ("max_on_minutes", max_on)):
        if not _is_int(value) or value < 1:
            raise ConfigError(
                f"{label} ({name}): {key} deve essere un numero intero di minuti maggiore di zero."
            )
    if min_on > max_on:
        raise ConfigError(
            f"{label} ({name}): min_on_minutes non può essere maggiore di max_on_minutes."
        )

    lamps_raw = raw.get("lamps")
    if not isinstance(lamps_raw, list) or not lamps_raw:
        raise ConfigError(f"{label} ({name}): serve almeno una lampada in [[rooms.lamps]].")
    lamps: list[Lamp] = []
    for lamp_index, lamp_raw in enumerate(lamps_raw, start=1):
        lamp_label = f"{label} ({name}), lampada {lamp_index}"
        lamps.append(_parse_lamp(lamp_raw, lamp_label, lamp_entities))

    return Room(name=name, lamps=tuple(lamps), min_on_minutes=min_on, max_on_minutes=max_on)


def _parse_lamp(raw: Any, label: str, lamp_entities: set[str]) -> Lamp:
    if not isinstance(raw, dict):
        raise ConfigError(f"{label}: usa la tabella [[rooms.lamps]].")
    raw_entity = raw.get("entity_id")
    entity_id = raw_entity.strip() if isinstance(raw_entity, str) else ""
    if not entity_id.startswith("light.") or len(entity_id) <= len("light."):
        raise ConfigError(
            f'{label}: entity_id deve essere l\'entità di una luce di Home Assistant, '
            'per esempio "light.salotto".'
        )
    if entity_id in lamp_entities:
        raise ConfigError(f"Lampada duplicata: {entity_id}.")
    lamp_entities.add(entity_id)

    name = raw.get("name", entity_id.split(".", 1)[1])
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(f"{label}: name non può essere vuoto.")
    brightness = raw.get("brightness")
    if brightness is not None and (not _is_int(brightness) or not 1 <= brightness <= 255):
        raise ConfigError(f"{label}: brightness deve essere un numero intero tra 1 e 255.")
    return Lamp(entity_id=entity_id, name=name.strip(), brightness=brightness)
