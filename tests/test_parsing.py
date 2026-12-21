"""Pruebas del parseo con datos reales de San Rafael (Mendoza)."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.smn_argentina import parsing  # noqa: E402
from custom_components.smn_argentina.api import _token_expiry, extract_token  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
FORECAST = json.loads((FIX / "forecast_san_rafael.json").read_text())
ALERTS = json.loads((FIX / "alerts_san_rafael.json").read_text())


def test_conditions():
    c = parsing.condition_from_description
    assert c("Despejado", True) == "sunny"
    assert c("Despejado", False) == "clear-night"
    assert c("Algo nublado") == "partlycloudy"
    assert c("Parcialmente nublado") == "partlycloudy"
    assert c("Mayormente nublado") == "cloudy"
    assert c("Nublado") == "cloudy"
    assert c("Tormentas aisladas") == "lightning-rainy"
    assert c("Lluvias") == "rainy"
    assert c("Lluvias fuertes") == "pouring"
    assert c("Nevadas") == "snowy"
    assert c("Neblina") == "fog"
    assert c("Cosa rara") is None
    # Nunca "exceptional": manda el cielo; si no hay cielo, lo más parecido.
    assert c("Mayormente nublado con polvo en suspensión") == "cloudy"
    assert c("Despejado con humo", False) == "clear-night"
    assert c("Algo nublado con bruma") == "partlycloudy"
    assert c("Polvo en suspensión") == "windy"
    assert c("Humo") == "fog"
    assert c("Ceniza volcánica") == "fog"
    assert parsing.phenomenon_icon("Mayormente nublado con polvo en suspensión") == "mdi:weather-dust"
    assert parsing.phenomenon_icon("Despejado con humo") == "mdi:smoke"
    assert parsing.phenomenon_icon("Despejado") is None
    assert c(None) is None


def test_period_forecast():
    periods = parsing.build_period_forecast(FORECAST)
    assert len(periods) == 5  # 1 franja hoy + 4 mañana
    first = periods[0]
    assert first["datetime"] == "2026-12-14T18:00:00-03:00"
    assert first["condition"] == "partlycloudy"
    assert first["native_wind_speed"] == 22
    storm = periods[3]
    assert storm["datetime"] == "2026-12-15T12:00:00-03:00"
    assert storm["condition"] == "lightning-rainy"
    assert storm["precipitation_probability"] == 40
    assert storm["native_wind_gust_speed"] == 50
    assert periods[1]["condition"] == "clear-night"  # madrugada despejada


def test_daily_forecast():
    days = parsing.build_daily_forecast(FORECAST)
    assert [d["native_temperature"] for d in days] == [24, 29]
    assert [d["native_templow"] for d in days] == [10, 9]
    assert days[0]["condition"] == "partlycloudy"  # solo hay noche
    assert days[1]["condition"] == "lightning-rainy"  # usa la tarde
    assert days[1]["precipitation_probability"] == 40
    assert days[1]["native_precipitation"] == 0.5
    assert days[1]["datetime"] == "2026-12-15T00:00:00-03:00"


def test_alerts():
    day = parsing.alerts_for_day(ALERTS, "2026-12-15")
    assert parsing.event_level(day, 47) == 3
    assert parsing.event_level(day, 37) == 1
    events = parsing.describe_alert_events(day)
    assert events == [
        {"evento": "viento_zonda", "nivel": 3, "franjas": {"afternoon": 3, "morning": 2, "early_morning": 1, "night": 1}}
    ]
    assert parsing.describe_alert_events(parsing.alerts_for_day(ALERTS, "2026-12-14")) == []


def test_token_extraction():
    tok = "eyJhbGciOiJIUzI1NiJ9.eyJleHAiOjE3OTcyOTAxMDMsInN1YiI6IndlYiJ9.abc_DEF-123"
    html = f"<script>\n localStorage.setItem('token', '{tok}');\n</script>"
    assert extract_token(html) == tok
    assert extract_token("<html>sin token</html>") is None
    assert _token_expiry(tok) == 1797290103


def test_alert_summary():
    s = parsing.alert_summary
    assert s(None) == "Sin alertas"
    assert s(parsing.alerts_for_day(ALERTS, "2026-12-14")) == "Sin alertas"
    # Zonda: amarilla a la tarde, advertencia a la mañana.
    assert s(parsing.alerts_for_day(ALERTS, "2026-12-15")) == (
        "Amarilla por viento Zonda a la tarde, advertencia a la mañana"
    )
    day = {"events": [
        {"id": 41, "max_level": 4, "levels": {"morning": 1, "afternoon": 3, "night": 4}},
        {"id": 39, "max_level": 3, "levels": {"early_morning": 3, "morning": 3, "afternoon": 3, "night": 3}},
    ]}
    assert s(day) == (
        "Naranja por tormentas a la noche, amarilla a la tarde; "
        "amarilla por viento todo el día"
    )
