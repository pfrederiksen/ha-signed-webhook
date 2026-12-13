"""End-to-end tests of the send service, cooldown, sensors and diagnostics."""

from __future__ import annotations

import asyncio
import logging
import time

import aiohttp
import pytest
from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

try:
    from pytest_homeassistant.common import async_capture_events
except ImportError:
    from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.signed_webhook import signing
from custom_components.signed_webhook.const import (
    CONF_COOLDOWN,
    CONF_SIGNATURE_FORMAT,
    CONF_SIGNATURE_HEADER,
    CONF_TIMESTAMP_HEADER,
    DOMAIN,
    EVENT_DELIVERY,
    SignatureFormat,
)
from custom_components.signed_webhook.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import TEST_SECRET, TEST_URL

PAYLOAD = {"event": "new_item", "name": "Example"}


async def _send(hass: HomeAssistant, entry, payload=None, **extra):
    return await hass.services.async_call(
        DOMAIN,
        "send",
        {"config_entry_id": entry.entry_id, "payload": payload or PAYLOAD, **extra},
        blocking=True,
        return_response=True,
    )


def _state(hass: HomeAssistant, entry, key: str):
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
    assert entity_id, key
    return hass.states.get(entity_id)


async def test_send_signs_and_posts(hass: HomeAssistant, setup_entry, aioclient_mock) -> None:
    aioclient_mock.post(TEST_URL, status=204)
    entry = await setup_entry()
    response = await _send(hass, entry)
    assert response == {"status": "sent", "http_status": 204}

    method, url, data, headers = aioclient_mock.mock_calls[0]
    assert (method, str(url)) == ("POST", TEST_URL)
    assert data == signing.canonical_body(PAYLOAD)
    assert headers["Content-Type"] == "application/json"
    assert signing.verify(
        TEST_SECRET,
        data,
        headers,
        SignatureFormat.TIMESTAMPED,
        signature_header="X-Signature",
        timestamp_header="X-Timestamp",
        now=int(time.time()),
    )


@pytest.mark.parametrize(
    ("fmt", "header", "ts_header"),
    [
        (SignatureFormat.TIMESTAMP_HEADER, "X-Hub-Signature", "X-Hub-Timestamp"),
        (SignatureFormat.BODY_ONLY, "X-Body-Signature", "X-Unused"),
    ],
)
async def test_send_honours_configured_format(
    hass: HomeAssistant, setup_entry, aioclient_mock, fmt, header, ts_header
) -> None:
    aioclient_mock.post(TEST_URL, status=200)
    entry = await setup_entry(
        options={
            CONF_COOLDOWN: 0,
            CONF_SIGNATURE_FORMAT: fmt.value,
            CONF_SIGNATURE_HEADER: header,
            CONF_TIMESTAMP_HEADER: ts_header,
        }
    )
    await _send(hass, entry)
    _, _, data, headers = aioclient_mock.mock_calls[0]
    assert signing.verify(
        TEST_SECRET,
        data,
        headers,
        fmt,
        signature_header=header,
        timestamp_header=ts_header,
        now=int(time.time()),
    )


async def test_cooldown_skips_then_allows(
    hass: HomeAssistant, setup_entry, aioclient_mock, freezer
) -> None:
    aioclient_mock.post(TEST_URL, status=200)
    entry = await setup_entry(options={CONF_COOLDOWN: 300})

    assert (await _send(hass, entry))["status"] == "sent"
    freezer.tick(100)
    skipped = await _send(hass, entry)
    assert skipped == {"status": "skipped", "reason": "cooldown", "retry_in": 200}
    assert aioclient_mock.call_count == 1

    freezer.tick(200)
    assert (await _send(hass, entry))["status"] == "sent"
    assert aioclient_mock.call_count == 2


async def test_force_and_per_call_cooldown(
    hass: HomeAssistant, setup_entry, aioclient_mock, freezer
) -> None:
    aioclient_mock.post(TEST_URL, status=200)
    entry = await setup_entry(options={CONF_COOLDOWN: 300})
    await _send(hass, entry)

    assert (await _send(hass, entry, force=True))["status"] == "sent"
    freezer.tick(10)
    assert (await _send(hass, entry, cooldown=5))["status"] == "sent"
    assert (await _send(hass, entry, cooldown=0))["status"] == "sent"
    assert (await _send(hass, entry, cooldown=60))["status"] == "skipped"


async def test_burst_collapses_into_one_delivery(
    hass: HomeAssistant, setup_entry, aioclient_mock
) -> None:
    aioclient_mock.post(TEST_URL, status=200)
    entry = await setup_entry(options={CONF_COOLDOWN: 300})
    results = await asyncio.gather(*(_send(hass, entry) for _ in range(5)))
    assert sorted(r["status"] for r in results) == ["sent"] + ["skipped"] * 4
    assert aioclient_mock.call_count == 1


async def test_cooldown_survives_reload(
    hass: HomeAssistant, setup_entry, aioclient_mock
) -> None:
    aioclient_mock.post(TEST_URL, status=200)
    entry = await setup_entry(options={CONF_COOLDOWN: 300})
    await _send(hass, entry)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (await _send(hass, entry))["status"] == "skipped"
    assert _state(hass, entry, "deliveries_sent").state == "1"


@pytest.mark.parametrize(
    ("kwargs", "detail"),
    [
        ({"status": 500}, "HTTP 500"),
        ({"status": 302}, "HTTP 302"),
        ({"exc": TimeoutError()}, "timeout"),
        ({"exc": aiohttp.ClientConnectionError("boom https://secret.example")}, "ClientConnectionError"),
    ],
)
async def test_failures_raise_and_do_not_start_cooldown(
    hass: HomeAssistant, setup_entry, aioclient_mock, caplog, kwargs, detail
) -> None:
    aioclient_mock.post(TEST_URL, **kwargs)
    entry = await setup_entry(options={CONF_COOLDOWN: 300})
    with caplog.at_level(logging.DEBUG), pytest.raises(HomeAssistantError) as err:
        await _send(hass, entry)
    assert detail in str(err.value)
    assert TEST_URL not in str(err.value) and TEST_SECRET not in str(err.value)
    assert TEST_URL not in caplog.text and TEST_SECRET not in caplog.text
    assert "secret.example" not in caplog.text

    assert _state(hass, entry, "deliveries_failed").state == "1"
    assert _state(hass, entry, "last_sent").state == "unknown"
    # a failed attempt must be retryable immediately
    aioclient_mock.clear_requests()
    aioclient_mock.post(TEST_URL, status=200)
    assert (await _send(hass, entry))["status"] == "sent"


async def test_sensors_report_statistics(
    hass: HomeAssistant, setup_entry, aioclient_mock
) -> None:
    aioclient_mock.post(TEST_URL, status=202)
    entry = await setup_entry(options={CONF_COOLDOWN: 300})
    await _send(hass, entry)
    await _send(hass, entry)

    assert _state(hass, entry, "deliveries_sent").state == "1"
    assert _state(hass, entry, "deliveries_skipped").state == "1"
    assert _state(hass, entry, "deliveries_failed").state == "0"
    status = _state(hass, entry, "last_http_status")
    assert status.state == "202"
    assert status.attributes["outcome"] == "skipped"
    last = _state(hass, entry, "last_sent")
    assert last.attributes["cooldown_seconds"] == 300
    assert last.attributes["cooldown_until"] is not None


async def test_delivery_event_is_fired(
    hass: HomeAssistant, setup_entry, aioclient_mock
) -> None:
    aioclient_mock.post(TEST_URL, status=200)
    events = async_capture_events(hass, EVENT_DELIVERY)
    entry = await setup_entry()
    await _send(hass, entry)
    await hass.async_block_till_done()
    assert len(events) == 1
    assert events[0].data["status"] == "sent"
    assert events[0].data["target"] == "Test target"
    assert TEST_URL not in str(events[0].data)


async def test_unknown_and_unloaded_targets(hass: HomeAssistant, setup_entry) -> None:
    entry = await setup_entry()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "send", {"config_entry_id": "nope", "payload": PAYLOAD}, blocking=True
        )
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "send",
            {"config_entry_id": entry.entry_id, "payload": PAYLOAD},
            blocking=True,
        )


async def test_service_validation(hass: HomeAssistant, setup_entry) -> None:
    import voluptuous as vol

    entry = await setup_entry()
    for bad in ({"cooldown": -1}, {"cooldown": 999999}, {"payload": "text"}):
        data = {"config_entry_id": entry.entry_id, "payload": PAYLOAD, **bad}
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(DOMAIN, "send", data, blocking=True)


async def test_diagnostics_redact_url_and_secret(hass: HomeAssistant, setup_entry) -> None:
    entry = await setup_entry()
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"]["url"] == REDACTED
    assert diag["entry"]["data"]["secret"] == REDACTED
    assert TEST_URL not in str(diag) and TEST_SECRET not in str(diag)
    assert diag["state"]["signature_format"] == "timestamped"


async def test_remove_entry_deletes_storage(hass: HomeAssistant, setup_entry) -> None:
    entry = await setup_entry()
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_get_entry(entry.entry_id) is None
