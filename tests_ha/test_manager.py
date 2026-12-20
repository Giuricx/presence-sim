"""Test del motore e dell'interruttore dell'estensione Home Assistant."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as real_dt
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.presence_sim import manager as manager_module
from custom_components.presence_sim.const import (
    CONF_BEDTIME,
    CONF_EVENING_START,
    CONF_LIGHTS,
    CONF_TRACKED_PERSONS,
    CONF_USE_SUNSET,
    DOMAIN,
)

TZ = ZoneInfo("Europe/Rome")
NOW = datetime(2030, 6, 20, 17, 0, tzinfo=TZ)
NOW_UTC = NOW.astimezone(timezone.utc)

DEFAULT_DATA = {
    CONF_LIGHTS: ["light.a", "light.b", "light.c"],
    CONF_BEDTIME: "23:30",
    CONF_USE_SUNSET: True,
    CONF_EVENING_START: "18:00",
    CONF_TRACKED_PERSONS: [],
}


@pytest.fixture(autouse=True)
def home_and_time(hass: HomeAssistant, monkeypatch):
    """Casa a Milano e orologio fermo al 20 giugno 2030 alle 17:00."""
    hass.config.latitude = 45.4642
    hass.config.longitude = 9.19
    hass.config.time_zone = "Europe/Rome"

    class _FixedDt:
        @staticmethod
        def utcnow() -> datetime:
            return NOW_UTC

    monkeypatch.setattr(manager_module, "dt_util", _FixedDt)
    for entity_id, state in (
        ("light.a", "off"),
        ("light.b", "off"),
        ("light.c", "on"),
    ):
        hass.states.async_set(
            entity_id, state, {"friendly_name": entity_id.split(".")[1].title()}
        )


@pytest.fixture
def light_services(hass: HomeAssistant):
    """Registra finti servizi delle luci e ritorna le chiamate ricevute."""

    def install(fail_on_turn_on: str | None = None) -> list[tuple[str, list[str]]]:
        calls: list[tuple[str, list[str]]] = []

        async def record(call) -> None:
            raw = call.data.get("entity_id", [])
            entity_ids = [raw] if isinstance(raw, str) else list(raw)
            if fail_on_turn_on and call.service == "turn_on" and fail_on_turn_on in entity_ids:
                raise HomeAssistantError("guasto")
            calls.append((call.service, entity_ids))

        hass.services.async_register("light", "turn_on", record)
        hass.services.async_register("light", "turn_off", record)
        return calls

    return install


@pytest.fixture
def light_calls(light_services):
    return light_services()


async def setup_entry(hass: HomeAssistant, data: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, entry_id="test", data=dict(data or DEFAULT_DATA))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def switch_entity_id(hass: HomeAssistant) -> str:
    ids = hass.states.async_entity_ids("switch")
    assert len(ids) == 1
    return ids[0]


async def run_all_events(hass: HomeAssistant, manager) -> None:
    """Esegue subito tutti gli eventi pianificati, senza aspettare l'orologio."""
    manager._cancel_scheduled()
    while manager.running:
        await manager._async_handle_timer(NOW_UTC)
        manager._cancel_scheduled()
    await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_timer_turns_on_the_first_room(hass, light_calls, monkeypatch, freezer):
    freezer.move_to(NOW_UTC)
    monkeypatch.setattr(manager_module, "dt_util", real_dt)
    await setup_entry(hass)
    entity_id = switch_entity_id(hass)
    manager = hass.data[DOMAIN]["test"]
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    first = manager._events[0]

    async_fire_time_changed(hass, first.at)
    await hass.async_block_till_done()

    assert manager._next_index == 1
    assert light_calls and light_calls[0][0] == "turn_on"


@pytest.mark.asyncio
async def test_switch_runs_the_evening_and_restores_lights(hass, light_calls):
    await setup_entry(hass)
    entity_id = switch_entity_id(hass)
    manager = hass.data[DOMAIN]["test"]
    assert hass.states.get(entity_id).state == "off"

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert manager.running
    assert hass.states.get(entity_id).state == "on"

    await run_all_events(hass, manager)

    assert not manager.running
    assert hass.states.get(entity_id).state == "off"
    on_calls = [lamps for service, lamps in light_calls if service == "turn_on"]
    off_calls = [lamps for service, lamps in light_calls if service == "turn_off"]
    assert sorted(lamp for lamps in on_calls for lamp in lamps) == ["light.a", "light.b"]
    assert sorted(lamp for lamps in off_calls for lamp in lamps) == ["light.a", "light.b"]
    # light.c era già accesa: non viene mai toccata.
    assert all("light.c" not in lamps for _service, lamps in light_calls)
    # Senza aree, ogni lampada è una stanza da sola: una chiamata per lampada.
    assert all(len(lamps) == 1 for lamps in on_calls + off_calls)


@pytest.mark.asyncio
async def test_switch_off_stops_and_restores_only_simulation_lights(hass, light_calls):
    await setup_entry(hass)
    entity_id = switch_entity_id(hass)
    manager = hass.data[DOMAIN]["test"]
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    manager._cancel_scheduled()
    await manager._async_handle_timer(NOW_UTC)  # primo evento: accensione
    await hass.async_block_till_done()
    assert manager.running
    assert light_calls[-1][0] == "turn_on"
    lit_lamps = light_calls[-1][1]

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()

    assert not manager.running
    assert hass.states.get(entity_id).state == "off"
    assert light_calls[-1] == ("turn_off", lit_lamps)
    assert all("light.c" not in lamps for _service, lamps in light_calls)


@pytest.mark.asyncio
async def test_no_available_lights_keeps_simulation_off(hass, light_calls):
    hass.states.async_set("light.a", "on")
    hass.states.async_set("light.b", "on")
    await setup_entry(hass)
    entity_id = switch_entity_id(hass)
    manager = hass.data[DOMAIN]["test"]

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()

    assert not manager.running
    assert hass.states.get(entity_id).state == "off"
    assert light_calls == []


@pytest.mark.asyncio
async def test_error_on_one_light_does_not_stop_the_evening(hass, light_services):
    calls = light_services(fail_on_turn_on="light.a")
    await setup_entry(hass)
    entity_id = switch_entity_id(hass)
    manager = hass.data[DOMAIN]["test"]
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )

    await run_all_events(hass, manager)

    assert not manager.running
    assert ("turn_on", ["light.b"]) in calls
    assert ("turn_off", ["light.b"]) in calls
    assert not any("light.a" in lamps for _service, lamps in calls)


@pytest.mark.asyncio
async def test_simulation_starts_when_everyone_leaves_and_stops_on_return(hass, light_calls):
    hass.states.async_set("person.me", "home")
    data = {**DEFAULT_DATA, CONF_LIGHTS: ["light.a"], CONF_TRACKED_PERSONS: ["person.me"]}
    await setup_entry(hass, data)
    manager = hass.data[DOMAIN]["test"]
    entity_id = switch_entity_id(hass)
    assert not manager.running
    assert hass.states.get(entity_id).state == "off"

    hass.states.async_set("person.me", "not_home")
    await hass.async_block_till_done()
    assert manager.running
    assert hass.states.get(entity_id).state == "on"

    manager._cancel_scheduled()
    await manager._async_handle_timer(NOW_UTC)
    await hass.async_block_till_done()
    assert ("turn_on", ["light.a"]) in light_calls

    # Il telefono non risponde: non è un rientro a casa.
    hass.states.async_set("person.me", "unavailable")
    await hass.async_block_till_done()
    assert manager.running

    hass.states.async_set("person.me", "home")
    await hass.async_block_till_done()
    assert not manager.running
    assert hass.states.get(entity_id).state == "off"
    assert ("turn_off", ["light.a"]) in light_calls


@pytest.mark.asyncio
async def test_all_tracked_people_must_be_away(hass, light_calls):
    hass.states.async_set("person.a", "not_home")
    hass.states.async_set("person.b", "home")
    data = {
        **DEFAULT_DATA,
        CONF_LIGHTS: ["light.a"],
        CONF_TRACKED_PERSONS: ["person.a", "person.b"],
    }
    await setup_entry(hass, data)
    manager = hass.data[DOMAIN]["test"]
    assert not manager.running

    hass.states.async_set("person.b", "not_home")
    await hass.async_block_till_done()
    assert manager.running


@pytest.mark.asyncio
async def test_startup_while_away_starts_simulation(hass, light_calls):
    hass.states.async_set("person.me", "not_home")
    data = {**DEFAULT_DATA, CONF_LIGHTS: ["light.a"], CONF_TRACKED_PERSONS: ["person.me"]}
    await setup_entry(hass, data)
    manager = hass.data[DOMAIN]["test"]
    assert manager.running


@pytest.mark.asyncio
async def test_unload_stops_simulation(hass, light_calls):
    await setup_entry(hass)
    entity_id = switch_entity_id(hass)
    manager = hass.data[DOMAIN]["test"]
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    manager._cancel_scheduled()
    await manager._async_handle_timer(NOW_UTC)
    assert manager.running

    assert await hass.config_entries.async_unload("test")
    await hass.async_block_till_done()

    assert not manager.running
    assert light_calls[-1][0] == "turn_off"
