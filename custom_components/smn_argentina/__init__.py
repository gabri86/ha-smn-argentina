"""Integración del Servicio Meteorológico Nacional (SMN) de Argentina."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SMNClient
from .coordinator import SMNConfigEntry, SMNCoordinator

PLATFORMS: list[Platform] = [
    Platform.WEATHER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.IMAGE,
]


async def async_setup_entry(hass: HomeAssistant, entry: SMNConfigEntry) -> bool:
    """Configura una localidad."""
    client = SMNClient(async_get_clientsession(hass))
    coordinator = SMNCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: SMNConfigEntry) -> None:
    """Recarga la entrada cuando cambia el intervalo."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SMNConfigEntry) -> bool:
    """Quita una localidad."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
