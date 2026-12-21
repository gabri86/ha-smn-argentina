"""Sensores de SMN Argentina."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ALERT_EVENTS,
    ALERT_LEVELS,
    LOCATION_ALERT_EVENTS,
    TEMPERATURE_ALERT_LEVELS,
)
from .coordinator import SMNConfigEntry, SMNCoordinator, SMNData
from .entity import SMNEntity
from .parsing import (
    ARG_TZ,
    alert_summary,
    alerts_for_day,
    describe_alert_events,
    event_level,
    phenomenon_icon,
    today_forecast,
)


@dataclass(frozen=True, kw_only=True)
class SMNSensorDescription(SensorEntityDescription):
    """Descripción de un sensor del SMN."""

    value_fn: Callable[[SMNData], Any]
    attrs_fn: Callable[[SMNData], dict[str, Any] | None] | None = None
    # Qué datos usa: decide si el sensor está disponible según su antigüedad.
    kind: str = "current"
    # Ícono que depende del valor (por ejemplo, polvo o humo).
    icon_fn: Callable[[SMNData], str | None] | None = None


_USABLE: dict[str, Callable[[SMNData], bool]] = {
    "current": lambda d: d.current_usable(),
    "forecast": lambda d: d.forecast_usable(),
    "alerts": lambda d: d.alerts_usable("alerts"),
    "short_term": lambda d: d.alerts_usable("short_term"),
    "heat": lambda d: d.alerts_usable("heat"),
    "cold": lambda d: d.alerts_usable("cold"),
}


def _w(data: SMNData) -> dict[str, Any]:
    return data.weather or {}


def _today(data: SMNData) -> dict[str, Any]:
    return today_forecast(data.forecast) or {}


def _today_rain_prob(data: SMNData) -> int | None:
    day = _today(data)
    values = []
    for period in ("early_morning", "morning", "afternoon", "night"):
        rng = (day.get(period) or {}).get("rain_prob_range")
        if isinstance(rng, list):
            values += [v for v in rng if isinstance(v, (int, float))]
    return max(values) if values else None


def _observation_time(data: SMNData) -> datetime | None:
    raw = _w(data).get("date")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def _level_name(level: Any, table: dict[int, str]) -> str | None:
    if level is None:
        return None
    return table.get(int(level), table[1])


def _alert_today(data: SMNData) -> str | None:
    if data.alerts is None:
        return None
    warning = alerts_for_day(data.alerts)
    return _level_name((warning or {}).get("max_level") or 1, ALERT_LEVELS)


def _alert_attrs(data: SMNData) -> dict[str, Any] | None:
    if not data.alerts:
        return None
    days = {}
    for warning in data.alerts.get("warnings") or []:
        days[warning.get("date")] = {
            "nivel": _level_name(warning.get("max_level") or 1, ALERT_LEVELS),
            "eventos": describe_alert_events(warning),
        }
    today = datetime.now(ARG_TZ).date().isoformat()
    return {
        "eventos_hoy": (days.get(today) or {}).get("eventos", []),
        "dias": days,
        "area_id": data.alerts.get("area_id"),
        "actualizado": data.alerts.get("updated"),
    }


def _event_sensor(event_id: int) -> SMNSensorDescription:
    key = ALERT_EVENTS[event_id]

    def value(data: SMNData) -> str | None:
        if data.alerts is None:
            return None
        return _level_name(event_level(alerts_for_day(data.alerts), event_id), ALERT_LEVELS)

    def attrs(data: SMNData) -> dict[str, Any] | None:
        if not data.alerts:
            return None
        return {
            w.get("date"): _level_name(event_level(w, event_id), ALERT_LEVELS)
            for w in data.alerts.get("warnings") or []
        }

    return SMNSensorDescription(
        key=f"alerta_{key}",
        kind="alerts",
        translation_key=f"alerta_{key}",
        device_class=SensorDeviceClass.ENUM,
        options=list(ALERT_LEVELS.values()),
        # La de tormentas sirve en casi todo el país: viene activada.
        entity_registry_enabled_default=(event_id == 41),
        value_fn=value,
        attrs_fn=attrs,
    )


SENSORS: tuple[SMNSensorDescription, ...] = (
    SMNSensorDescription(
        key="temperature",
        translation_key="temperatura",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: _w(d).get("temperature"),
    ),
    SMNSensorDescription(
        key="feels_like",
        translation_key="sensacion_termica",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: _w(d).get("feels_like"),
    ),
    SMNSensorDescription(
        key="humidity",
        translation_key="humedad",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: _w(d).get("humidity"),
    ),
    SMNSensorDescription(
        key="pressure",
        translation_key="presion",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        value_fn=lambda d: _w(d).get("pressure"),
    ),
    SMNSensorDescription(
        key="wind_speed",
        translation_key="velocidad_viento",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        value_fn=lambda d: (_w(d).get("wind") or {}).get("speed"),
    ),
    SMNSensorDescription(
        key="wind_bearing",
        translation_key="direccion_viento",
        native_unit_of_measurement=DEGREE,
        # Clase "dirección del viento" solo en versiones de HA que la tienen.
        device_class=getattr(SensorDeviceClass, "WIND_DIRECTION", None),
        state_class=getattr(SensorStateClass, "MEASUREMENT_ANGLE", None)
        if hasattr(SensorDeviceClass, "WIND_DIRECTION")
        else None,
        value_fn=lambda d: (_w(d).get("wind") or {}).get("deg"),
        attrs_fn=lambda d: {"direccion": (_w(d).get("wind") or {}).get("direction")},
    ),
    SMNSensorDescription(
        key="visibility",
        translation_key="visibilidad",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        value_fn=lambda d: _w(d).get("visibility"),
    ),
    SMNSensorDescription(
        key="condition",
        translation_key="estado",
        value_fn=lambda d: (_w(d).get("weather") or {}).get("description"),
        icon_fn=lambda d: phenomenon_icon((_w(d).get("weather") or {}).get("description")),
    ),
    SMNSensorDescription(
        key="observation_time",
        translation_key="hora_observacion",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_observation_time,
        attrs_fn=lambda d: {
            "estacion_id": _w(d).get("station_id"),
            "distancia_km": (_w(d).get("location") or {}).get("distance"),
        },
    ),
    SMNSensorDescription(
        key="temp_max_today",
        kind="forecast",
        translation_key="maxima_hoy",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: _today(d).get("temp_max"),
    ),
    SMNSensorDescription(
        key="temp_min_today",
        kind="forecast",
        translation_key="minima_hoy",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: _today(d).get("temp_min"),
    ),
    SMNSensorDescription(
        key="rain_probability_today",
        kind="forecast",
        translation_key="prob_lluvia_hoy",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=_today_rain_prob,
    ),
    SMNSensorDescription(
        key="alert_today",
        kind="alerts",
        translation_key="alerta_hoy",
        device_class=SensorDeviceClass.ENUM,
        options=list(ALERT_LEVELS.values()),
        value_fn=_alert_today,
        attrs_fn=_alert_attrs,
    ),
    SMNSensorDescription(
        key="alert_summary",
        kind="alerts",
        translation_key="resumen_alertas",
        value_fn=lambda d: alert_summary(alerts_for_day(d.alerts)) if d.alerts is not None else None,
        attrs_fn=lambda d: {
            w.get("date"): alert_summary(w) for w in (d.alerts or {}).get("warnings") or []
        },
    ),
    SMNSensorDescription(
        key="heat_alert",
        kind="heat",
        translation_key="alerta_calor",
        device_class=SensorDeviceClass.ENUM,
        options=list(TEMPERATURE_ALERT_LEVELS.values()),
        value_fn=lambda d: _level_name((d.heat or {}).get("level"), TEMPERATURE_ALERT_LEVELS)
        if d.heat
        else None,
    ),
    SMNSensorDescription(
        key="cold_alert",
        kind="cold",
        translation_key="alerta_frio",
        device_class=SensorDeviceClass.ENUM,
        options=list(TEMPERATURE_ALERT_LEVELS.values()),
        value_fn=lambda d: _level_name((d.cold or {}).get("level"), TEMPERATURE_ALERT_LEVELS)
        if d.cold
        else None,
    ),
    SMNSensorDescription(
        key="short_term_warnings",
        kind="short_term",
        translation_key="avisos_corto_plazo",
        value_fn=lambda d: len(d.short_term or []),
        attrs_fn=lambda d: {"avisos": d.short_term or []},
    ),
    *(_event_sensor(event_id) for event_id in LOCATION_ALERT_EVENTS),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SMNConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Agrega los sensores."""
    coordinator = entry.runtime_data
    async_add_entities(SMNSensor(coordinator, description) for description in SENSORS)


class SMNSensor(SMNEntity, SensorEntity):
    """Sensor del SMN."""

    entity_description: SMNSensorDescription

    def __init__(self, coordinator: SMNCoordinator, description: SMNSensorDescription) -> None:
        super().__init__(coordinator, description.key, "sensor", description.translation_key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        data = self.coordinator.data
        return (
            super().available
            and data is not None
            and _USABLE[self.entity_description.kind](data)
        )

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def icon(self) -> str | None:
        if self.entity_description.icon_fn is None or self.coordinator.data is None:
            return None
        return self.entity_description.icon_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None or self.coordinator.data is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
