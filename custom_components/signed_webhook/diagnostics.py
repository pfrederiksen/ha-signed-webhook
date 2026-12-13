"""Diagnostics with the URL and secret redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import SignedWebhookConfigEntry
from .const import CONF_SECRET, CONF_URL

TO_REDACT = {CONF_URL, CONF_SECRET}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SignedWebhookConfigEntry
) -> dict[str, Any]:
    """Return redacted configuration and delivery statistics."""
    target = entry.runtime_data
    return {
        "entry": {
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "state": {
            "signature_format": target.signature_format.value,
            "signature_header": target.signature_header,
            "cooldown": target.cooldown,
            "cooldown_remaining": target.cooldown_remaining(),
            "sent": target.sent,
            "skipped": target.skipped,
            "failed": target.failed,
            "last_outcome": target.last_outcome,
            "last_http_status": target.last_http_status,
            "last_error": target.last_error,
            "last_sent": target.last_sent_dt.isoformat() if target.last_sent_dt else None,
        },
    }
