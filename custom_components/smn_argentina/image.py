"""Imágenes del SMN: radar y mapa de índice UV.

Las dos entidades vienen deshabilitadas: se activan desde el dispositivo.
Mientras están deshabilitadas no hacen ninguna consulta.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from datetime import datetime, timedelta, timezone

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import SMNError
from .const import (
    CONF_RADAR,
    IMAGES_URL,
    RADAR_AUTO,
    RADAR_MOSAIC,
    RADAR_PATH,
    RADARS,
    UV_MAP_URL,
)
from .coordinator import SMNConfigEntry, SMNCoordinator
from .entity import SMNEntity

_LOGGER = logging.getLogger(__name__)

# Cada cuánto se revisa si hay una imagen nueva (solo con la entidad activa).
SCAN_INTERVAL = timedelta(minutes=10)
PARALLEL_UPDATES = 1

_RADAR_TIME_RE = re.compile(r"_(\d{8})_(\d{6})Z\.")


async def async_setup_entry(
    hass: HomeAssistant, entry: SMNConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Agrega las imágenes (deshabilitadas por defecto)."""
    coordinator = entry.runtime_data
    async_add_entities([SMNRadarImage(coordinator), SMNUVMapImage(coordinator)])


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def nearest_radars(lat: float, lon: float) -> list[str]:
    """Radares ordenados del más cercano al más lejano."""
    return sorted(RADARS, key=lambda r: _distance_km(lat, lon, RADARS[r][1], RADARS[r][2]))


def radar_image_time(name: str) -> datetime | None:
    """Hora (UTC) de una imagen de radar, leída del nombre del archivo."""
    match = _RADAR_TIME_RE.search(name)
    if not match:
        return None
    return datetime.strptime(match.group(1) + match.group(2), "%Y%m%d%H%M%S").replace(
        tzinfo=timezone.utc
    )


class _SMNImage(SMNEntity, ImageEntity):
    """Base: descarga la imagen con el cliente del SMN y la guarda en memoria."""

    _attr_entity_registry_enabled_default = False
    _attr_should_poll = True

    def __init__(self, coordinator: SMNCoordinator, key: str, suffix: str) -> None:
        SMNEntity.__init__(self, coordinator, key, "image", suffix)
        ImageEntity.__init__(self, coordinator.hass)
        self._image: bytes | None = None
        self._digest: str | None = None
        self._attr_content_type = "image/png"

    @property
    def should_poll(self) -> bool:
        return True

    @property
    def available(self) -> bool:
        return self._image is not None

    def _handle_coordinator_update(self) -> None:
        """La imagen se actualiza sola; no depende de las consultas de datos."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self.async_update()

    async def async_image(self) -> bytes | None:
        return self._image

    async def _store(self, url: str, when: datetime | None) -> None:
        data, content_type = await self.coordinator.client.download(url)
        digest = hashlib.sha1(data).hexdigest()
        if digest != self._digest:
            self._image = data
            self._digest = digest
            if content_type and content_type.startswith("image/"):
                self._attr_content_type = content_type
            self._attr_image_last_updated = when or dt_util.utcnow()


class SMNRadarImage(_SMNImage):
    """Última imagen del radar más cercano (o el elegido en las opciones)."""

    _attr_translation_key = "radar"

    def __init__(self, coordinator: SMNCoordinator) -> None:
        super().__init__(coordinator, "radar", "radar")
        self._radar: str | None = None
        self._image_name: str | None = None

    def _candidates(self) -> list[str]:
        choice = self.coordinator.config_entry.options.get(CONF_RADAR, RADAR_AUTO)
        if choice != RADAR_AUTO:
            return [choice, RADAR_MOSAIC] if choice != RADAR_MOSAIC else [RADAR_MOSAIC]
        coord = None
        data = self.coordinator.data
        for source in (data.weather if data else None, data.forecast if data else None):
            loc = (source or {}).get("location") or {}
            if loc.get("coord"):
                coord = loc["coord"]
                break
        if coord is None:
            return [RADAR_MOSAIC]
        # El más cercano; si no tiene imágenes, el mosaico de todo el país.
        return [nearest_radars(coord["lat"], coord["lon"])[0], RADAR_MOSAIC]

    async def async_update(self) -> None:
        for product in self._candidates():
            try:
                names = await self.coordinator.client.radar_images(product)
            except SMNError as err:
                _LOGGER.debug("No se pudo obtener la lista del radar %s: %s", product, err)
                continue
            if not names:
                continue
            name = names[0]
            self._radar = product
            if name == self._image_name and self._image is not None:
                return
            try:
                await self._store(f"{IMAGES_URL}{RADAR_PATH}{name}", radar_image_time(name))
            except SMNError as err:
                _LOGGER.debug("No se pudo descargar %s: %s", name, err)
                return
            self._image_name = name
            return

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        name = RADARS.get(self._radar, ("Mosaico de todo el país",))[0] if self._radar else None
        return {"radar": name, "archivo": self._image_name}


class SMNUVMapImage(_SMNImage):
    """Mapa del pronóstico de índice UV de todo el país."""

    _attr_translation_key = "mapa_uv"

    def __init__(self, coordinator: SMNCoordinator) -> None:
        super().__init__(coordinator, "uv_map", "mapa_uv")
        self._last_check: datetime | None = None

    async def async_update(self) -> None:
        # El SMN publica este mapa una vez por día: alcanza con revisarlo
        # cada hora.
        now = dt_util.utcnow()
        if self._image is not None and self._last_check and now - self._last_check < timedelta(hours=1):
            return
        try:
            await self._store(UV_MAP_URL, None)
            self._last_check = now
        except SMNError as err:
            _LOGGER.debug("No se pudo descargar el mapa UV: %s", err)
