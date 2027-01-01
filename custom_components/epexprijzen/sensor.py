"""Sensor platform for epexprijzen.nl."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import parse_timestamp
from .const import (
    CONF_INTERVAL,
    CONF_PROVIDER,
    DOMAIN,
    INTERVAL_QUARTERLY,
    PROVIDERS,
)
from .coordinator import EpexPrijzenCoordinator

_LOGGER = logging.getLogger(__name__)

PRICE_UNIT = "€/kWh"
MARKET_TIME_ZONE = ZoneInfo("Europe/Amsterdam")


@dataclass(frozen=True, kw_only=True)
class EpexPrijzenSensorEntityDescription(SensorEntityDescription):
    """Describes an EP:Exprijzen sensor."""


SENSOR_DESCRIPTIONS: tuple[EpexPrijzenSensorEntityDescription, ...] = (
    EpexPrijzenSensorEntityDescription(
        key="current_price",
        translation_key="current_price",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="current_feed_in",
        translation_key="current_feed_in",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="today_min",
        translation_key="today_min",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="today_max",
        translation_key="today_max",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="today_avg",
        translation_key="today_avg",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="tomorrow_min",
        translation_key="tomorrow_min",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="tomorrow_max",
        translation_key="tomorrow_max",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
    EpexPrijzenSensorEntityDescription(
        key="tomorrow_avg",
        translation_key="tomorrow_avg",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
    ),
)


def _find_current_entry(
    entries: list[dict[str, Any]], now: datetime
) -> dict[str, Any] | None:
    """Return the entry covering the current time, if any."""
    return next(
        (
            entry
            for entry in entries
            if parse_timestamp(entry["start"]) <= now < parse_timestamp(entry["end"])
        ),
        None,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up EP:Exprijzen sensors from a config entry."""
    coordinator: EpexPrijzenCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        EpexPrijzenSensor(coordinator, entry, description)
        for description in SENSOR_DESCRIPTIONS
    )


class EpexPrijzenSensor(CoordinatorEntity[EpexPrijzenCoordinator], SensorEntity):
    """Representation of an EP:Exprijzen sensor."""

    entity_description: EpexPrijzenSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EpexPrijzenCoordinator,
        entry: ConfigEntry,
        description: EpexPrijzenSensorEntityDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = description

        config = {**entry.data, **entry.options}
        provider = config[CONF_PROVIDER]
        interval = config[CONF_INTERVAL]
        slug = f"{provider}_{interval}"

        self._interval = interval
        self._attr_unique_id = f"{slug}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, slug)},
            "name": PROVIDERS.get(provider, provider),
            "entry_type": "service",
            "model": f"{'Quarterly' if interval == INTERVAL_QUARTERLY else 'Hourly'} Price Data",
            "configuration_url": "https://epexprijzen.nl",
        }
        self._remove_time_tracker = None

    async def async_added_to_hass(self) -> None:
        """Run when entity about to be added to hass."""
        await super().async_added_to_hass()

        minutes = [0, 15, 30, 45] if self._interval == INTERVAL_QUARTERLY else [0]
        self._remove_time_tracker = async_track_utc_time_change(
            self.hass, self._async_time_update, minute=minutes, second=0
        )

    async def async_will_remove_from_hass(self) -> None:
        """Run when entity will be removed from hass."""
        await super().async_will_remove_from_hass()

        if self._remove_time_tracker:
            self._remove_time_tracker()
            self._remove_time_tracker = None

    @callback
    def _async_time_update(self, _now: datetime | None = None) -> None:
        """Update state at period boundaries."""
        if self.entity_description.key == "current_price" and _LOGGER.isEnabledFor(logging.DEBUG):
            current = _find_current_entry(self._today, datetime.now(timezone.utc))
            if current is None:
                _LOGGER.debug(
                    "No active price slot for %s/%s",
                    self.coordinator.provider,
                    self.coordinator.interval,
                )
            else:
                _LOGGER.debug(
                    "Active price slot for %s/%s: %s to %s, price=%s, feed_in=%s EUR/kWh",
                    self.coordinator.provider,
                    self.coordinator.interval,
                    current["start"],
                    current["end"],
                    current["price"],
                    current.get("feed_in", "unavailable"),
                )
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Keep valid cached prices usable during temporary API failures."""
        return self.coordinator.data is not None

    def _entries_for_day(self, offset: int) -> list[dict[str, Any]]:
        """Select cached entries by Dutch market date, including after midnight."""
        date = datetime.now(MARKET_TIME_ZONE).date() + timedelta(days=offset)
        data = self.coordinator.data
        return [
            entry
            for entry in data["today"] + data["tomorrow"]
            if parse_timestamp(entry["start"]).astimezone(MARKET_TIME_ZONE).date() == date
        ]

    @property
    def _today(self) -> list[dict[str, Any]]:
        return self._entries_for_day(0)

    @property
    def _tomorrow(self) -> list[dict[str, Any]]:
        return self._entries_for_day(1)

    @property
    def native_value(self) -> float | None:
        """Return the sensor value."""
        key = self.entity_description.key

        if key in ("current_price", "current_feed_in"):
            current = _find_current_entry(self._today, datetime.now(timezone.utc))
            if current is None:
                return None
            return current.get("price" if key == "current_price" else "feed_in")

        if key == "today_min":
            if not self._today:
                return None
            return min(e["price"] for e in self._today)

        if key == "today_max":
            if not self._today:
                return None
            return max(e["price"] for e in self._today)

        if key == "today_avg":
            if not self._today:
                return None
            prices = [e["price"] for e in self._today]
            return round(sum(prices) / len(prices), 6)

        if key == "tomorrow_min":
            if not self._tomorrow:
                return None
            return min(e["price"] for e in self._tomorrow)

        if key == "tomorrow_max":
            if not self._tomorrow:
                return None
            return max(e["price"] for e in self._tomorrow)

        if key == "tomorrow_avg":
            if not self._tomorrow:
                return None
            prices = [e["price"] for e in self._tomorrow]
            return round(sum(prices) / len(prices), 6)

        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra state attributes."""
        key = self.entity_description.key
        data = self.coordinator.data
        attrs: dict[str, Any] = {}

        if key == "current_price":
            attrs["today"] = self._today
            attrs["tomorrow"] = self._tomorrow if self._tomorrow else None
            current = _find_current_entry(self._today, datetime.now(timezone.utc))
            attrs["current_period"] = current["start"] if current else None
            market_date = datetime.now(MARKET_TIME_ZONE).date()
            for field in ("energy_tax", "provider_charge"):
                attrs[field] = None
                for source, prefix in (("today", ""), ("tomorrow", "tomorrow_")):
                    entries = data[source]
                    if (
                        entries
                        and parse_timestamp(entries[0]["start"])
                        .astimezone(MARKET_TIME_ZONE)
                        .date()
                        == market_date
                    ):
                        attrs[field] = data.get(f"{prefix}{field}")
                        break

        elif key in ("today_min", "today_max"):
            entries = self._today
            if entries:
                target_price = (
                    min(e["price"] for e in entries)
                    if "min" in key
                    else max(e["price"] for e in entries)
                )
                match = next((e for e in entries if e["price"] == target_price), None)
                if match:
                    attrs["timestamp"] = match["start"]
                    dt = parse_timestamp(match["start"])
                    local_dt = dt_util.as_local(dt)
                    attrs["local_time"] = local_dt.strftime("%H:%M")

        elif key in ("tomorrow_min", "tomorrow_max"):
            entries = self._tomorrow
            if entries:
                target_price = (
                    min(e["price"] for e in entries)
                    if "min" in key
                    else max(e["price"] for e in entries)
                )
                match = next((e for e in entries if e["price"] == target_price), None)
                if match:
                    attrs["timestamp"] = match["start"]
                    dt = parse_timestamp(match["start"])
                    local_dt = dt_util.as_local(dt)
                    attrs["local_time"] = local_dt.strftime("%H:%M")

        return attrs
