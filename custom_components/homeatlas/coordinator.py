"""Holt den Kurzstatus von HomeAtlas (/api/summary)."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, SCAN_SECONDS

_LOGGER = logging.getLogger(__name__)


class HomeAtlasAuthError(Exception):
    """Der API-Schlüssel wird abgelehnt."""


class HomeAtlasConnectError(Exception):
    """HomeAtlas ist nicht erreichbar oder antwortet unerwartet."""


async def fetch_summary(hass: HomeAssistant, url: str, token: str) -> dict:
    """Kurzstatus abrufen. Wirft HomeAtlasAuthError oder HomeAtlasConnectError."""
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(15):
            resp = await session.get(url.rstrip("/") + "/api/summary", headers={"Authorization": f"Bearer {token}"})
            if resp.status in (401, 403):
                raise HomeAtlasAuthError
            if resp.status != 200:
                raise HomeAtlasConnectError(f"HTTP {resp.status}")
            data = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise HomeAtlasConnectError(str(err)) from err
    if not isinstance(data, dict) or "level" not in data:
        raise HomeAtlasConnectError("Antwort ohne Kurzstatus")
    return data


class HomeAtlasCoordinator(DataUpdateCoordinator[dict]):
    """Fragt HomeAtlas alle zwei Minuten ab."""

    def __init__(self, hass: HomeAssistant, url: str, token: str) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=SCAN_SECONDS))
        self.url = url.rstrip("/")
        self._token = token

    async def _async_update_data(self) -> dict:
        try:
            return await fetch_summary(self.hass, self.url, self._token)
        except HomeAtlasAuthError as err:
            raise UpdateFailed("HomeAtlas lehnt den API-Schlüssel ab") from err
        except HomeAtlasConnectError as err:
            raise UpdateFailed(f"HomeAtlas nicht erreichbar: {err}") from err
