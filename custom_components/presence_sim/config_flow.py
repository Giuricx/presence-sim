"""Configurazione guidata dall'interfaccia di Home Assistant."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import BooleanSelector, EntitySelector, TimeSelector

from .const import (
    CONF_BEDTIME,
    CONF_EVENING_START,
    CONF_LIGHTS,
    CONF_TRACKED_PERSONS,
    CONF_USE_SUNSET,
    DEFAULT_BEDTIME,
    DEFAULT_EVENING_START,
    DOMAIN,
)

LIGHTS_SELECTOR = EntitySelector({"domain": "light", "multiple": True})
PERSONS_SELECTOR = EntitySelector(
    {"domain": ["person", "device_tracker"], "multiple": True}
)


class _SettingsFlow:
    """Passi comuni alla prima configurazione e alla modifica delle impostazioni."""

    _data: dict[str, Any]

    def _finish(self) -> FlowResult:
        raise NotImplementedError

    async def async_step_lights(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            lights = list(dict.fromkeys(user_input.get(CONF_LIGHTS, [])))
            if not lights:
                errors[CONF_LIGHTS] = "no_lights"
            else:
                self._data[CONF_LIGHTS] = lights
                return await self.async_step_schedule()
        return self.async_show_form(
            step_id="lights",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LIGHTS, default=self._data.get(CONF_LIGHTS, [])
                    ): LIGHTS_SELECTOR
                }
            ),
            errors=errors,
        )

    async def async_step_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            self._data[CONF_BEDTIME] = user_input[CONF_BEDTIME]
            self._data[CONF_USE_SUNSET] = bool(user_input[CONF_USE_SUNSET])
            if self._data[CONF_USE_SUNSET]:
                return await self.async_step_away()
            return await self.async_step_start_time()
        return self.async_show_form(
            step_id="schedule",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_BEDTIME,
                        default=self._data.get(CONF_BEDTIME, DEFAULT_BEDTIME),
                    ): TimeSelector(),
                    vol.Required(
                        CONF_USE_SUNSET,
                        default=self._data.get(CONF_USE_SUNSET, True),
                    ): BooleanSelector(),
                }
            ),
        )

    async def async_step_start_time(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            self._data[CONF_EVENING_START] = user_input[CONF_EVENING_START]
            return await self.async_step_away()
        return self.async_show_form(
            step_id="start_time",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EVENING_START,
                        default=self._data.get(CONF_EVENING_START, DEFAULT_EVENING_START),
                    ): TimeSelector()
                }
            ),
        )

    async def async_step_away(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            self._data[CONF_TRACKED_PERSONS] = list(
                dict.fromkeys(user_input.get(CONF_TRACKED_PERSONS, []))
            )
            self._data.setdefault(CONF_EVENING_START, DEFAULT_EVENING_START)
            return self._finish()
        return self.async_show_form(
            step_id="away",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_TRACKED_PERSONS,
                        default=self._data.get(CONF_TRACKED_PERSONS, []),
                    ): PERSONS_SELECTOR
                }
            ),
        )


class PresenceSimConfigFlow(_SettingsFlow, config_entries.ConfigFlow, domain=DOMAIN):
    """Prima configurazione: si aggiunge l'estensione e si seguono i passi."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return await self.async_step_lights()

    def _finish(self) -> FlowResult:
        return self.async_create_entry(title="Presence Sim", data=dict(self._data))

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return PresenceSimOptionsFlow()


class PresenceSimOptionsFlow(_SettingsFlow, config_entries.OptionsFlow):
    """Modifica delle impostazioni dal pulsante Configura."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        self._data = {**self.config_entry.data, **self.config_entry.options}
        return await self.async_step_lights()

    def _finish(self) -> FlowResult:
        return self.async_create_entry(title="", data=dict(self._data))
