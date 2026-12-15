"""Cliente para la API que usa la web del SMN (ws1.smn.gob.ar).

El SMN no publica una API documentada. La web obtiene un token JWT que viene
incrustado en el HTML de la página de inicio y lo usa para consultar
ws1.smn.gob.ar. Este cliente hace lo mismo: descarga la página, extrae el
token, lo reutiliza hasta poco antes de que venza y lo renueva solo.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from typing import Any

import aiohttp

from .const import API_URL, WEB_URL

_LOGGER = logging.getLogger(__name__)

_TOKEN_RE = re.compile(
    r"localStorage\.setItem\(\s*['\"]token['\"]\s*,\s*['\"]([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)['\"]"
)
_TIMEOUT = aiohttp.ClientTimeout(total=30)
_TOKEN_MARGIN = 300  # segundos antes del vencimiento en que se renueva
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)
# Encabezados de un navegador real: algunos filtros anti-bots miran que estén.
_HEADERS_WEB = {
    "User-Agent": _USER_AGENT,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Sec-Ch-Ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
}
_WEB_URLS = (WEB_URL, "https://smn.gob.ar/")
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


class SMNError(Exception):
    """Error genérico del SMN."""


class SMNConnectionError(SMNError):
    """No se pudo conectar con el SMN."""


class SMNTokenError(SMNError):
    """No se pudo obtener el token de la web del SMN."""


class SMNNotFoundError(SMNError):
    """El SMN respondió 404: no tiene ese dato."""


def _token_expiry(token: str) -> float:
    """Devuelve el vencimiento (epoch) de un JWT, o +1 h si no se puede leer."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
        return float(data["exp"])
    except (IndexError, KeyError, ValueError, TypeError):
        return time.time() + 3600


def extract_token(html: str) -> str | None:
    """Busca el token en el HTML de la página de inicio del SMN."""
    match = _TOKEN_RE.search(html)
    return match.group(1) if match else None


class SMNClient:
    """Cliente asíncrono para los datos del SMN."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._token: str | None = None
        self._token_exp: float = 0
        self._lock = asyncio.Lock()

    def token_seconds_left(self) -> int | None:
        """Segundos hasta que vence el token (para el diagnóstico)."""
        if not self._token:
            return None
        return int(self._token_exp - time.time())

    async def _refresh_token(self, force: bool = False) -> str:
        async with self._lock:
            if (
                not force
                and self._token
                and self._token_exp - time.time() > _TOKEN_MARGIN
            ):
                return self._token
            problems: list[str] = []
            token: str | None = None
            for url in _WEB_URLS:
                _LOGGER.debug("Obteniendo un token nuevo de %s", url)
                try:
                    async with self._session.get(
                        url, headers=_HEADERS_WEB, timeout=_TIMEOUT
                    ) as resp:
                        html = await resp.text(errors="replace")
                        status = resp.status
                        server = resp.headers.get("Server", "?")
                        mitigated = resp.headers.get("cf-mitigated")
                        ray = resp.headers.get("cf-ray")
                except (aiohttp.ClientError, TimeoutError) as err:
                    problems.append(f"{url}: error de conexión ({err!r})")
                    continue
                token = extract_token(html)
                if token:
                    break
                title_match = _TITLE_RE.search(html)
                title = title_match.group(1).strip()[:80] if title_match else "-"
                detail = (
                    f"{url}: HTTP {status}, server={server}, título={title!r}, "
                    f"{len(html)} bytes"
                )
                if mitigated:
                    detail += f", cf-mitigated={mitigated}"
                if ray:
                    detail += f", cf-ray={ray}"
                problems.append(detail)
            if token is None:
                summary = " | ".join(problems)
                _LOGGER.warning("No se pudo obtener el token del SMN: %s", summary)
                if all("error de conexión" in p for p in problems):
                    raise SMNConnectionError(summary)
                raise SMNTokenError(summary)
            self._token = token
            self._token_exp = _token_expiry(token)
            return token

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        for attempt in range(2):
            token = await self._refresh_token(force=attempt > 0)
            try:
                async with self._session.get(
                    f"{API_URL}{path}",
                    params=params,
                    headers={
                        "Accept": "application/json",
                        "Authorization": f"JWT {token}",
                        "User-Agent": _USER_AGENT,
                        "Origin": "https://www.smn.gob.ar",
                        "Referer": WEB_URL,
                    },
                    timeout=_TIMEOUT,
                ) as resp:
                    if resp.status in (401, 403) and attempt == 0:
                        _LOGGER.debug("Token rechazado (HTTP %s), renovando", resp.status)
                        continue
                    if resp.status == 404:
                        raise SMNNotFoundError(f"HTTP 404 en {path}")
                    if resp.status >= 400:
                        raise SMNError(f"HTTP {resp.status} en {path}")
                    return await resp.json(content_type=None)
            except (aiohttp.ClientError, TimeoutError) as err:
                raise SMNConnectionError(f"Error consultando {path}: {err}") from err
        raise SMNTokenError("El SMN rechazó el token recién obtenido")

    # --- Imágenes ---------------------------------------------------------

    async def radar_images(self, product: str) -> list[str]:
        """Nombres de las últimas imágenes de un radar, la más nueva primero."""
        data = await self._get(f"/images/radar/{product}")
        return list((data or {}).get("list") or [])

    async def download(self, url: str) -> tuple[bytes, str | None]:
        """Descarga una imagen de estaticos.smn.gob.ar."""
        headers = dict(_HEADERS_WEB)
        headers["Accept"] = "image/avif,image/webp,image/png,image/*;q=0.8,*/*;q=0.5"
        headers["Referer"] = WEB_URL
        headers["Sec-Fetch-Dest"] = "image"
        headers["Sec-Fetch-Mode"] = "no-cors"
        headers["Sec-Fetch-Site"] = "same-site"
        try:
            async with self._session.get(url, headers=headers, timeout=_TIMEOUT) as resp:
                if resp.status >= 400:
                    raise SMNError(f"HTTP {resp.status} en {url}")
                return await resp.read(), resp.headers.get("Content-Type")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SMNConnectionError(f"Error descargando {url}: {err}") from err

    # --- Localidades -----------------------------------------------------

    async def search_locations(self, name: str) -> list[dict[str, Any]]:
        """Busca localidades por nombre."""
        rows = await self._get("/georef/location/search", {"name": name})
        results: list[dict[str, Any]] = []
        for row in rows or []:
            # [id, nombre, departamento, provincia, id_estación, id_ref,
            #  lon, lat, distancia_estación, nombre_estación]
            if not isinstance(row, list) or len(row) < 4:
                continue
            results.append(
                {
                    "id": int(row[0]),
                    "name": row[1],
                    "department": row[2],
                    "province": row[3],
                }
            )
        return results

    async def location_by_coord(self, lat: float, lon: float) -> dict[str, Any]:
        """Devuelve la localidad más cercana a unas coordenadas."""
        return await self._get(
            "/georef/location/coord", {"lat": round(lat, 4), "lon": round(lon, 4)}
        )

    async def location(self, location_id: int) -> dict[str, Any]:
        """Datos de una localidad (incluye el área de alertas)."""
        return await self._get(f"/georef/location/{location_id}")

    # --- Datos meteorológicos -------------------------------------------

    async def weather(self, location_id: int) -> dict[str, Any]:
        """Tiempo presente según la estación de referencia."""
        return await self._get(f"/weather/location/{location_id}")

    async def forecast(self, location_id: int) -> dict[str, Any]:
        """Pronóstico por franjas para los próximos días."""
        return await self._get(f"/forecast/location/{location_id}")

    async def alerts(self, location_id: int) -> dict[str, Any]:
        """Alertas del sistema de alerta temprana para la localidad."""
        return await self._get(f"/warning/alert/location/{location_id}")

    async def short_term_warnings(self, location_id: int) -> list[dict[str, Any]]:
        """Avisos a corto plazo vigentes para la localidad."""
        return await self._get(f"/warning/shortterm/location/{location_id}")

    async def _temperature_alert(self, kind: str, area_id: int) -> dict[str, Any]:
        try:
            return await self._get(f"/warning/{kind}/area/{area_id}")
        except SMNNotFoundError:
            # El SMN responde 404 cuando no tiene un aviso cargado para el
            # área. Su web lo toma como "sin alerta" y no muestra nada; acá
            # se hace lo mismo.
            return {"area_id": area_id, "level": 1, "sin_aviso_vigente": True}

    async def heat_alert(self, area_id: int) -> dict[str, Any]:
        """Alerta por temperaturas extremas de calor para el área."""
        return await self._temperature_alert("heat", area_id)

    async def cold_alert(self, area_id: int) -> dict[str, Any]:
        """Alerta por temperaturas extremas de frío para el área."""
        return await self._temperature_alert("cold", area_id)
