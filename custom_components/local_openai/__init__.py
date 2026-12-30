"""Three local Assist providers, with independent credentials."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import Endpoint
from .const import CHAT, PLATFORMS, STT, TTS

type LocalEntry = ConfigEntry[dict[str, Endpoint]]


async def async_setup_entry(hass: HomeAssistant, entry: LocalEntry) -> bool:
    session = async_get_clientsession(hass)
    entry.runtime_data = {
        service: Endpoint(session, entry.options[service])
        for service in (CHAT, STT, TTS)
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LocalEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
