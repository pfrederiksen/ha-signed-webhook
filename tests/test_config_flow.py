"""Config, reconfigure and options flow tests."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.signed_webhook.const import (
    CONF_COOLDOWN,
    CONF_SECRET,
    CONF_SIGNATURE_FORMAT,
    CONF_SIGNATURE_HEADER,
    CONF_TIMEOUT,
    CONF_TIMESTAMP_HEADER,
    CONF_URL,
    CONF_VERIFY_SSL,
    DOMAIN,
)

from .conftest import TEST_SECRET, TEST_URL

USER_INPUT = {
    "name": "Alerts",
    CONF_URL: TEST_URL,
    CONF_SECRET: TEST_SECRET,
    CONF_COOLDOWN: 300,
}


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Alerts"
    assert result["data"] == {CONF_URL: TEST_URL, CONF_SECRET: TEST_SECRET}
    assert result["options"] == {CONF_COOLDOWN: 300}


async def test_user_flow_rejects_bad_input(hass: HomeAssistant) -> None:
    cases = [
        ({"name": "  "}, "name", "invalid_name"),
        ({CONF_URL: "ftp://example.test/x"}, CONF_URL, "invalid_url"),
        ({CONF_URL: "not a url"}, CONF_URL, "invalid_url"),
        ({CONF_SECRET: "short"}, CONF_SECRET, "secret_too_short"),
    ]
    for override, field, error in cases:
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**USER_INPUT, **override}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {field: error}


async def test_user_flow_aborts_on_duplicate_name(hass: HomeAssistant, make_entry) -> None:
    make_entry(hass, title="Alerts")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_changes_url_and_keeps_secret(
    hass: HomeAssistant, setup_entry
) -> None:
    entry = await setup_entry()
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "https://other.example.test/h"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_URL] == "https://other.example.test/h"
    assert entry.data[CONF_SECRET] == TEST_SECRET


async def test_reconfigure_rotates_secret_and_validates(
    hass: HomeAssistant, setup_entry
) -> None:
    entry = await setup_entry()
    result = await entry.start_reconfigure_flow(hass)
    bad = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "nope"}
    )
    assert bad["errors"] == {CONF_URL: "invalid_url"}
    short = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: TEST_URL, CONF_SECRET: "tiny"}
    )
    assert short["errors"] == {CONF_SECRET: "secret_too_short"}
    done = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: TEST_URL, CONF_SECRET: "a-new-secret-0123456789"}
    )
    assert done["type"] is FlowResultType.ABORT
    assert entry.data[CONF_SECRET] == "a-new-secret-0123456789"


async def test_options_flow(hass: HomeAssistant, setup_entry) -> None:
    entry = await setup_entry()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SIGNATURE_FORMAT: "timestamp_header",
            CONF_SIGNATURE_HEADER: "X-Hub-Signature",
            CONF_TIMESTAMP_HEADER: "X-Hub-Timestamp",
            CONF_COOLDOWN: 60,
            CONF_TIMEOUT: 5,
            CONF_VERIFY_SSL: False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_SIGNATURE_FORMAT: "timestamp_header",
        CONF_SIGNATURE_HEADER: "X-Hub-Signature",
        CONF_TIMESTAMP_HEADER: "X-Hub-Timestamp",
        CONF_COOLDOWN: 60,
        CONF_TIMEOUT: 5,
        CONF_VERIFY_SSL: False,
    }


async def test_reconfigure_reloads_entry_once(
    hass: HomeAssistant, setup_entry, caplog
) -> None:
    """Reconfigure leaves the single reload to the update listener."""
    entry = await setup_entry()
    result = await entry.start_reconfigure_flow(hass)
    with patch.object(
        hass.config_entries, "async_reload", wraps=hass.config_entries.async_reload
    ) as reload:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: "https://other.example.test/h"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_URL] == "https://other.example.test/h"
    assert reload.await_count == 1
    assert "update listener" not in caplog.text


async def test_reconfigure_unchanged_does_not_reload(
    hass: HomeAssistant, setup_entry
) -> None:
    """Submitting the same values leaves the loaded entry alone."""
    entry = await setup_entry()
    result = await entry.start_reconfigure_flow(hass)
    with patch.object(
        hass.config_entries, "async_reload", wraps=hass.config_entries.async_reload
    ) as reload:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: TEST_URL}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert reload.await_count == 0
