"""Entidad de evento: un aviso a corto plazo nuevo del SMN.

Cada vez que el SMN emite un aviso a muy corto plazo (tormentas fuertes,
granizo, ráfagas, detectados por radar) para la localidad, esta entidad
registra un evento "nuevo_aviso" con el texto del aviso. Sirve para disparar
una automatización que mande una notificación al celular.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import SMNConfigEntry, SMNCoordinator
from .entity import SMNEntity

EVENT_NEW_WARNING = "nuevo_aviso"


async def async_setup_entry(
    hass: HomeAssistant, entry: SMNConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Agrega la entidad de evento."""
    async_add_entities([SMNShortTermWarningEvent(entry.runtime_data)])


def warning_key(warning: dict[str, Any]) -> str:
    """Identificador estable de un aviso."""
    if warning.get("id") is not None:
        return str(warning["id"])
    zones = ",".join(str(z) for z in warning.get("zones") or [])
    return f"{warning.get('date')}|{warning.get('title')}|{zones}"


def tidy_title(title: str | None) -> str | None:
    """"TORMENTAS FUERTES CON RAFAGAS. " -> "Tormentas fuertes con rafagas"."""
    if not title:
        return title
    text = " ".join(title.split()).rstrip(". ")
    letters = [c for c in text if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        text = text.lower()
    return text[:1].upper() + text[1:]


def warning_attributes(warning: dict[str, Any]) -> dict[str, Any]:
    """Datos del aviso, con nombres en español, para el evento."""
    images = [i.get("url") for i in warning.get("images") or [] if i and i.get("url")]
    return {
        "aviso_id": warning_key(warning),
        "titulo": tidy_title(warning.get("title")),
        "zonas": list(warning.get("zones") or []),
        "emitido": warning.get("date"),
        "vigente_hasta": warning.get("end_date"),
        "instrucciones": warning.get("instructions"),
        "imagen": images[0] if images else None,
    }


class SMNShortTermWarningEvent(SMNEntity, EventEntity):
    """Registra un evento por cada aviso a corto plazo nuevo."""

    _attr_translation_key = "aviso_corto_plazo"
    _attr_event_types = [EVENT_NEW_WARNING]

    def __init__(self, coordinator: SMNCoordinator) -> None:
        super().__init__(coordinator, "short_term_event", "event", "aviso_corto_plazo")
        # Los avisos que ya estaban vigentes al arrancar no se vuelven a
        # anunciar: así un reinicio de Home Assistant no repite notificaciones.
        self._seen: set[str] = {
            warning_key(w) for w in (coordinator.data.short_term if coordinator.data else None) or []
        }

    @callback
    def _handle_coordinator_update(self) -> None:
        data = self.coordinator.data
        current = (data.short_term if data else None) or []
        keys = set()
        for warning in current:
            key = warning_key(warning)
            keys.add(key)
            if key not in self._seen:
                self._trigger_event(EVENT_NEW_WARNING, warning_attributes(warning))
                # Si llegan varios avisos juntos, cada uno queda como evento.
                self.async_write_ha_state()
        # Se recuerdan solo los avisos vigentes; uno que vuelve a aparecer
        # después de vencer es un aviso nuevo.
        if data is not None and data.alerts_usable("short_term"):
            self._seen = keys
        else:
            self._seen |= keys
        super()._handle_coordinator_update()
