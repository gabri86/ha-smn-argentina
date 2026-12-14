"""Coordinador de actualizaciones de SMN Argentina."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SMNClient, SMNError
from .const import CONF_LOCATION_ID, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass
class SMNData:
    """Datos de una localidad."""

    weather: dict[str, Any] | None = None
    forecast: dict[str, Any] | None = None
    alerts: dict[str, Any] | None = None
    short_term: list[dict[str, Any]] = field(default_factory=list)
    heat: dict[str, Any] | None = None
    cold: dict[str, Any] | None = None


type SMNConfigEntry = ConfigEntry[SMNCoordinator]


class SMNCoordinator(DataUpdateCoordinator[SMNData]):
    """Consulta el SMN cada 30 minutos para una localidad."""

    config_entry: SMNConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SMNConfigEntry, client: SMNClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.data[CONF_LOCATION_ID]}",
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = client
        self.location_id: int = int(entry.data[CONF_LOCATION_ID])
        self.area_id: int | None = None

    async def _async_update_data(self) -> SMNData:
        client = self.client
        loc = self.location_id

        if self.area_id is None:
            try:
                info = await client.location(loc)
                self.area_id = (info.get("ref") or {}).get("area_id")
            except SMNError as err:
                _LOGGER.debug("No se pudo obtener el área de alertas: %s", err)

        tasks = [
            client.weather(loc),
            client.forecast(loc),
            client.alerts(loc),
            client.short_term_warnings(loc),
        ]
        if self.area_id is not None:
            tasks += [client.heat_alert(self.area_id), client.cold_alert(self.area_id)]

        results = await asyncio.gather(*tasks, return_exceptions=True)
        weather, forecast = results[0], results[1]

        # Sin tiempo presente ni pronóstico, la actualización falla.
        if isinstance(weather, BaseException) and isinstance(forecast, BaseException):
            raise UpdateFailed(f"No se pudieron obtener datos del SMN: {weather}")

        def ok(value: Any) -> Any:
            if isinstance(value, BaseException):
                _LOGGER.debug("Consulta al SMN fallida: %s", value)
                return None
            return value

        previous = self.data or SMNData()
        data = SMNData(
            weather=ok(weather) or previous.weather,
            forecast=ok(forecast) or previous.forecast,
            alerts=ok(results[2]),
            short_term=ok(results[3]) or [],
        )
        if len(results) > 4:
            data.heat = ok(results[4])
            data.cold = ok(results[5])
        if data.alerts and self.area_id is None:
            self.area_id = data.alerts.get("area_id")
        return data
