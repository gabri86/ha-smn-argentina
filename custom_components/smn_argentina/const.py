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

DEFAULT_SCAN_INTERVAL: Final = timedelta(minutes=30)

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
