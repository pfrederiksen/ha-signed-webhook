"""Shared fixtures for the Signed Webhook tests."""

from __future__ import annotations

from pathlib import Path

import pytest

try:  # pytest-homeassistant (HA 2026.12 and later)
    from pytest_homeassistant.common import MockConfigEntry
except ImportError:  # pytest-homeassistant-custom-component (older HA)
    from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.signed_webhook.const import (
    CONF_COOLDOWN,
    CONF_SECRET,
    CONF_URL,
    DOMAIN,
)

TEST_URL = "https://receiver.example.test/hooks/abc123"
TEST_SECRET = "test-secret-0123456789abcdef"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load the custom integration in tests."""
    yield


@pytest.fixture
def hass_config_dir(tmp_path: Path) -> str:
    """Give every test an empty config directory of its own."""
    return str(tmp_path)


@pytest.fixture
def make_entry():
    """Return a factory for config entries."""

    def _make(hass, *, title="Test target", options=None, url=TEST_URL):
        entry = MockConfigEntry(
            domain=DOMAIN,
            title=title,
            unique_id=title.lower().replace(" ", "_"),
            data={CONF_URL: url, CONF_SECRET: TEST_SECRET},
            options=options if options is not None else {CONF_COOLDOWN: 0},
        )
        entry.add_to_hass(hass)
        return entry

    return _make


@pytest.fixture
async def setup_entry(hass, make_entry):
    """Return a coroutine that creates and sets up a target."""

    async def _setup(**kwargs):
        entry = make_entry(hass, **kwargs)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    return _setup
