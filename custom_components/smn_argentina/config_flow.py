"""Configuración desde la interfaz de SMN Argentina."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .api import SMNClient, SMNConnectionError, SMNError, SMNTokenError
from .const import (
    CONF_DEPARTMENT,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_PROVINCE,
    CONF_RADAR,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_MINUTES,
    MIN_SCAN_MINUTES,
    RADAR_AUTO,
    RADAR_MOSAIC,
    RADARS,
)
from .coordinator import scan_minutes

_LOGGER = logging.getLogger(__name__)

CONF_QUERY = "query"


def _label(loc: dict[str, Any]) -> str:
    dept = loc.get("department")
    name = loc.get("name", "")
    if dept and dept != name:
        name = f"{name} ({dept})"
    return f"{name}, {loc.get('province', '')}"


class SMNConfigFlow(ConfigFlow, domain=DOMAIN):
    """Elige una localidad por nombre o por la ubicación de Home Assistant."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SMNOptionsFlow:
        """Opciones: cada cuánto consultar al SMN."""
        return SMNOptionsFlow()

    def __init__(self) -> None:
        self._results: dict[str, dict[str, Any]] = {}

    def _client(self) -> SMNClient:
        return SMNClient(async_get_clientsession(self.hass))

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            query = (user_input.get(CONF_QUERY) or "").strip()
            try:
                if query:
                    results = await self._client().search_locations(query)
                else:
                    loc = await self._client().location_by_coord(
                        self.hass.config.latitude, self.hass.config.longitude
                    )
                    results = [
                        {
                            "id": int(loc["id"]),
                            "name": loc.get("name"),
                            "department": loc.get("department"),
                            "province": loc.get("province"),
                        }
                    ]
            except SMNTokenError as err:
                _LOGGER.warning("SMN: no se pudo obtener el token: %s", err)
                errors["base"] = "token"
            except SMNConnectionError as err:
                _LOGGER.warning("SMN: error de conexión: %s", err)
                errors["base"] = "cannot_connect"
            except (SMNError, KeyError, TypeError, ValueError):
                _LOGGER.exception("Error inesperado consultando el SMN")
                errors["base"] = "unknown"
            else:
                if not results:
                    errors[CONF_QUERY] = "no_results"
                elif len(results) == 1:
                    return await self._create(results[0])
                else:
                    self._results = {str(r["id"]): r for r in results}
                    return await self.async_step_pick()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Optional(CONF_QUERY, default=""): TextSelector()}),
            errors=errors,
        )

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._create(self._results[user_input[CONF_LOCATION_ID]])

        options = [
            SelectOptionDict(value=key, label=_label(loc)) for key, loc in self._results.items()
        ]
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION_ID): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                    )
                }
            ),
        )

    async def _create(self, loc: dict[str, Any]) -> ConfigFlowResult:
        await self.async_set_unique_id(str(loc["id"]))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=_label(loc),
            data={
                CONF_LOCATION_ID: int(loc["id"]),
                CONF_LOCATION_NAME: loc.get("name"),
                CONF_DEPARTMENT: loc.get("department"),
                CONF_PROVINCE: loc.get("province"),
            },
        )


class SMNOptionsFlow(OptionsFlow):
    """Permite elegir el intervalo de consulta (15 a 60 minutos)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            minutes = int(user_input[CONF_SCAN_INTERVAL])
            minutes = max(MIN_SCAN_MINUTES, min(MAX_SCAN_MINUTES, minutes))
            return self.async_create_entry(
                data={
                    CONF_SCAN_INTERVAL: minutes,
                    CONF_RADAR: user_input.get(CONF_RADAR, RADAR_AUTO),
                }
            )

        radar_options = [
            SelectOptionDict(value=RADAR_AUTO, label="El más cercano (automático)"),
            SelectOptionDict(value=RADAR_MOSAIC, label="Mosaico de todo el país"),
        ] + [
            SelectOptionDict(value=key, label=name)
            for key, (name, _lat, _lon) in sorted(RADARS.items(), key=lambda r: r[1][0])
        ]

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL, default=scan_minutes(self.config_entry)
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_MINUTES,
                            max=MAX_SCAN_MINUTES,
                            step=5,
                            mode=NumberSelectorMode.SLIDER,
                            unit_of_measurement="min",
                        )
                    ),
                    vol.Required(
                        CONF_RADAR,
                        default=self.config_entry.options.get(CONF_RADAR, RADAR_AUTO),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=radar_options, mode=SelectSelectorMode.DROPDOWN
                        )
                    ),
                }
            ),
        )
