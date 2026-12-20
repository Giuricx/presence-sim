"""Motore della simulazione dentro Home Assistant."""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from datetime import datetime, time, timezone
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event as HaEvent
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BEDTIME,
    CONF_EVENING_START,
    CONF_LIGHTS,
    CONF_TRACKED_PERSONS,
    CONF_USE_SUNSET,
    DEFAULT_BEDTIME,
    DEFAULT_EVENING_START,
)
from .planner import ACTION_ON, Event, RoomPlan, evening_window, plan_evening

_LOGGER = logging.getLogger(__name__)

HOME_STATE = "home"
NOT_AWAY_STATES = (HOME_STATE, "unavailable", "unknown")


def _parse_time(value: Any, default: str) -> time:
    if isinstance(value, str):
        try:
            return time.fromisoformat(value)
        except ValueError:
            pass
    return time.fromisoformat(default)


def _is_away(state: State | None) -> bool:
    return state is not None and state.state not in NOT_AWAY_STATES


def _area_id(entity_registry: Any, device_registry: Any, entity_id: str) -> str | None:
    entry = entity_registry.async_get(entity_id)
    if entry is None:
        return None
    if entry.area_id is not None:
        return entry.area_id
    if entry.device_id is not None:
        device = device_registry.async_get(entry.device_id)
        if device is not None:
            return device.area_id
    return None


def build_rooms(hass: HomeAssistant, entity_ids: list[str]) -> list[RoomPlan]:
    """Raggruppa le lampade in stanze usando le aree di Home Assistant.

    Una lampada senza area diventa una stanza da sola, con il suo nome.
    """
    entity_registry = er.async_get(hass)
    area_registry = ar.async_get(hass)
    device_registry = dr.async_get(hass)
    by_area: dict[str, list[str]] = {}
    rooms: list[RoomPlan] = []
    for entity_id in entity_ids:
        area_id = _area_id(entity_registry, device_registry, entity_id)
        if area_id is not None:
            by_area.setdefault(area_id, []).append(entity_id)
            continue
        state = hass.states.get(entity_id)
        name = str(state.attributes.get("friendly_name") or entity_id) if state else entity_id
        rooms.append(RoomPlan(name=name, lamps=(entity_id,)))
    for area_id, lamps in by_area.items():
        area = area_registry.async_get_area(area_id)
        rooms.append(RoomPlan(name=area.name if area else area_id, lamps=tuple(lamps)))
    return rooms


class PresenceSimManager:
    """Esegue una serata di simulazione e riporta le luci allo stato iniziale."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._running = False
        self._events: list[Event] = []
        self._next_index = 0
        self._cancel_timer: Callable[[], None] | None = None
        self._turned_on: set[str] = set()
        self._listeners: list[Callable[[], None]] = []

    @property
    def running(self) -> bool:
        return self._running

    @property
    def settings(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Registra una funzione da chiamare quando cambia lo stato della simulazione."""
        self._listeners.append(listener)

        @callback
        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def async_setup_away_tracking(self) -> None:
        """Avvia e ferma la simulazione quando le persone escono e rientrano."""
        tracked = list(self.settings.get(CONF_TRACKED_PERSONS, []))
        if not tracked:
            return
        self.entry.async_on_unload(
            async_track_state_change_event(self.hass, tracked, self._handle_person_change)
        )

    def _tracked_person_states(self) -> list[State | None]:
        tracked = self.settings.get(CONF_TRACKED_PERSONS, [])
        return [self.hass.states.get(entity_id) for entity_id in tracked]

    async def async_start_if_away(self) -> None:
        states = self._tracked_person_states()
        if states and all(_is_away(state) for state in states):
            await self.async_start()

    @callback
    def _handle_person_change(self, _event: HaEvent) -> None:
        states = self._tracked_person_states()
        if not states:
            return
        if any(state is not None and state.state == HOME_STATE for state in states):
            if self._running:
                self.hass.async_create_task(self.async_stop())
            return
        if all(_is_away(state) for state in states) and not self._running:
            self.hass.async_create_task(self.async_start())

    def _available_lamps(self, entity_ids: list[str]) -> list[str]:
        """Lampade spente adesso: quelle già accese non vengono toccate."""
        available: list[str] = []
        for entity_id in entity_ids:
            state = self.hass.states.get(entity_id)
            if state is not None and state.state == "off":
                available.append(entity_id)
        return available

    async def async_start(self) -> None:
        """Pianifica e avvia la serata di oggi."""
        if self._running:
            return
        settings = self.settings
        tz = ZoneInfo(self.hass.config.time_zone)
        now = dt_util.utcnow().astimezone(tz)
        start, bedtime = evening_window(
            now,
            timezone=tz,
            latitude=self.hass.config.latitude,
            longitude=self.hass.config.longitude,
            use_sunset=bool(settings.get(CONF_USE_SUNSET, True)),
            evening_start=_parse_time(
                settings.get(CONF_EVENING_START), DEFAULT_EVENING_START
            ),
            bedtime=_parse_time(settings.get(CONF_BEDTIME), DEFAULT_BEDTIME),
        )
        available = self._available_lamps(list(settings.get(CONF_LIGHTS, [])))
        rooms = build_rooms(self.hass, available)
        events = plan_evening(rooms, start, bedtime, now, random.Random())
        if not events:
            _LOGGER.info(
                "Nessuna luce da simulare: la finestra serale è finita o le luci sono già accese"
            )
            return
        self._running = True
        self._events = events
        self._next_index = 0
        self._turned_on = set()
        _LOGGER.info(
            "Simulazione avviata: %d azioni tra le %s e le %s",
            len(events),
            start.strftime("%H:%M"),
            bedtime.strftime("%H:%M"),
        )
        self._notify()
        self._schedule_next()

    async def async_stop(self) -> None:
        """Ferma la simulazione e spegne solo le luci accese da lei."""
        await self._async_stop("Simulazione fermata: luci riportate allo stato iniziale")

    async def _async_finish(self) -> None:
        await self._async_stop("Serata completata: tutte le luci della simulazione sono spente")

    async def _async_stop(self, message: str) -> None:
        if not self._running:
            return
        self._running = False
        self._cancel_scheduled()
        await self._async_restore()
        self._events = []
        self._next_index = 0
        _LOGGER.info(message)
        self._notify()

    def _schedule_next(self) -> None:
        event = self._events[self._next_index]
        self._cancel_timer = async_track_point_in_utc_time(
            self.hass, self._async_handle_timer, event.at.astimezone(timezone.utc)
        )

    @callback
    def _cancel_scheduled(self) -> None:
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None

    async def _async_handle_timer(self, _now: datetime) -> None:
        self._cancel_timer = None
        if not self._running:
            return
        event = self._events[self._next_index]
        self._next_index += 1
        await self._async_apply(event)
        if not self._running:
            return
        if self._next_index >= len(self._events):
            await self._async_finish()
            return
        self._schedule_next()

    async def _async_apply(self, event: Event) -> None:
        stamp = event.at.strftime("%H:%M")
        if event.action == ACTION_ON:
            lamps = list(event.lamps)
            try:
                await self._async_light_call("turn_on", lamps)
            except Exception as exc:  # noqa: BLE001 - un errore non ferma la serata
                _LOGGER.warning("%s errore accensione %s: %s", stamp, event.room, exc)
                return
            self._turned_on.update(lamps)
            _LOGGER.info("%s accendo %s (%d luci)", stamp, event.room, len(lamps))
            return
        lamps = [entity_id for entity_id in event.lamps if entity_id in self._turned_on]
        if not lamps:
            return
        try:
            await self._async_light_call("turn_off", lamps)
        except Exception as exc:  # noqa: BLE001 - un errore non ferma la serata
            _LOGGER.warning("%s errore spegnimento %s: %s", stamp, event.room, exc)
            return
        self._turned_on.difference_update(lamps)
        _LOGGER.info("%s spengo %s (%d luci)", stamp, event.room, len(lamps))

    async def _async_restore(self) -> None:
        lamps = sorted(self._turned_on)
        if not lamps:
            return
        try:
            await self._async_light_call("turn_off", lamps)
        except Exception as exc:  # noqa: BLE001 - prova comunque a ripristinare
            _LOGGER.warning("Errore spegnimento luci della simulazione: %s", exc)
            return
        self._turned_on.clear()

    async def _async_light_call(self, service: str, entity_ids: list[str]) -> None:
        await self.hass.services.async_call(
            "light",
            service,
            {},
            blocking=True,
            target={"entity_id": entity_ids},
        )
