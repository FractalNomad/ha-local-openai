"""Offline setup and options. No API discovery, key checks or catalogs."""

from collections.abc import Mapping
from typing import Any

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

# HA switched its form schema library during the 2026.x series.
try:
    from homeassistant.data_entry_flow import probatio as vol
except ImportError:
    import voluptuous as vol

from .const import (
    API_KEY,
    BASE_URL,
    CHAT,
    DOMAIN,
    LANGUAGE,
    MODEL,
    NAME,
    STT,
    TTS,
    VOICE,
)

CLEAR_KEY = "clear_key"


def _schema(current: Mapping, language: str):
    sections = {}
    for service in (CHAT, STT, TTS):
        values = current.get(service, {})
        names = [BASE_URL, MODEL]
        if service == TTS:
            names.append(VOICE)
        if service != CHAT:
            names.append(LANGUAGE)
        fields = {}
        for name in names:
            default = values.get(name, language if name == LANGUAGE else vol.UNDEFINED)
            fields[vol.Required(name, default=default)] = TextSelector()
        fields[vol.Optional(API_KEY)] = TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
        if values.get(API_KEY):
            fields[vol.Optional(CLEAR_KEY, default=False)] = bool
        sections[vol.Required(service)] = section(vol.Schema(fields))
    return vol.Schema(sections)


class LocalOpenAIFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={}, options=user_input)
        return self.async_show_form(
            step_id="user", data_schema=_schema({}, self.hass.config.language)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return LocalOptionsFlow()


class LocalOptionsFlow(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        current = self.config_entry.options
        if user_input is None:
            return self.async_show_form(
                step_id="init", data_schema=_schema(current, self.hass.config.language)
            )

        options = {}
        for service, submitted in user_input.items():
            fields = dict(submitted)
            if fields.pop(CLEAR_KEY, False):
                fields.pop(API_KEY, None)
            elif not fields.get(API_KEY) and (key := current[service].get(API_KEY)):
                fields[API_KEY] = key
            options[service] = fields
        return self.async_create_entry(title="", data=options)
