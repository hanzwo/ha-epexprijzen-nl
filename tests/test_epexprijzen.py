"""Tests for the epexprijzen API v2 integration."""

import logging
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.epexprijzen.api import APIError, EpexPrijzenAPI, _validate_response
from custom_components.epexprijzen.const import API_URL, DOMAIN, USER_AGENT

pytestmark = pytest.mark.asyncio


@pytest.fixture
def prices():
    """A small response spanning Dutch midnight."""
    return {
        "today": [
            {"start": "2027-01-01T22:45:00Z", "end": "2027-01-01T23:00:00Z", "price": 0.3, "feed_in": 0.0},
        ],
        "tomorrow": [
            {"start": "2027-01-01T23:00:00Z", "end": "2027-01-01T23:15:00Z", "price": 0.2, "feed_in": -0.01},
            {"start": "2027-01-01T23:15:00Z", "end": "2027-01-01T23:30:00Z", "price": 0.1},
        ],
        "energy_tax": 0.1,
        "provider_charge": 0.02,
        "tomorrow_energy_tax": 0.11,
        "tomorrow_provider_charge": 0.03,
    }


async def test_sensor_boundaries_and_midnight(hass, freezer, prices, caplog):
    """Existing sensors and the new feed-in sensor update without an API call."""
    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    freezer.move_to("2027-01-01 22:50:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"provider": "engie", "price_interval": "quarterly"},
        unique_id="engie_quarterly",
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.epexprijzen.api.EpexPrijzenAPI.async_get_prices",
        new_callable=AsyncMock,
        return_value=prices,
    ) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
        entity_ids = {
            key: registry.async_get_entity_id("sensor", DOMAIN, f"engie_quarterly_{key}")
            for key in ("current_price", "current_feed_in", "today_min", "tomorrow_min")
        }
        assert all(entity_ids.values())
        current = hass.states.get(entity_ids["current_price"])
        assert float(current.state) == 0.3
        assert current.attributes["today"][0]["start"] == "2027-01-01T22:45:00Z"
        assert "t" not in current.attributes["today"][0]
        assert float(hass.states.get(entity_ids["current_feed_in"]).state) == 0.0
        assert float(hass.states.get(entity_ids["tomorrow_min"]).state) == 0.1

        freezer.move_to("2027-01-01 23:00:00+00:00")
        async_fire_time_changed(hass, datetime(2027, 1, 1, 23, 0, tzinfo=timezone.utc))
        await hass.async_block_till_done()
        current = hass.states.get(entity_ids["current_price"])
        assert float(current.state) == 0.2
        assert current.attributes["energy_tax"] == 0.11
        assert current.attributes["tomorrow"] is None
        assert float(hass.states.get(entity_ids["today_min"]).state) == 0.1
        assert hass.states.get(entity_ids["tomorrow_min"]).state == "unknown"
        assert float(hass.states.get(entity_ids["current_feed_in"]).state) == -0.01
        assert (
            "Active price slot for engie/quarterly: 2027-01-01T23:00:00Z to "
            "2027-01-01T23:15:00Z, price=0.2, feed_in=-0.01 EUR/kWh"
        ) in caplog.text

        freezer.move_to("2027-01-01 23:15:00+00:00")
        async_fire_time_changed(hass, datetime(2027, 1, 1, 23, 15, tzinfo=timezone.utc))
        await hass.async_block_till_done()
        assert float(hass.states.get(entity_ids["current_price"]).state) == 0.1
        assert hass.states.get(entity_ids["current_feed_in"]).state == "unknown"
        assert "price=0.1, feed_in=unavailable EUR/kWh" in caplog.text
        assert fetch.call_count == 1

        freezer.move_to("2027-01-01 23:30:00+00:00")
        async_fire_time_changed(hass, datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc))
        await hass.async_block_till_done()
        assert hass.states.get(entity_ids["current_price"]).state == "unknown"
        assert "No active price slot for engie/quarterly" in caplog.text
        slot_logs = [record for record in caplog.records if "price slot for engie/quarterly" in record.message]
        assert len(slot_logs) == 3


async def test_cached_data_survives_failed_refresh(hass, freezer, prices, caplog):
    """A failed refresh does not prevent cached tomorrow data rolling over."""
    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    freezer.move_to("2027-01-01 22:50:00+00:00")
    entry = MockConfigEntry(domain=DOMAIN, data={"provider": "engie", "price_interval": "hourly"})
    entry.add_to_hass(hass)
    with patch(
        "custom_components.epexprijzen.api.EpexPrijzenAPI.async_get_prices",
        new_callable=AsyncMock,
        side_effect=[prices, APIError("Connection failed")],
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = hass.data[DOMAIN][entry.entry_id]
        await coordinator.async_refresh()
        assert "Price refresh failed for engie/hourly; using cached prices: Connection failed" in caplog.text
        freezer.move_to("2027-01-01 23:00:00+00:00")
        async_fire_time_changed(hass, datetime(2027, 1, 1, 23, 0, tzinfo=timezone.utc))
        await hass.async_block_till_done()
        from homeassistant.helpers import entity_registry as er

        entity_id = er.async_get(hass).async_get_entity_id(
            "sensor", DOMAIN, "engie_hourly_current_price"
        )
        assert float(hass.states.get(entity_id).state) == 0.2


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("2027-03-28T00:45:00Z", "2027-03-28T01:00:00Z"),
        ("2027-10-31T00:45:00Z", "2027-10-31T01:00:00Z"),
    ],
)
async def test_dst_slot_boundaries(before, after):
    """The skipped and repeated local hour use distinct UTC time slots."""
    from custom_components.epexprijzen.api import parse_timestamp
    from custom_components.epexprijzen.sensor import _find_current_entry

    entries = [
        {"start": before, "end": after, "price": 0.3},
        {"start": after, "end": parse_timestamp(after).replace(minute=15).isoformat(), "price": 0.2},
    ]
    assert _find_current_entry(entries, parse_timestamp(before))["price"] == 0.3
    assert _find_current_entry(entries, parse_timestamp(after))["price"] == 0.2


@pytest.mark.parametrize(
    "entry",
    [
        {"t": "2027-01-01T00:00:00Z", "price": 0.2},
        {"start": "2027-01-01T00:00:00", "end": "2027-01-01T01:00:00", "price": 0.2},
        {"start": "2027-01-01T00:00:00Z", "end": "2027-01-01T01:00:00Z", "price": float("nan")},
        {"start": "2027-01-01T00:00:00Z", "end": "2027-01-01T00:00:00Z", "price": 0.2},
    ],
)
async def test_reject_invalid_entries(entry):
    """Malformed slots are rejected before reaching sensors."""
    with pytest.raises(ValueError):
        _validate_response({"today": [entry], "tomorrow": []})


class FakeResponse:
    """Minimal asynchronous HTTP response."""

    def __init__(self, status, data=None, headers=None):
        self.status = status
        self.data = data
        self.headers = headers or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientResponseError(None, (), status=self.status)

    async def json(self):
        return self.data


async def test_client_rate_limit_and_headers(hass, prices, monkeypatch, caplog):
    """429 blocks all requests on the shared client until Retry-After."""
    import custom_components.epexprijzen.api as api

    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(api, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(api.asyncio, "sleep", AsyncMock())
    get = Mock(
        side_effect=[FakeResponse(429, headers={"Retry-After": "30"}), FakeResponse(200, prices)]
    )
    monkeypatch.setattr(api, "async_get_clientsession", lambda hass: SimpleNamespace(get=get))
    client = EpexPrijzenAPI(hass)
    with pytest.raises(APIError, match="rate limit"):
        await client.async_get_prices("engie", "quarterly")
    clock.now = 129.0
    with pytest.raises(APIError, match="rate limit"):
        await client.async_get_prices("tibber", "hourly")
    assert get.call_count == 1
    clock.now = 130.0
    assert await client.async_get_prices("engie", "quarterly") == prices
    assert get.call_args.args[0] == API_URL.format(provider="engie", interval="quarterly")
    assert get.call_args.kwargs["headers"]["User-Agent"] == USER_AGENT
    assert "API response for engie/quarterly: HTTP 429 headers after" in caplog.text
    assert "API rate limit for engie/quarterly: retry in 30 seconds" in caplog.text
    assert "Skipping API request for tibber/hourly: rate limit retry in 1.0 seconds" in caplog.text
    assert "API response for engie/quarterly: HTTP 200 headers after" in caplog.text
    assert "Received prices for engie/quarterly: 1 today slots, 2 tomorrow slots" in caplog.text
    assert "2027-01-01T22:45:00Z" not in caplog.text


async def test_client_logs_request_spacing(hass, prices, monkeypatch, caplog):
    """A delayed request is visible without logging its response body."""
    import custom_components.epexprijzen.api as api

    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    monkeypatch.setattr(api, "time", SimpleNamespace(monotonic=lambda: 100.0))
    monkeypatch.setattr(api.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(
        api,
        "async_get_clientsession",
        lambda hass: SimpleNamespace(get=lambda *args, **kwargs: FakeResponse(200, prices)),
    )
    client = EpexPrijzenAPI(hass)
    await client.async_get_prices("engie", "quarterly")
    await client.async_get_prices("tibber", "hourly")
    assert "Delaying API request for tibber/hourly by 6.1 seconds" in caplog.text


async def test_debug_logging_can_be_enabled(hass, prices, monkeypatch, caplog):
    """The integration logger controls the new request diagnostics."""
    import custom_components.epexprijzen.api as api

    monkeypatch.setattr(api.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(
        api,
        "async_get_clientsession",
        lambda hass: SimpleNamespace(get=lambda *args, **kwargs: FakeResponse(200, prices)),
    )
    client = EpexPrijzenAPI(hass)
    caplog.set_level(logging.INFO, logger="custom_components.epexprijzen")
    await client.async_get_prices("engie", "quarterly")
    assert "Requesting prices for engie/quarterly" not in caplog.text
    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    await client.async_get_prices("engie", "quarterly")
    assert "Requesting prices for engie/quarterly" in caplog.text


async def test_unknown_provider(hass, monkeypatch):
    """Unsupported providers produce a clear config flow error."""
    import custom_components.epexprijzen.api as api
    from custom_components.epexprijzen.config_flow import _test_connection

    monkeypatch.setattr(
        api,
        "async_get_clientsession",
        lambda hass: SimpleNamespace(get=lambda *args, **kwargs: FakeResponse(404)),
    )
    assert await _test_connection(hass, "atoom-alliantie", "hourly") == "unknown_provider"


async def test_invalid_api_response(hass, monkeypatch, caplog):
    """A malformed successful response is reported as an API error."""
    import custom_components.epexprijzen.api as api

    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    monkeypatch.setattr(
        api,
        "async_get_clientsession",
        lambda hass: SimpleNamespace(get=lambda *args, **kwargs: FakeResponse(200, {"today": []})),
    )
    with pytest.raises(APIError) as error:
        await EpexPrijzenAPI(hass).async_get_prices("engie", "quarterly")
    assert error.value.error_key == "invalid_response"
    assert "Invalid API response for engie/quarterly: tomorrow must be a list" in caplog.text


async def test_api_timeout(hass, monkeypatch, caplog):
    """Timeouts are surfaced to the coordinator and configuration flow."""
    import custom_components.epexprijzen.api as api

    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    def timeout(*args, **kwargs):
        raise TimeoutError("request timed out")

    monkeypatch.setattr(
        api, "async_get_clientsession", lambda hass: SimpleNamespace(get=timeout)
    )
    with pytest.raises(APIError, match="timed out") as error:
        await EpexPrijzenAPI(hass).async_get_prices("engie", "quarterly")
    assert error.value.error_key == "cannot_connect"
    assert "API request for engie/quarterly failed after" in caplog.text


async def test_config_flow_uses_v2_client(hass, prices):
    """A new entry validates through the same client as the coordinator."""
    with patch(
        "custom_components.epexprijzen.api.EpexPrijzenAPI.async_get_prices",
        new_callable=AsyncMock,
        return_value=prices,
    ) as fetch:
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        assert result["type"] == "form"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"provider": "engie", "price_interval": "quarterly"},
        )
        assert result["type"] == "create_entry"
        assert result["data"] == {"provider": "engie", "price_interval": "quarterly"}
        fetch.assert_awaited_with("engie", "quarterly")


async def test_existing_unsupported_provider_can_change_options(hass, prices, caplog):
    """An unsupported existing entry can be changed without replacing it."""
    caplog.set_level(logging.DEBUG, logger="custom_components.epexprijzen")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"provider": "atoom-alliantie", "price_interval": "hourly"},
        unique_id="atoom-alliantie_hourly",
    )
    entry.add_to_hass(hass)

    async def get_prices(provider, interval):
        if provider == "atoom-alliantie":
            raise APIError("Unknown provider or interval: atoom-alliantie/hourly (HTTP 404)")
        return prices

    with patch(
        "custom_components.epexprijzen.api.EpexPrijzenAPI.async_get_prices",
        side_effect=get_prices,
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        assert "Price refresh failed for atoom-alliantie/hourly; no cached prices available" in caplog.text
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] == "form"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"provider": "engie", "price_interval": "hourly"}
        )
        assert result["type"] == "create_entry"
        assert entry.options["provider"] == "engie"
        assert entry.data["provider"] == "atoom-alliantie"
