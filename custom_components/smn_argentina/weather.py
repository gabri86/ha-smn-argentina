"""Entidad de clima de SMN Argentina."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.sun import is_up

from .coordinator import SMNConfigEntry, SMNCoordinator
from .entity import SMNEntity
from .parsing import build_daily_forecast, build_period_forecast, condition_from_description


async def async_setup_entry(
    hass: HomeAssistant, entry: SMNConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Agrega la entidad de clima."""
    async_add_entities([SMNWeather(entry.runtime_data)])


class SMNWeather(SMNEntity, WeatherEntity):
    """Tiempo presente y pronóstico del SMN."""

    _attr_name = None  # usa el nombre del dispositivo
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_visibility_unit = UnitOfLength.KILOMETERS
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(self, coordinator: SMNCoordinator) -> None:
        super().__init__(coordinator, "weather", "weather")

    @property
    def available(self) -> bool:
        data = self.coordinator.data
        return (
            super().available
            and data is not None
            and (data.current_usable() or data.forecast_usable())
        )

    @property
    def _current(self) -> dict[str, Any]:
        """Tiempo presente, solo si no es demasiado viejo."""
        data = self.coordinator.data
        if data is None or not data.current_usable():
            return {}
        return data.weather or {}

    @property
    def condition(self) -> str | None:
        desc = (self._current.get("weather") or {}).get("description")
        return condition_from_description(desc, is_up(self.hass))

    @property
    def native_temperature(self) -> float | None:
        return self._current.get("temperature")

    @property
    def native_apparent_temperature(self) -> float | None:
        return self._current.get("feels_like")

    @property
    def humidity(self) -> float | None:
        return self._current.get("humidity")

    @property
    def native_pressure(self) -> float | None:
        return self._current.get("pressure")

    @property
    def native_wind_speed(self) -> float | None:
        return (self._current.get("wind") or {}).get("speed")

    @property
    def wind_bearing(self) -> float | str | None:
        return (self._current.get("wind") or {}).get("deg")

    @property
    def native_visibility(self) -> float | None:
        return self._current.get("visibility")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Texto del SMN, que puede incluir polvo, humo o ceniza."""
        desc = (self._current.get("weather") or {}).get("description")
        return {"descripcion_smn": desc} if desc else None

    async def async_forecast_daily(self) -> list[Forecast] | None:
        data = self.coordinator.data
        if data is None or not data.forecast_usable():
            return None
        return build_daily_forecast(data.forecast)  # type: ignore[return-value]

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Pronóstico en bloques de 6 horas (así lo publica el SMN)."""
        data = self.coordinator.data
        if data is None or not data.forecast_usable():
            return None
        entries = build_period_forecast(data.forecast)
        for entry in entries:
            entry.pop("is_daytime", None)
        return entries  # type: ignore[return-value]

    @callback
    def _handle_coordinator_update(self) -> None:
        super()._handle_coordinator_update()
        self.hass.async_create_task(self.async_update_listeners(None))
