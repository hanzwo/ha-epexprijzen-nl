"""Data update coordinator for epexprijzen.nl."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import APIError, get_api
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class EpexPrijzenCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator that fetches energy price data from epexprijzen.nl."""

    def __init__(self, hass: HomeAssistant, provider: str, interval: str) -> None:
        """Initialise the coordinator."""
        self.provider = provider
        self.interval = interval
        self._api = get_api(hass)

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from the API."""
        try:
            return await self._api.async_get_prices(self.provider, self.interval)
        except APIError as err:
            _LOGGER.debug(
                "Price refresh failed for %s/%s; %s: %s",
                self.provider,
                self.interval,
                "using cached prices" if self.data is not None else "no cached prices available",
                err,
            )
            raise UpdateFailed(str(err)) from err
