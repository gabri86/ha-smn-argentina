"""Constantes de la integración SMN Argentina."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "smn_argentina"

ATTRIBUTION: Final = "Datos provistos por el Servicio Meteorológico Nacional (SMN) de Argentina"

CONF_LOCATION_ID: Final = "location_id"
CONF_LOCATION_NAME: Final = "location_name"
CONF_DEPARTMENT: Final = "department"
CONF_PROVINCE: Final = "province"

# Cada cuánto se consulta el tiempo presente, las alertas y los avisos a corto
# plazo. Configurable desde las opciones de la integración. El mínimo es de
# 15 minutos para no cargar los servidores del SMN.
CONF_SCAN_INTERVAL: Final = "scan_interval"
DEFAULT_SCAN_MINUTES: Final = 15
MIN_SCAN_MINUTES: Final = 15
MAX_SCAN_MINUTES: Final = 60
DEFAULT_SCAN_INTERVAL: Final = timedelta(minutes=DEFAULT_SCAN_MINUTES)

# El pronóstico y las alertas por calor y frío cambian pocas veces por día:
# se consultan como mucho una vez por hora.
SLOW_INTERVAL: Final = timedelta(hours=1)

# Antigüedad máxima de los datos.
# Pasado STALE_AFTER, el sensor "Datos actualizados" pasa a "no".
STALE_AFTER: Final = timedelta(hours=2)
# Pasado este tiempo, el tiempo presente se muestra como no disponible.
CURRENT_MAX_AGE: Final = timedelta(hours=6)
# Las alertas viejas pueden dar una falsa tranquilidad: se ocultan antes.
ALERTS_MAX_AGE: Final = timedelta(hours=3)
# El SMN actualiza el pronóstico dos veces por día.
FORECAST_MAX_AGE: Final = timedelta(hours=36)

WEB_URL: Final = "https://www.smn.gob.ar/"
API_URL: Final = "https://ws1.smn.gob.ar/v1"

# Franjas del pronóstico del SMN y la hora local en que empieza cada una.
FORECAST_PERIODS: Final = {
    "early_morning": 0,
    "morning": 6,
    "afternoon": 12,
    "night": 18,
}
DAYTIME_PERIODS: Final = {"morning", "afternoon"}

# IDs de eventos de alerta, tal como los usa la web del SMN.
ALERT_EVENTS: Final[dict[int, str]] = {
    37: "lluvia",
    39: "viento",
    40: "niebla",
    41: "tormenta",
    42: "nevada",
    43: "altas_temperaturas",
    44: "bajas_temperaturas",
    45: "ceniza_volcanica",
    46: "polvo",
    47: "viento_zonda",
    54: "humo",
}

# Eventos que se reportan por localidad (sistema de alerta temprana).
LOCATION_ALERT_EVENTS: Final = (37, 39, 40, 41, 42, 45, 46, 47, 54)

# Niveles de alerta por localidad: 1 = sin alerta, 2 = advertencia (violeta),
# 3 = amarilla, 4 = naranja, 5 = roja.
ALERT_LEVELS: Final[dict[int, str]] = {
    1: "sin_alerta",
    2: "advertencia",
    3: "amarilla",
    4: "naranja",
    5: "roja",
}

# Niveles de alerta por calor y por frío extremo: 1 = sin alerta, 2 = amarilla,
# 3 = naranja, 4 = roja.
TEMPERATURE_ALERT_LEVELS: Final[dict[int, str]] = {
    1: "sin_alerta",
    2: "amarilla",
    3: "naranja",
    4: "roja",
}

# Imágenes (entidades deshabilitadas por defecto).
IMAGES_URL: Final = "https://estaticos.smn.gob.ar"
RADAR_PATH: Final = "/vmsr/radar/"
UV_MAP_URL: Final = "https://estaticos.smn.gob.ar/ozono/final.png"
CONF_RADAR: Final = "radar"
RADAR_AUTO: Final = "auto"
RADAR_MOSAIC: Final = "COMP_ARG"
# Radares del SMN: producto, nombre y ubicación aproximada (solo se usa para
# elegir el más cercano a la localidad; se puede cambiar en las opciones).
RADARS: Final[dict[str, tuple[str, float, float]]] = {
    "RMA1_240": ("Córdoba (Córdoba)", -31.44, -64.19),
    "RMA2_240": ("Ezeiza (Buenos Aires)", -34.80, -58.53),
    "RMA7_240": ("Neuquén (Neuquén)", -38.95, -68.06),
    "RMA11_240": ("Termas de Río Hondo (Santiago del Estero)", -27.50, -64.86),
    "RMA17_240": ("Alejandro Roca (Córdoba)", -33.35, -63.72),
    "RMA19_240": ("Santa Rosa (Mendoza)", -33.25, -68.15),
    "ANG_240": ("Anguil (La Pampa)", -36.54, -63.99),
}
