"""Sensor de diagnóstico: ¿los datos del SMN están al día?"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import STALE_AFTER
from .coordinator import SMNConfigEntry, SMNCoordinator
from .entity import SMNEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SMNConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Agrega el sensor de diagnóstico."""
    async_add_entities([SMNDataFreshSensor(entry.runtime_data)])


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


class SMNDataFreshSensor(SMNEntity, BinarySensorEntity):
    """Encendido si la última observación tiene menos de 2 h y el SMN responde."""

    _attr_translation_key = "datos_actualizados"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SMNCoordinator) -> None:
        super().__init__(coordinator, "data_fresh", "binary_sensor", "datos_actualizados")

    @property
    def available(self) -> bool:
        # Siempre disponible: justamente informa cuando el SMN falla.
        return True

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        return (
            self.coordinator.last_update_success
            and self.coordinator.consecutive_failures == 0
            and data is not None
            and data.is_fresh()
        )

    @property
    def icon(self) -> str:
        return "mdi:cloud-check-outline" if self.is_on else "mdi:cloud-alert-outline"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coordinator = self.coordinator
        data = coordinator.data
        age = data.observation_age() if data else None
        return {
            "ultima_observacion": _iso(data.observation_time()) if data else None,
            "antiguedad_observacion_min": int(age.total_seconds() // 60) if age else None,
            "pronostico_emitido": _iso(data.forecast_issued()) if data else None,
            "ultima_consulta_ok": _iso(coordinator.last_ok),
            "fallas_seguidas": coordinator.consecutive_failures,
            "ultimo_error": coordinator.last_error,
            "ultimo_error_hora": _iso(coordinator.last_error_at),
            "limite_horas": STALE_AFTER.total_seconds() / 3600,
        }
