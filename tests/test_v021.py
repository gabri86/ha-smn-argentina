"""Pruebas de la 0.2.1: intervalos, 404 de calor/frío y máxima de hoy a la noche."""
import copy
from datetime import timedelta
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.smn_argentina.api import SMNClient, SMNNotFoundError
from custom_components.smn_argentina.const import CONF_SCAN_INTERVAL, DOMAIN

from .test_integration import ALERTS, FORECAST, P, WEATHER

START = "2026-12-15T10:00:00-03:00"


class FakeSMN:
    """SMN simulado que cuenta las consultas."""

    def __init__(self) -> None:
        self.calls: dict[str, int] = {}
        self.forecast = copy.deepcopy(FORECAST)
        self.heat_404 = False

    def _count(self, name):
        self.calls[name] = self.calls.get(name, 0) + 1

    def patches(self):
        fake = self

        async def location_by_coord(s, a, b):
            return {"id": 9553, "name": "San Rafael", "department": "San Rafael", "province": "Mendoza"}

        async def location(s, i):
            return {"id": 9553, "ref": {"area_id": 3365}}

        async def weather(s, i):
            fake._count("weather")
            w = dict(WEATHER)
            w["date"] = dt_util.now().replace(minute=0, second=0, microsecond=0).isoformat()
            return w

        async def forecast(s, i):
            fake._count("forecast")
            return copy.deepcopy(fake.forecast)

        async def alerts(s, i):
            fake._count("alerts")
            return ALERTS

        async def short_term(s, i):
            fake._count("short_term")
            return []

        async def cold(s, a):
            fake._count("cold")
            return {"area_id": a, "level": 1}

        real_temperature_alert = SMNClient._temperature_alert

        async def heat(s, a):
            fake._count("heat")
            if fake.heat_404:
                async def get404(path, params=None):
                    raise SMNNotFoundError(f"HTTP 404 en {path}")
                s._get = get404
                return await real_temperature_alert(s, "heat", a)
            return {"area_id": a, "level": 1}

        return [
            patch(P + "location_by_coord", location_by_coord),
            patch(P + "location", location),
            patch(P + "weather", weather),
            patch(P + "forecast", forecast),
            patch(P + "alerts", alerts),
            patch(P + "short_term_warnings", short_term),
            patch(P + "heat_alert", heat),
            patch(P + "cold_alert", cold),
        ]


async def _setup(hass, fake):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"query": ""})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return hass.config_entries.async_entries(DOMAIN)[0]


async def test_default_interval_and_hourly_parts(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    fake = FakeSMN()
    ps = fake.patches()
    for p in ps:
        p.start()
    try:
        entry = await _setup(hass, fake)
        coordinator = entry.runtime_data
        assert coordinator.update_interval == timedelta(minutes=15)
        start = dt_util.parse_datetime(START)
        for minutes in (15, 30, 45, 60, 75):
            freezer.move_to(start + timedelta(minutes=minutes))
            await coordinator.async_refresh()
            await hass.async_block_till_done()
        # 6 ciclos: tiempo presente y alertas en todos, pronóstico y
        # calor/frío solo al inicio y a la hora.
        assert fake.calls["weather"] == 6
        assert fake.calls["alerts"] == 6
        assert fake.calls["short_term"] == 6
        assert fake.calls["forecast"] == 2
        assert fake.calls["heat"] == 2
        assert fake.calls["cold"] == 2
        assert hass.states.get("binary_sensor.smn_san_rafael_datos_actualizados").state == "on"
    finally:
        for p in ps:
            p.stop()


async def test_options_interval(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    fake = FakeSMN()
    ps = fake.patches()
    for p in ps:
        p.start()
    try:
        entry = await _setup(hass, fake)
        r = await hass.config_entries.options.async_init(entry.entry_id)
        assert r["type"] is FlowResultType.FORM and r["step_id"] == "init"
        r = await hass.config_entries.options.async_configure(r["flow_id"], {CONF_SCAN_INTERVAL: 30})
        assert r["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        assert entry.options[CONF_SCAN_INTERVAL] == 30
        assert entry.runtime_data.update_interval == timedelta(minutes=30)

        # Menos de 15 minutos no se acepta.
        r = await hass.config_entries.options.async_init(entry.entry_id)
        try:
            r = await hass.config_entries.options.async_configure(r["flow_id"], {CONF_SCAN_INTERVAL: 5})
            rejected = False
        except Exception:  # vol.Invalid / InvalidData
            rejected = True
        assert rejected
        assert entry.runtime_data.update_interval == timedelta(minutes=30)
    finally:
        for p in ps:
            p.stop()


async def test_heat_404_is_no_alert(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    fake = FakeSMN()
    fake.heat_404 = True
    ps = fake.patches()
    for p in ps:
        p.start()
    try:
        await _setup(hass, fake)
    finally:
        for p in ps:
            p.stop()
    assert hass.states.get("sensor.smn_san_rafael_alerta_calor").state == "sin_alerta"
    fresh = hass.states.get("binary_sensor.smn_san_rafael_datos_actualizados")
    assert fresh.state == "on"
    assert fresh.attributes["ultimo_error"] is None


async def test_today_max_kept_at_night(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)  # 15/12, 10:00
    fake = FakeSMN()
    ps = fake.patches()
    for p in ps:
        p.start()
    try:
        entry = await _setup(hass, fake)
        assert hass.states.get("sensor.smn_san_rafael_maxima_hoy").state == "29"
        assert hass.states.get("sensor.smn_san_rafael_minima_hoy").state == "9"

        # A la noche el SMN deja vacías la máxima y la mínima de hoy.
        today = fake.forecast["forecast"][1]
        today["temp_max"] = None
        today["temp_min"] = None
        for period in ("early_morning", "morning", "afternoon"):
            today[period] = None
        freezer.move_to(dt_util.parse_datetime("2026-12-15T21:10:00-03:00"))
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert fake.calls["forecast"] == 2
        assert hass.states.get("sensor.smn_san_rafael_maxima_hoy").state == "29"
        assert hass.states.get("sensor.smn_san_rafael_minima_hoy").state == "9"

        resp = await hass.services.async_call(
            "weather", "get_forecasts",
            {"entity_id": "weather.smn_san_rafael", "type": "daily"},
            blocking=True, return_response=True,
        )
        day = [d for d in resp["weather.smn_san_rafael"]["forecast"] if d["datetime"].startswith("2026-12-15")][0]
        assert day["temperature"] == 29 and day["templow"] == 9
    finally:
        for p in ps:
            p.stop()


async def test_diagnostics(hass: HomeAssistant, freezer) -> None:
    from custom_components.smn_argentina.diagnostics import async_get_config_entry_diagnostics

    freezer.move_to(START)
    fake = FakeSMN()
    ps = fake.patches()
    for p in ps:
        p.start()
    try:
        entry = await _setup(hass, fake)
        diag = await async_get_config_entry_diagnostics(hass, entry)
    finally:
        for p in ps:
            p.stop()
    import json
    text = json.dumps(diag, default=str)
    assert diag["entry"]["data"]["location_id"] == 9553
    assert diag["coordinator"]["update_interval_min"] == 15
    assert diag["freshness"]["is_fresh"] is True
    assert diag["smn_responses"]["weather"]["temperature"] == 25.1
    assert "eyJ" not in text and "JWT" not in text


WARNING = {
    "id": 5521,
    "date": "2026-12-15T16:40:00-03:00",
    "end_date": "2026-12-15T17:40:00-03:00",
    "title": "Tormentas fuertes con granizo y ráfagas",
    "zones": ["San Rafael", "General Alvear"],
    "instructions": "Evitá salir. Asegurá objetos que el viento pueda arrastrar.",
    "images": [{"url": "https://estaticos.smn.gob.ar/acp/5521.png"}],
}


async def test_short_term_event(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    fake = FakeSMN()
    short_term = [dict(WARNING, id=1, title="Aviso que ya estaba")]

    async def short(s, i):
        return copy.deepcopy(short_term)

    ps = fake.patches() + [patch(P + "short_term_warnings", short)]
    for p in ps:
        p.start()
    events = []
    try:
        entry = await _setup(hass, fake)
        ent = "event.smn_san_rafael_aviso_corto_plazo"
        hass.bus.async_listen("state_changed", lambda e: events.append(e) if e.data["entity_id"] == ent else None)
        # El aviso vigente al arrancar no se anuncia.
        assert hass.states.get(ent).state == "unknown"

        # Llega un aviso nuevo.
        short_term.append(WARNING)
        freezer.tick(timedelta(minutes=15))
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        st = hass.states.get(ent)
        assert st.attributes["event_type"] == "nuevo_aviso"
        assert st.attributes["titulo"] == "Tormentas fuertes con granizo y ráfagas"
        assert st.attributes["zonas"] == ["San Rafael", "General Alvear"]
        assert st.attributes["imagen"].endswith("5521.png")
        n = len(events)
        assert n == 1

        # El mismo aviso en la consulta siguiente no se repite.
        freezer.tick(timedelta(minutes=15))
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert len(events) == n
        assert hass.states.get("sensor.smn_san_rafael_avisos_corto_plazo").state == "2"

        # Dos avisos nuevos juntos: dos eventos.
        short_term.extend([dict(WARNING, id=7), dict(WARNING, id=8)])
        freezer.tick(timedelta(minutes=15))
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert len(events) == n + 2
    finally:
        for p in ps:
            p.stop()
