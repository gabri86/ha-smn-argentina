"""Entidad base de SMN Argentina."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import (
    ATTRIBUTION,
    CONF_LOCATION_NAME,
    CONF_PROVINCE,
    DOMAIN,
    WEB_URL,
)
from .coordinator import SMNCoordinator


class SMNEntity(CoordinatorEntity[SMNCoordinator]):
    """Base común: un dispositivo de servicio por localidad."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SMNCoordinator,
        key: str,
        platform: str,
        object_suffix: str | None = None,
    ) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        loc_id = coordinator.location_id
        name = entry.data.get(CONF_LOCATION_NAME, str(loc_id))
        province = entry.data.get(CONF_PROVINCE)
        self._attr_unique_id = f"{loc_id}_{key}"
        # entity_id en español y fijo, sin importar el idioma de Home Assistant
        # (por ejemplo sensor.smn_san_rafael_alerta_hoy). Si ya existe uno
        # igual, Home Assistant le agrega un sufijo numérico.
        object_id = f"smn_{slugify(name)}"
        if object_suffix:
            object_id += f"_{object_suffix}"
        self.entity_id = f"{platform}.{object_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(loc_id))},
            name=f"SMN {name}",
            manufacturer="Servicio Meteorológico Nacional",
            model=f"{name}, {province}" if province else name,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=WEB_URL,
        )
