"""Client for the epexprijzen.nl API."""
from __future__ import annotations

import asyncio
import json
import math
import time
from datetime import datetime
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import API_CLIENT, API_URL, DOMAIN, USER_AGENT


class APIError(Exception):
    """An API request failed."""

    def __init__(self, message: str, *, error_key: str = "cannot_connect") -> None:
        """Store an error suitable for a config flow."""
        super().__init__(message)
        self.error_key = error_key


def parse_timestamp(value: str) -> datetime:
    """Parse an API timestamp with its timezone."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp has no timezone")
    return parsed


def _validate_response(data: Any) -> dict[str, Any]:
    """Validate fields used by the integration."""
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    for day in ("today", "tomorrow"):
        entries = data.get(day)
        if not isinstance(entries, list):
            raise ValueError(f"{day} must be a list")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(f"{day} contains a non-object")
            start, end = entry.get("start"), entry.get("end")
            if not isinstance(start, str) or not isinstance(end, str):
                raise ValueError("Missing interval timestamps")
            if parse_timestamp(start) >= parse_timestamp(end):
                raise ValueError("Invalid interval")
            for field in ("price", "feed_in"):
                if field == "feed_in" and field not in entry:
                    continue
                value = entry.get(field)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                ):
                    raise ValueError(f"Invalid {field}")
    return data


class EpexPrijzenAPI:
    """Share rate limiting between all entries and configuration flows."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the API client."""
        self.hass = hass
        self._lock = asyncio.Lock()
        self._next_request = 0.0
        self._retry_after = 0.0

    async def async_get_prices(self, provider: str, interval: str) -> dict[str, Any]:
        """Request and validate prices."""
        async with self._lock:
            now = time.monotonic()
            if now < self._retry_after:
                raise APIError(
                    f"API rate limit reached; retry in {math.ceil(self._retry_after - now)} seconds",
                    error_key="rate_limited",
                )
            await asyncio.sleep(max(0, self._next_request - now))
            self._next_request = time.monotonic() + 6.1
            session = async_get_clientsession(self.hass)
            try:
                async with session.get(
                    API_URL.format(provider=provider, interval=interval),
                    headers={"User-Agent": USER_AGENT},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    if response.status == 429:
                        retry_header = response.headers.get("Retry-After", "")
                        retry = int(retry_header) if retry_header.isdecimal() else 60
                        self._retry_after = time.monotonic() + max(retry, 1)
                        raise APIError(
                            f"API rate limit reached; retry in {retry} seconds",
                            error_key="rate_limited",
                        )
                    if response.status == 404:
                        raise APIError(
                            f"Unknown provider or interval: {provider}/{interval} (HTTP 404)",
                            error_key="unknown_provider",
                        )
                    response.raise_for_status()
                    data = await response.json()
            except (aiohttp.ContentTypeError, json.JSONDecodeError, UnicodeDecodeError) as err:
                raise APIError(f"Invalid API response: {err}", error_key="invalid_response") from err
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise APIError(f"Error communicating with epexprijzen.nl: {err}") from err
            try:
                return _validate_response(data)
            except (TypeError, ValueError, OverflowError) as err:
                raise APIError(f"Invalid API response: {err}", error_key="invalid_response") from err


def get_api(hass: HomeAssistant) -> EpexPrijzenAPI:
    """Return the shared API client."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if API_CLIENT not in domain_data:
        domain_data[API_CLIENT] = EpexPrijzenAPI(hass)
    return domain_data[API_CLIENT]
