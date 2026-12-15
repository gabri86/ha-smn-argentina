"""Diagnóstico descargable de SMN Argentina.

Es el archivo que se baja desde Ajustes → Dispositivos y servicios →
SMN Argentina → ⋮ → Descargar diagnóstico. Sirve para reportar problemas:
incluye la configuración, el estado de las consultas y las últimas respuestas
del SMN. No incluye el token de acceso.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import PARTS, SMNConfigEntry


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SMNConfigEntry
) -> dict[str, Any]:
    """Diagnóstico de una entrada."""
    coordinator = entry.runtime_data
    data = coordinator.data
    age = data.observation_age() if data else None
    return {
        "entry": {
            "title": entry.title,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "coordinator": {
            "update_interval_min": (
                coordinator.update_interval.total_seconds() / 60
                if coordinator.update_interval
                else None
            ),
            "last_update_success": coordinator.last_update_success,
            "last_ok": _iso(coordinator.last_ok),
            "consecutive_failures": coordinator.consecutive_failures,
            "last_error": coordinator.last_error,
            "last_error_at": _iso(coordinator.last_error_at),
            "area_id": coordinator.area_id,
            "token_expires_in_s": coordinator.client.token_seconds_left(),
        },
        "freshness": {
            "observation_time": _iso(data.observation_time()) if data else None,
            "observation_age_min": int(age.total_seconds() // 60) if age else None,
            "forecast_issued": _iso(data.forecast_issued()) if data else None,
            "is_fresh": data.is_fresh() if data else None,
            "fetched_at": {k: _iso(v) for k, v in data.fetched_at.items()} if data else {},
        },
        "smn_responses": {part: getattr(data, part) for part in PARTS} if data else {},
    }
