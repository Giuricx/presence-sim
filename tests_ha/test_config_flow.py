"""Test della configurazione guidata e della modifica delle impostazioni."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.presence_sim.const import (
    CONF_BEDTIME,
    CONF_EVENING_START,
    CONF_LIGHTS,
    CONF_TRACKED_PERSONS,
    CONF_USE_SUNSET,
    DOMAIN,
)


@pytest.mark.asyncio
async def test_config_flow_with_fixed_start_time(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "lights"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LIGHTS: []}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "lights"
    assert result["errors"] == {CONF_LIGHTS: "no_lights"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LIGHTS: ["light.a", "light.b"]}
    )
    assert result["step_id"] == "schedule"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BEDTIME: "23:30:00", CONF_USE_SUNSET: False}
    )
    assert result["step_id"] == "start_time"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EVENING_START: "18:30:00"}
    )
    assert result["step_id"] == "away"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TRACKED_PERSONS: ["person.me"]}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Presence Sim"
    entry = result["result"]
    assert entry.data == {
        CONF_LIGHTS: ["light.a", "light.b"],
        CONF_BEDTIME: "23:30:00",
        CONF_USE_SUNSET: False,
        CONF_EVENING_START: "18:30:00",
        CONF_TRACKED_PERSONS: ["person.me"],
    }


@pytest.mark.asyncio
async def test_config_flow_with_sunset_skips_start_time_and_blocks_second_instance(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LIGHTS: ["light.only"]}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BEDTIME: "23:00:00", CONF_USE_SUNSET: True}
    )
    assert result["step_id"] == "away"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["result"].data == {
        CONF_LIGHTS: ["light.only"],
        CONF_BEDTIME: "23:00:00",
        CONF_USE_SUNSET: True,
        CONF_EVENING_START: "18:00",
        CONF_TRACKED_PERSONS: [],
    }

    second = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert second["type"] == FlowResultType.ABORT
    assert second["reason"] == "single_instance_allowed"


@pytest.mark.asyncio
async def test_options_flow_updates_settings(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="test",
        data={
            CONF_LIGHTS: ["light.a"],
            CONF_BEDTIME: "23:30",
            CONF_USE_SUNSET: False,
            CONF_EVENING_START: "18:00",
            CONF_TRACKED_PERSONS: ["person.me"],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "lights"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_LIGHTS: ["light.x", "light.y"]}
    )
    assert result["step_id"] == "schedule"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_BEDTIME: "22:00:00", CONF_USE_SUNSET: True}
    )
    assert result["step_id"] == "away"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_TRACKED_PERSONS: []}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert entry.options == {
        CONF_LIGHTS: ["light.x", "light.y"],
        CONF_BEDTIME: "22:00:00",
        CONF_USE_SUNSET: True,
        CONF_EVENING_START: "18:00",
        CONF_TRACKED_PERSONS: [],
    }
