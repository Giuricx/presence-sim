"""Test del raggruppamento delle lampade in stanze."""

from __future__ import annotations

import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er

from custom_components.presence_sim.manager import build_rooms


@pytest.mark.asyncio
async def test_build_rooms_uses_areas_and_keeps_other_lamps_alone(hass):
    area = ar.async_get(hass).async_create("Soggiorno")
    registry = er.async_get(hass)
    first = registry.async_get_or_create(
        "light", "test", "u1", suggested_object_id="salotto_a"
    ).entity_id
    second = registry.async_get_or_create(
        "light", "test", "u2", suggested_object_id="salotto_b"
    ).entity_id
    solo = registry.async_get_or_create(
        "light", "test", "u3", suggested_object_id="pianta"
    ).entity_id
    registry.async_update_entity(first, area_id=area.id)
    registry.async_update_entity(second, area_id=area.id)

    names = {first: "Divano", second: "Libreria", solo: "Pianta"}
    for entity_id, friendly_name in names.items():
        hass.states.async_set(entity_id, "off", {"friendly_name": friendly_name})

    rooms = build_rooms(hass, [first, second, solo])

    by_name = {room.name: room.lamps for room in rooms}
    assert by_name == {"Soggiorno": (first, second), "Pianta": (solo,)}


@pytest.mark.asyncio
async def test_build_rooms_handles_500_lamps(hass):
    entity_ids = [f"light.lampada_{index}" for index in range(500)]
    for entity_id in entity_ids:
        hass.states.async_set(entity_id, "off", {"friendly_name": entity_id})

    rooms = build_rooms(hass, entity_ids)

    assert len(rooms) == 500
    assert {room.lamps[0] for room in rooms} == set(entity_ids)
