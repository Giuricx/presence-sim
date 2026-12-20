"""Interruttore per avviare e fermare la simulazione dal pannello di Home Assistant."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .manager import PresenceSimManager


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    manager: PresenceSimManager = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PresenceSimSwitch(manager, entry)])


class PresenceSimSwitch(SwitchEntity):
    """Pulsante "Simulazione presenza": acceso mentre la simulazione è in corso."""

    _attr_has_entity_name = True
    _attr_translation_key = "simulation"
    _attr_should_poll = False

    def __init__(self, manager: PresenceSimManager, entry: ConfigEntry) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry.entry_id}_simulation"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Presence Sim",
            manufacturer="Presence Sim",
            model="Estensione Home Assistant",
        )

    @property
    def is_on(self) -> bool:
        return self._manager.running

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manager.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._manager.async_start()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._manager.async_stop()
        self.async_write_ha_state()
