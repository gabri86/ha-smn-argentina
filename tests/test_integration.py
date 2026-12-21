"""Carga completa de la integración con el SMN simulado (datos reales de San Rafael)."""
import json
import pathlib
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.smn_argentina.api import SMNTokenError
from custom_components.smn_argentina.const import DOMAIN

FIX = pathlib.Path(__file__).parent / "fixtures"
FORECAST = json.loads((FIX / "forecast_san_rafael.json").read_text())
ALERTS = json.loads((FIX / "alerts_san_rafael.json").read_text())
WEATHER = {
    "date": "2026-12-14T19:00:00-03:00", "feels_like": None, "humidity": 32,
    "location": {"distance": 7.01, "id": 9553, "name": "San Rafael", "province": "Mendoza"},
    "pressure": 925, "station_id": 87509, "temperature": 25.1, "visibility": 20,
    "weather": {"description": "Despejado", "id": 3},
    "wind": {"deg": 360, "direction": "Norte", "speed": 13},
}
SEARCH = [
    {"id": 9233, "name": "San Rafael", "department": "General San Martín", "province": "La Rioja"},
    {"id": 9553, "name": "San Rafael", "department": "San Rafael", "province": "Mendoza"},
]
P = "custom_components.smn_argentina.api.SMNClient."


def _patches():
    async def r(v):
        return v
    return [
        patch(P + "search_locations", lambda s, n: r(SEARCH)),
        patch(P + "location_by_coord", lambda s, a, b: r(
            {"id": 9553, "name": "San Rafael", "department": "San Rafael", "province": "Mendoza"})),
        patch(P + "location", lambda s, i: r({"id": 9553, "ref": {"area_id": 3365}})),
        patch(P + "weather", lambda s, i: r(WEATHER)),
        patch(P + "forecast", lambda s, i: r(FORECAST)),
        patch(P + "alerts", lambda s, i: r(ALERTS)),
        patch(P + "short_term_warnings", lambda s, i: r([])),
        patch(P + "heat_alert", lambda s, a: r({"area_id": 3365, "level": 1})),
        patch(P + "cold_alert", lambda s, a: r({"area_id": 3365, "level": 2})),
    ]


async def test_full_setup(hass: HomeAssistant, freezer) -> None:
    freezer.move_to("2026-12-15T15:00:00-03:00")
    WEATHER["date"] = "2026-12-15T14:00:00-03:00"
    ps = _patches()
    for p in ps:
        p.start()
    try:
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert r["step_id"] == "user"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": "San Rafael"})
        assert r["step_id"] == "pick"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"location_id": "9553"})
        assert r["type"] is FlowResultType.CREATE_ENTRY
        assert r["title"] == "San Rafael, Mendoza"
        await hass.async_block_till_done()

        entry = hass.config_entries.async_entries(DOMAIN)[0]
        assert entry.state is ConfigEntryState.LOADED

        # Con el campo vacío usa la ubicación de HA: ya está configurada.
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": ""})
        assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"

        reg = er.async_get(hass)
        lines = []
        for e in sorted(reg.entities.values(), key=lambda e: e.entity_id):
            st = hass.states.get(e.entity_id)
            lines.append(f"{e.entity_id:58} {'(deshabilitado)' if e.disabled_by else st.state} "
                         f"{st.attributes.get('unit_of_measurement', '') if st else ''}")
        print("\n" + "\n".join(lines))

        w = hass.states.get("weather.smn_san_rafael")
        assert w.attributes["temperature"] == 25.1
        assert w.attributes["pressure"] == 925

        resp = await hass.services.async_call("weather", "get_forecasts",
            {"entity_id": "weather.smn_san_rafael", "type": "daily"}, blocking=True, return_response=True)
        daily = resp["weather.smn_san_rafael"]["forecast"]
        print("diario:", json.dumps(daily, ensure_ascii=False))
        assert daily[1]["temperature"] == 29 and daily[1]["condition"] == "lightning-rainy"
        resp = await hass.services.async_call("weather", "get_forecasts",
            {"entity_id": "weather.smn_san_rafael", "type": "hourly"}, blocking=True, return_response=True)
        assert len(resp["weather.smn_san_rafael"]["forecast"]) == 5

        fresh = hass.states.get("binary_sensor.smn_san_rafael_datos_actualizados")
        print("datos actualizados:", fresh.state, dict(fresh.attributes))
        assert fresh.state == "on"
        assert fresh.attributes["antiguedad_observacion_min"] == 60

        alert = hass.states.get("sensor.smn_san_rafael_alerta_hoy")
        print("alerta:", alert.state, json.dumps(dict(alert.attributes), ensure_ascii=False, default=str))
        assert alert.state == "amarilla"
        assert hass.states.get("sensor.smn_san_rafael_alerta_frio").state == "amarilla"
        assert hass.states.get("sensor.smn_san_rafael_maxima_hoy").state == "29"
        assert hass.states.get("sensor.smn_san_rafael_resumen_alertas").state.startswith("Amarilla por viento Zonda")
        # La alerta de tormentas viene activada; las demás no.
        assert hass.states.get("sensor.smn_san_rafael_alerta_tormenta") is not None
        assert hass.states.get("sensor.smn_san_rafael_alerta_viento_zonda") is None
        assert hass.states.get("weather.smn_san_rafael").attributes["descripcion_smn"] == "Despejado"

        assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        for p in ps:
            p.stop()


async def test_token_error_in_flow(hass: HomeAssistant) -> None:
    with patch(P + "search_locations", side_effect=SMNTokenError("bloqueado")):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": "Malargüe"})
    assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "token"}


async def test_two_towns_same_name(hass: HomeAssistant) -> None:
    """Dos 'San Rafael' (Mendoza y Córdoba) no deben pisarse."""
    ps = _patches()
    for p in ps:
        p.start()
    try:
        for loc_id in ("9553", "6483"):
            r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": "San Rafael"})
            if loc_id == "6483":
                SEARCH.append({"id": 6483, "name": "San Rafael", "department": "Río Primero", "province": "Córdoba"})
                r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
                r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": "San Rafael"})
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"location_id": loc_id})
            assert r["type"] is FlowResultType.CREATE_ENTRY
            await hass.async_block_till_done()
        assert hass.states.get("weather.smn_san_rafael") is not None
        assert hass.states.get("weather.smn_san_rafael_2") is not None
        assert hass.states.get("sensor.smn_san_rafael_temperatura_2") is not None
    finally:
        SEARCH.pop() if len(SEARCH) > 2 else None
        for p in ps:
            p.stop()


async def test_outage_and_stale_data(hass: HomeAssistant, freezer) -> None:
    """Corte del SMN: se mantienen los datos, y se ocultan a medida que envejecen."""
    from homeassistant.util import dt as dt_util

    from custom_components.smn_argentina.api import SMNConnectionError

    freezer.move_to("2026-12-15T15:00:00-03:00")
    WEATHER["date"] = "2026-12-15T15:00:00-03:00"
    ps = _patches()
    for p in ps:
        p.start()
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": ""})
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    coordinator = entry.runtime_data
    for p in ps:
        p.stop()

    fresh = "binary_sensor.smn_san_rafael_datos_actualizados"
    temp = "sensor.smn_san_rafael_temperatura"
    alert = "sensor.smn_san_rafael_alerta_hoy"
    high = "sensor.smn_san_rafael_maxima_hoy"
    weather = "weather.smn_san_rafael"
    assert hass.states.get(fresh).state == "on"

    async def fail(*args, **kwargs):
        raise SMNConnectionError("sin respuesta")

    methods = ["location", "weather", "forecast", "alerts", "short_term_warnings", "heat_alert", "cold_alert"]
    outage = [patch(P + m, fail) for m in methods]
    for p in outage:
        p.start()
    try:
        async def at(hours: float) -> None:
            freezer.move_to(dt_util.parse_datetime("2026-12-15T15:00:00-03:00") + __import__("datetime").timedelta(hours=hours))
            await coordinator.async_refresh()
            await hass.async_block_till_done()

        # 30 min de corte: se mantienen los datos, pero el diagnóstico avisa.
        await at(0.5)
        assert hass.states.get(fresh).state == "off"
        assert hass.states.get(fresh).attributes["fallas_seguidas"] == 1
        assert "sin respuesta" in hass.states.get(fresh).attributes["ultimo_error"]
        assert hass.states.get(temp).state == "25.1"
        assert hass.states.get(alert).state == "amarilla"

        # 3,5 h: las alertas ya no se muestran (podrían dar falsa tranquilidad).
        await at(3.5)
        assert hass.states.get(alert).state == "unavailable"
        assert hass.states.get(temp).state == "25.1"

        # 7 h: el tiempo presente tampoco; el pronóstico sigue.
        await at(7)
        assert hass.states.get(temp).state == "unavailable"
        assert hass.states.get(high).state == "29"
        w = hass.states.get(weather)
        assert w.state == "unknown" and w.attributes.get("temperature") is None
    finally:
        for p in outage:
            p.stop()

    # Vuelve el SMN con una observación nueva.
    WEATHER["date"] = "2026-12-15T22:00:00-03:00"
    ps = _patches()
    for p in ps:
        p.start()
    try:
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    finally:
        for p in ps:
            p.stop()
    assert hass.states.get(fresh).state == "on"
    assert hass.states.get(fresh).attributes["fallas_seguidas"] == 0
    assert hass.states.get(temp).state == "25.1"
    assert hass.states.get(alert).state == "amarilla"
    assert hass.states.get(weather).state == "sunny" or hass.states.get(weather).state == "clear-night"


async def test_old_observation_marks_stale(hass: HomeAssistant, freezer) -> None:
    """El SMN responde, pero con una observación de hace 3 h."""
    freezer.move_to("2026-12-15T15:00:00-03:00")
    WEATHER["date"] = "2026-12-15T12:00:00-03:00"
    ps = _patches()
    for p in ps:
        p.start()
    try:
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": ""})
        await hass.async_block_till_done()
    finally:
        for p in ps:
            p.stop()
    state = hass.states.get("binary_sensor.smn_san_rafael_datos_actualizados")
    assert state.state == "off"
    assert state.attributes["antiguedad_observacion_min"] == 180
    assert state.attributes["fallas_seguidas"] == 0
    assert hass.states.get("sensor.smn_san_rafael_temperatura").state == "25.1"
