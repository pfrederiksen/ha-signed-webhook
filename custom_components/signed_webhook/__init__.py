"""Signed Webhook: send HMAC-signed outbound webhooks from Home Assistant."""

from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_COOLDOWN,
    ATTR_FORCE,
    ATTR_PAYLOAD,
    DOMAIN,
    MAX_COOLDOWN,
    SERVICE_SEND,
)
from .sender import DeliveryError, WebhookTarget

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor"]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type SignedWebhookConfigEntry = ConfigEntry[WebhookTarget]

SEND_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_PAYLOAD): dict,
        vol.Optional(ATTR_FORCE, default=False): cv.boolean,
        vol.Optional(ATTR_COOLDOWN): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=MAX_COOLDOWN)
        ),
    }
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the `send` service once for the whole integration."""

    async def _handle_send(call: ServiceCall) -> ServiceResponse:
        entry = hass.config_entries.async_get_entry(call.data[ATTR_CONFIG_ENTRY_ID])
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_target",
            )
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="target_not_loaded",
                translation_placeholders={"target": entry.title},
            )
        target: WebhookTarget = entry.runtime_data
        try:
            result = await target.async_send(
                call.data[ATTR_PAYLOAD],
                force=call.data[ATTR_FORCE],
                cooldown=call.data.get(ATTR_COOLDOWN),
            )
        except DeliveryError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="delivery_failed",
                translation_placeholders={"target": entry.title, "detail": str(err)},
            ) from err
        return result.as_response()

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND,
        _handle_send,
        schema=SEND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SignedWebhookConfigEntry) -> bool:
    """Set up one webhook target."""
    target = WebhookTarget(hass, entry)
    await target.async_load()
    entry.runtime_data = target
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SignedWebhookConfigEntry) -> bool:
    """Unload a target and flush its state to disk."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_flush()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the stored cooldown state of a removed target."""
    await WebhookTarget(hass, entry).async_remove_storage()


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
