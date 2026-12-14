"""Conversión de los datos del SMN al formato de Home Assistant.

Este módulo no importa Home Assistant, así se puede probar por separado.
"""

from __future__ import annotations

import unicodedata
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from .const import ALERT_EVENTS, DAYTIME_PERIODS, FORECAST_PERIODS

ARG_TZ = ZoneInfo("America/Argentina/Buenos_Aires")

# Condiciones de Home Assistant (homeassistant.components.weather).
SUNNY = "sunny"
CLEAR_NIGHT = "clear-night"
PARTLY = "partlycloudy"
CLOUDY = "cloudy"
RAINY = "rainy"
POURING = "pouring"
LIGHTNING_RAINY = "lightning-rainy"
SNOWY = "snowy"
SNOWY_RAINY = "snowy-rainy"
HAIL = "hail"
FOG = "fog"
WINDY = "windy"
EXCEPTIONAL = "exceptional"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def condition_from_description(description: str | None, is_day: bool = True) -> str | None:
    """Traduce la descripción del SMN ("Algo nublado", "Tormentas aisladas"...)."""
    if not description:
        return None
    d = _normalize(description)
    if "granizo" in d:
        return HAIL
    if "tormenta" in d:
        return LIGHTNING_RAINY
    if "nev" in d or "nieve" in d or "aguanieve" in d:
        return SNOWY_RAINY if ("lluvia" in d or "aguanieve" in d) else SNOWY
    if "lluvia" in d or "llovizna" in d or "chaparron" in d or "precipitac" in d:
        return POURING if ("fuerte" in d or "intens" in d) else RAINY
    if "niebla" in d or "neblina" in d or "bruma" in d:
        return FOG
    if "humo" in d or "polvo" in d or "ceniza" in d:
        return EXCEPTIONAL
    if "viento" in d or "ventoso" in d:
        return WINDY
    if "despejado" in d or "soleado" in d or "sin nubosidad" in d:
        return SUNNY if is_day else CLEAR_NIGHT
    if "algo nublado" in d or "parcialmente" in d or "poco nublado" in d:
        return PARTLY
    if "nublado" in d or "cubierto" in d or "nubosidad" in d:
        return CLOUDY
    return None


def _upper(value: Any) -> float | None:
    """Toma el valor más alto de un rango [min, max] del SMN."""
    if isinstance(value, (list, tuple)):
        nums = [v for v in value if isinstance(v, (int, float))]
        return max(nums) if nums else None
    if isinstance(value, (int, float)):
        return value
    return None


def _period_forecast(day: date, period: str, data: dict[str, Any]) -> dict[str, Any]:
    weather = data.get("weather") or {}
    wind = data.get("wind") or {}
    start = datetime.combine(day, time(FORECAST_PERIODS[period]), ARG_TZ)
    entry: dict[str, Any] = {
        "datetime": start.isoformat(),
        "condition": condition_from_description(
            weather.get("description"), period in DAYTIME_PERIODS
        ),
        "native_temperature": data.get("temperature"),
        "humidity": data.get("humidity"),
        "precipitation_probability": _upper(data.get("rain_prob_range")),
        "native_precipitation": data.get("rain06h"),
        "native_wind_speed": _upper(wind.get("speed_range")),
        "wind_bearing": wind.get("deg"),
        "native_wind_gust_speed": _upper(data.get("gust_range")),
        "is_daytime": period in DAYTIME_PERIODS,
    }
    return entry


def build_period_forecast(forecast: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Pronóstico por franjas de 6 h (madrugada, mañana, tarde, noche)."""
    if not forecast:
        return []
    result = []
    for day_data in forecast.get("forecast") or []:
        try:
            day = date.fromisoformat(day_data["date"])
        except (KeyError, ValueError, TypeError):
            continue
        for period in FORECAST_PERIODS:
            data = day_data.get(period)
            if data:
                result.append(_period_forecast(day, period, data))
    return result


def build_daily_forecast(forecast: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Pronóstico diario: máxima, mínima y la condición de la tarde (o la que haya)."""
    if not forecast:
        return []
    result = []
    for day_data in forecast.get("forecast") or []:
        try:
            day = date.fromisoformat(day_data["date"])
        except (KeyError, ValueError, TypeError):
            continue
        periods = {p: day_data.get(p) for p in FORECAST_PERIODS if day_data.get(p)}
        if day_data.get("temp_max") is None and day_data.get("temp_min") is None and not periods:
            continue
        main = None
        for name in ("afternoon", "morning", "night", "early_morning"):
            if name in periods:
                main = (name, periods[name])
                break
        condition = None
        if main:
            condition = condition_from_description(
                (main[1].get("weather") or {}).get("description"), True
            )
        probs = [_upper(p.get("rain_prob_range")) for p in periods.values()]
        rains = [p.get("rain06h") for p in periods.values()]
        winds = [_upper((p.get("wind") or {}).get("speed_range")) for p in periods.values()]
        gusts = [_upper(p.get("gust_range")) for p in periods.values()]
        probs = [v for v in probs if v is not None]
        rains = [v for v in rains if isinstance(v, (int, float))]
        winds = [v for v in winds if v is not None]
        gusts = [v for v in gusts if v is not None]
        result.append(
            {
                "datetime": datetime.combine(day, time(0), ARG_TZ).isoformat(),
                "condition": condition,
                "native_temperature": day_data.get("temp_max"),
                "native_templow": day_data.get("temp_min"),
                "humidity": day_data.get("humidity_max"),
                "precipitation_probability": max(probs) if probs else None,
                "native_precipitation": round(sum(rains), 1) if rains else None,
                "native_wind_speed": max(winds) if winds else None,
                "native_wind_gust_speed": max(gusts) if gusts else None,
            }
        )
    return result


def today_forecast(forecast: dict[str, Any] | None) -> dict[str, Any] | None:
    """Datos del pronóstico para el día de hoy (hora argentina)."""
    if not forecast:
        return None
    today = datetime.now(ARG_TZ).date().isoformat()
    for day_data in forecast.get("forecast") or []:
        if day_data.get("date") == today:
            return day_data
    days = forecast.get("forecast") or []
    return days[0] if days else None


def alerts_for_day(alerts: dict[str, Any] | None, day: str | None = None) -> dict[str, Any] | None:
    """Alertas de un día ("YYYY-MM-DD"; por defecto hoy)."""
    if not alerts:
        return None
    day = day or datetime.now(ARG_TZ).date().isoformat()
    for warning in alerts.get("warnings") or []:
        if warning.get("date") == day:
            return warning
    return None


def describe_alert_events(warning: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Lista legible de eventos con alerta (nivel > 1) de un día."""
    if not warning:
        return []
    events = []
    for event in warning.get("events") or []:
        level = event.get("max_level") or 1
        if level <= 1:
            continue
        events.append(
            {
                "evento": ALERT_EVENTS.get(event.get("id"), str(event.get("id"))),
                "nivel": level,
                "franjas": {k: v for k, v in (event.get("levels") or {}).items() if v},
            }
        )
    return events


def event_level(warning: dict[str, Any] | None, event_id: int) -> int:
    """Nivel máximo de un evento en un día (1 si no hay datos)."""
    if not warning:
        return 1
    for event in warning.get("events") or []:
        if event.get("id") == event_id:
            return event.get("max_level") or 1
    return 1
