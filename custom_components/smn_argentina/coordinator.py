"""Coordinador de actualizaciones de SMN Argentina."""

from __future__ import annotations

import asyncio
import copy
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import SMNClient, SMNError
from .const import (
    ALERTS_MAX_AGE,
    CONF_LOCATION_ID,
    CONF_SCAN_INTERVAL,
    CURRENT_MAX_AGE,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    FORECAST_MAX_AGE,
    MAX_SCAN_MINUTES,
    MIN_SCAN_MINUTES,
    SLOW_INTERVAL,
    STALE_AFTER,
)
from .parsing import ARG_TZ

_LOGGER = logging.getLogger(__name__)

PARTS = ("weather", "forecast", "alerts", "short_term", "heat", "cold")
# Partes que cambian pocas veces por día y se consultan cada SLOW_INTERVAL.
SLOW_PARTS = ("forecast", "heat", "cold")
# Margen para que una consulta "cada hora" no se saltee un ciclo por segundos.
_SLOW_MARGIN = timedelta(minutes=2)


def scan_minutes(entry: ConfigEntry) -> int:
    """Intervalo configurado, dentro de los límites permitidos."""
    value = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_MINUTES)
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = DEFAULT_SCAN_MINUTES
    return max(MIN_SCAN_MINUTES, min(MAX_SCAN_MINUTES, value))


@dataclass
class SMNData:
    """Datos de una localidad, con la hora en que se obtuvo cada parte."""

    weather: dict[str, Any] | None = None
    forecast: dict[str, Any] | None = None
    alerts: dict[str, Any] | None = None
    short_term: list[dict[str, Any]] | None = None
    heat: dict[str, Any] | None = None
    cold: dict[str, Any] | None = None
    fetched_at: dict[str, datetime] = field(default_factory=dict)

    # --- Antigüedad de los datos -----------------------------------------

    def observation_time(self) -> datetime | None:
        """Hora de la observación de la estación (tiempo presente)."""
        raw = (self.weather or {}).get("date")
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return None

    def observation_age(self, now: datetime | None = None) -> timedelta | None:
        obs = self.observation_time()
        if obs is None:
            return None
        return (now or dt_util.utcnow()) - obs

    def part_age(self, part: str, now: datetime | None = None) -> timedelta | None:
        fetched = self.fetched_at.get(part)
        if fetched is None:
            return None
        return (now or dt_util.utcnow()) - fetched

    def current_usable(self) -> bool:
        """El tiempo presente es lo bastante reciente para mostrarlo."""
        age = self.observation_age()
        return self.weather is not None and age is not None and age <= CURRENT_MAX_AGE

    def forecast_issued(self) -> datetime | None:
        """Hora en que el SMN emitió el pronóstico."""
        raw = (self.forecast or {}).get("updated")
        try:
            return datetime.fromisoformat(raw) if raw else None
        except ValueError:
            return None

    def forecast_usable(self) -> bool:
        if self.forecast is None:
            return False
        issued = self.forecast_issued() or self.fetched_at.get("forecast")
        return issued is not None and dt_util.utcnow() - issued <= FORECAST_MAX_AGE

    def alerts_usable(self, part: str = "alerts") -> bool:
        """Las alertas viejas son peligrosas: se ocultan antes que el resto."""
        age = self.part_age(part)
        return getattr(self, part) is not None and age is not None and age <= ALERTS_MAX_AGE

    def is_fresh(self) -> bool:
        """Observación de menos de STALE_AFTER y alertas al día."""
        age = self.observation_age()
        alerts_age = self.part_age("alerts")
        return (
            age is not None
            and age <= STALE_AFTER
            and alerts_age is not None
            and alerts_age <= STALE_AFTER
        )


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
            update_interval=timedelta(minutes=scan_minutes(entry)),
        )
        self.client = client
        self.location_id: int = int(entry.data[CONF_LOCATION_ID])
        self.area_id: int | None = None
        self.last_ok: datetime | None = None
        self.last_error: str | None = None
        self.last_error_at: datetime | None = None
        self.consecutive_failures = 0
        # Máxima y mínima de cada día, tal como las publicó el SMN. A la noche
        # el SMN deja vacías las del día en curso; con esto se siguen mostrando.
        self._day_temps: dict[str, dict[str, Any]] = {}

    def _remember_day_temps(self, forecast: dict[str, Any]) -> dict[str, Any]:
        """Guarda máx./mín. por día y completa las que el SMN dejó vacías."""
        today = dt_util.now(ARG_TZ).date().isoformat()
        forecast = copy.deepcopy(forecast)
        for day in forecast.get("forecast") or []:
            date = day.get("date")
            if not date:
                continue
            saved = self._day_temps.setdefault(date, {})
            for key in ("temp_max", "temp_min"):
                if day.get(key) is not None:
                    saved[key] = day[key]
                elif key in saved:
                    day[key] = saved[key]
        # Solo hace falta recordar desde hoy en adelante.
        self._day_temps = {d: v for d, v in self._day_temps.items() if d >= today}
        return forecast

    def _slow_due(self, part: str, now: datetime) -> bool:
        if self.data is None:
            return True
        fetched = self.data.fetched_at.get(part)
        if fetched is None or getattr(self.data, part) is None:
            return True
        return now - fetched >= SLOW_INTERVAL - _SLOW_MARGIN

    def _record_error(self, message: str) -> None:
        self.last_error = message
        self.last_error_at = dt_util.utcnow()

    async def _async_update_data(self) -> SMNData:
        client = self.client
        loc = self.location_id
        now = dt_util.utcnow()

        if self.area_id is None:
            try:
                info = await client.location(loc)
                self.area_id = (info.get("ref") or {}).get("area_id")
            except SMNError as err:
                _LOGGER.debug("No se pudo obtener el área de alertas: %s", err)

        calls: dict[str, Any] = {
            "weather": client.weather(loc),
            "alerts": client.alerts(loc),
            "short_term": client.short_term_warnings(loc),
        }
        if self._slow_due("forecast", now):
            calls["forecast"] = client.forecast(loc)
        if self.area_id is not None:
            if self._slow_due("heat", now):
                calls["heat"] = client.heat_alert(self.area_id)
            if self._slow_due("cold", now):
                calls["cold"] = client.cold_alert(self.area_id)

        values = await asyncio.gather(*calls.values(), return_exceptions=True)
        results = dict(zip(calls, values, strict=True))

        previous = self.data or SMNData()
        data = SMNData(fetched_at=dict(previous.fetched_at))
        errors: list[str] = []
        for part in PARTS:
            value = results.get(part)
            if part in results and not isinstance(value, BaseException) and value is not None:
                if part == "forecast":
                    value = self._remember_day_temps(value)
                setattr(data, part, value)
                data.fetched_at[part] = now
            else:
                # Se conserva el último dato bueno; cada entidad decide si
                # todavía es lo bastante reciente para mostrarlo.
                setattr(data, part, getattr(previous, part))
                if isinstance(value, BaseException):
                    errors.append(f"{part}: {value}")

        if data.alerts and self.area_id is None:
            self.area_id = data.alerts.get("area_id")

        if len(errors) == len(results):
            # Falló todo.
            self.consecutive_failures += 1
            message = "; ".join(sorted(set(e.split(": ", 1)[1] for e in errors)))
            self._record_error(message)
            if previous.weather is None and previous.forecast is None:
                raise UpdateFailed(f"No se pudieron obtener datos del SMN: {message}")
            _LOGGER.warning(
                "El SMN no respondió (falla %s seguida); se mantienen los últimos datos: %s",
                self.consecutive_failures,
                message,
            )
            return data

        if errors:
            self._record_error("; ".join(errors))
            _LOGGER.debug("Consultas al SMN fallidas: %s", errors)
        self.consecutive_failures = 0
        self.last_ok = now

        age = data.observation_age(now)
        if age is not None and age > STALE_AFTER:
            _LOGGER.info(
                "La última observación del SMN tiene %s minutos de antigüedad",
                int(age.total_seconds() // 60),
            )
        return data
