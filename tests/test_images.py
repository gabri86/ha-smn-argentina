"""Imágenes de radar y mapa UV."""
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.smn_argentina.const import CONF_RADAR, CONF_SCAN_INTERVAL
from custom_components.smn_argentina.image import nearest_radars, radar_image_time

from .test_integration import P
from .test_v021 import START, FakeSMN, _setup

RADAR = "image.smn_san_rafael_radar"
UV = "image.smn_san_rafael_mapa_uv"


def test_nearest_radar():
    # San Rafael (Mendoza) -> Santa Rosa (Mendoza)
    assert nearest_radars(-34.6076, -68.328)[0] == "RMA19_240"
    # Bariloche -> Neuquén
    assert nearest_radars(-41.13, -71.30)[0] == "RMA7_240"
    # La Plata -> Ezeiza
    assert nearest_radars(-34.92, -57.95)[0] == "RMA2_240"
    t = radar_image_time("RMA19_240_ZH_CMAX_20261215_123853Z.png")
    assert t.isoformat() == "2026-12-15T12:38:53+00:00"


async def _with_images(hass, fake, lists, options=None):
    calls = []

    async def radar_images(s, product):
        calls.append(product)
        return lists.get(product, [])

    async def download(s, url):
        calls.append(url)
        return (b"\x89PNG fake " + url.encode(), "image/png")

    ps = fake.patches() + [
        patch(P + "radar_images", radar_images),
        patch(P + "download", download),
    ]
    for p in ps:
        p.start()
    entry = await _setup(hass, fake)
    reg = er.async_get(hass)
    # Vienen deshabilitadas.
    assert reg.async_get(RADAR).disabled_by is not None
    assert reg.async_get(UV).disabled_by is not None
    assert not any(isinstance(c, str) and c.startswith("http") for c in calls)
    reg.async_update_entity(RADAR, disabled_by=None)
    reg.async_update_entity(UV, disabled_by=None)
    if options:
        hass.config_entries.async_update_entry(entry, options=options)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entry, calls, ps


async def test_radar_nearest_and_uv(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    lists = {"RMA19_240": ["RMA19_240_ZH_CMAX_20261215_123853Z.png", "RMA19_240_ZH_CMAX_20261215_122853Z.png"]}
    entry, calls, ps = await _with_images(hass, FakeSMN(), lists)
    try:
        st = hass.states.get(RADAR)
        assert st.state == "2026-12-15T12:38:53+00:00"
        assert st.attributes["radar"] == "Santa Rosa (Mendoza)"
        assert calls.count("RMA19_240") == 1
        assert hass.states.get(UV).state != "unavailable"
        from homeassistant.components.image import async_get_image

        image = await async_get_image(hass, RADAR)
        assert image.content_type == "image/png"
        assert b"RMA19_240_ZH_CMAX_20261215_123853Z.png" in image.content
    finally:
        for p in ps:
            p.stop()


async def test_radar_falls_back_to_mosaic(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    lists = {"RMA19_240": [], "COMP_ARG": ["COMP_ARG_ZH_CMAX_20261215_121000Z.png"]}
    entry, calls, ps = await _with_images(hass, FakeSMN(), lists)
    try:
        st = hass.states.get(RADAR)
        assert st.attributes["radar"] == "Mosaico de todo el país"
        assert st.attributes["archivo"].startswith("COMP_ARG")
    finally:
        for p in ps:
            p.stop()


async def test_radar_chosen_in_options(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(START)
    lists = {"RMA1_240": ["RMA1_240_ZH_CMAX_20261215_123557Z.png"]}
    entry, calls, ps = await _with_images(
        hass, FakeSMN(), lists, options={CONF_SCAN_INTERVAL: 15, CONF_RADAR: "RMA1_240"}
    )
    try:
        st = hass.states.get(RADAR)
        assert st.attributes["radar"] == "Córdoba (Córdoba)"
        assert "RMA19_240" not in calls
    finally:
        for p in ps:
            p.stop()
