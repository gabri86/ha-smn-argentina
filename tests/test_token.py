"""Renovación del token: con margen, sin insistir ante un bloqueo de Cloudflare."""
import asyncio
import base64
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))

from custom_components.smn_argentina import api  # noqa: E402
from custom_components.smn_argentina.api import SMNClient, SMNTokenError  # noqa: E402
from custom_components.smn_argentina.event import tidy_title  # noqa: E402

CHALLENGE = "<html><head><title>Just a moment...</title></head></html>"


def make_token(exp: float) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"exp": int(exp)}).encode()).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{payload}.firma"


class Resp:
    def __init__(self, html, status):
        self.html, self.status = html, status
        self.headers = {"Server": "cloudflare", "cf-mitigated": "challenge"} if status == 403 else {}

    async def text(self, errors=None):
        return self.html

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class FakeWeb:
    """La página del SMN; `blocked` simula el desafío de Cloudflare."""

    def __init__(self, clock):
        self.clock = clock
        self.blocked = False
        self.requests = 0

    def get(self, url, **kwargs):
        self.requests += 1
        if self.blocked:
            return Resp(CHALLENGE, 403)
        tok = make_token(self.clock[0] + 3600)
        return Resp(f"localStorage.setItem('token', '{tok}');", 200)


@pytest.fixture
def clock(monkeypatch):
    now = [1_800_000_000.0]
    monkeypatch.setattr(api.time, "time", lambda: now[0])
    return now


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


def test_renews_early_and_survives_a_block(clock):
    web = FakeWeb(clock)
    client = SMNClient(web)
    first = run(client._refresh_token())
    assert web.requests == 1

    # Cada 15 minutos, como el coordinador. Hasta los 30 min no renueva.
    clock[0] += 15 * 60
    assert run(client._refresh_token()) == first
    assert web.requests == 1

    # A los 31 min intenta renovar, pero Cloudflare bloquea:
    # sigue con el token vigente y hace como mucho 2 pedidos (www y sin www).
    clock[0] += 16 * 60
    web.blocked = True
    assert run(client._refresh_token()) == first
    assert web.requests == 3

    # Varias consultas en paralelo en el mismo ciclo: ningún pedido más.
    async def many():
        return await asyncio.gather(*(client._refresh_token() for _ in range(6)))
    assert set(run(many())) == {first}
    assert web.requests == 3

    # 15 min después (pasó la espera de 10): vuelve a intentar, sigue bloqueado,
    # pero el token todavía vale (le quedan ~14 min).
    clock[0] += 15 * 60
    assert run(client._refresh_token()) == first
    assert web.requests == 5

    # Cloudflare deja pasar antes de que venza: token nuevo, sin ningún corte.
    clock[0] += 12 * 60
    web.blocked = False
    second = run(client._refresh_token())
    assert second != first
    assert web.requests == 6


def test_expired_token_and_block_raises_without_hammering(clock):
    web = FakeWeb(clock)
    client = SMNClient(web)
    run(client._refresh_token())
    clock[0] += 3600  # venció
    web.blocked = True
    with pytest.raises(SMNTokenError):
        run(client._refresh_token())
    assert web.requests == 3
    # En la espera de 10 minutos no vuelve a pedir la página.
    clock[0] += 5 * 60
    with pytest.raises(SMNTokenError):
        run(client._refresh_token())
    assert web.requests == 3
    clock[0] += 6 * 60
    web.blocked = False
    run(client._refresh_token())
    assert web.requests == 4


def test_rejected_token_forces_renewal(clock):
    web = FakeWeb(clock)
    client = SMNClient(web)
    run(client._refresh_token())
    clock[0] += 60
    run(client._refresh_token(force=True))
    assert web.requests == 2


def test_tidy_title():
    assert tidy_title("TORMENTAS FUERTES CON RAFAGAS Y OCASIONAL CAIDA DE GRANIZO. ") == (
        "Tormentas fuertes con rafagas y ocasional caida de granizo"
    )
    assert tidy_title("Lluvias intensas en el sur de Mendoza") == "Lluvias intensas en el sur de Mendoza"
    assert tidy_title(None) is None
