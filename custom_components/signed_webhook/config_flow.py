"""Config, reconfigure and options flows."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import slugify
from yarl import URL

from .const import (
    CONF_COOLDOWN,
    CONF_SECRET,
    CONF_SIGNATURE_FORMAT,
    CONF_SIGNATURE_HEADER,
    CONF_TIMEOUT,
    CONF_TIMESTAMP_HEADER,
    CONF_URL,
    CONF_VERIFY_SSL,
    DEFAULT_COOLDOWN,
    DEFAULT_SIGNATURE_HEADER,
    DEFAULT_TIMEOUT,
    DEFAULT_TIMESTAMP_HEADER,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    MAX_COOLDOWN,
    MAX_TIMEOUT,
    MIN_SECRET_LENGTH,
    SignatureFormat,
)

# RFC 9110 token characters, enough to catch typos without being clever.
_HEADER_NAME = vol.Match(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]+$")

_SECRET_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
_COOLDOWN_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=0,
        max=MAX_COOLDOWN,
        step=1,
        mode=NumberSelectorMode.BOX,
        unit_of_measurement="s",
    )
)
_TIMEOUT_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=1,
        max=MAX_TIMEOUT,
        step=1,
        mode=NumberSelectorMode.BOX,
        unit_of_measurement="s",
    )
)


def _valid_url(value: str) -> bool:
    try:
        url = URL(value.strip())
    except ValueError:
        return False
    return url.scheme in ("http", "https") and bool(url.host)


class SignedWebhookConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create and reconfigure webhook targets."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> SignedWebhookOptionsFlow:
        """Return the options flow."""
        return SignedWebhookOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the essentials: name, URL, secret and cooldown."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input["name"].strip()
            if not name or not slugify(name):
                errors["name"] = "invalid_name"
            elif not _valid_url(user_input[CONF_URL]):
                errors[CONF_URL] = "invalid_url"
            elif len(user_input[CONF_SECRET]) < MIN_SECRET_LENGTH:
                errors[CONF_SECRET] = "secret_too_short"
            else:
                await self.async_set_unique_id(slugify(name))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_URL: user_input[CONF_URL].strip(),
                        CONF_SECRET: user_input[CONF_SECRET],
                    },
                    options={CONF_COOLDOWN: int(user_input[CONF_COOLDOWN])},
                )

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required("name", default=defaults.get("name", "")): str,
                vol.Required(CONF_URL, default=defaults.get(CONF_URL, "")): _URL_SELECTOR,
                vol.Required(CONF_SECRET): _SECRET_SELECTOR,
                vol.Required(
                    CONF_COOLDOWN, default=defaults.get(CONF_COOLDOWN, DEFAULT_COOLDOWN)
                ): _COOLDOWN_SELECTOR,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the URL or rotate the secret (blank secret keeps the old one)."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            new_secret = user_input.get(CONF_SECRET) or entry.data[CONF_SECRET]
            if not _valid_url(user_input[CONF_URL]):
                errors[CONF_URL] = "invalid_url"
            elif len(new_secret) < MIN_SECRET_LENGTH:
                errors[CONF_SECRET] = "secret_too_short"
            else:
                # The update listener in __init__.py reloads the entry, so only
                # update it here; reloading as well would reload it twice.
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={
                        **entry.data,
                        CONF_URL: user_input[CONF_URL].strip(),
                        CONF_SECRET: new_secret,
                    },
                )
                return self.async_abort(reason="reconfigure_successful")

        schema = vol.Schema(
            {
                vol.Required(CONF_URL, default=entry.data[CONF_URL]): _URL_SELECTOR,
                vol.Optional(CONF_SECRET): _SECRET_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )


class SignedWebhookOptionsFlow(OptionsFlow):
    """Tune signing format, headers, cooldown and timeouts."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the optional settings."""
        opts = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_SIGNATURE_FORMAT: user_input[CONF_SIGNATURE_FORMAT],
                    CONF_SIGNATURE_HEADER: user_input[CONF_SIGNATURE_HEADER].strip(),
                    CONF_TIMESTAMP_HEADER: user_input[CONF_TIMESTAMP_HEADER].strip(),
                    CONF_COOLDOWN: int(user_input[CONF_COOLDOWN]),
                    CONF_TIMEOUT: int(user_input[CONF_TIMEOUT]),
                    CONF_VERIFY_SSL: user_input[CONF_VERIFY_SSL],
                }
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SIGNATURE_FORMAT,
                    default=opts.get(CONF_SIGNATURE_FORMAT, SignatureFormat.TIMESTAMPED),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[f.value for f in SignatureFormat],
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key=CONF_SIGNATURE_FORMAT,
                    )
                ),
                vol.Required(
                    CONF_SIGNATURE_HEADER,
                    default=opts.get(CONF_SIGNATURE_HEADER, DEFAULT_SIGNATURE_HEADER),
                ): vol.All(str, _HEADER_NAME),
                vol.Required(
                    CONF_TIMESTAMP_HEADER,
                    default=opts.get(CONF_TIMESTAMP_HEADER, DEFAULT_TIMESTAMP_HEADER),
                ): vol.All(str, _HEADER_NAME),
                vol.Required(
                    CONF_COOLDOWN, default=opts.get(CONF_COOLDOWN, DEFAULT_COOLDOWN)
                ): _COOLDOWN_SELECTOR,
                vol.Required(
                    CONF_TIMEOUT, default=opts.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
                ): _TIMEOUT_SELECTOR,
                vol.Required(
                    CONF_VERIFY_SSL,
                    default=opts.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
