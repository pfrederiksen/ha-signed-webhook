"""The send engine: signing, cooldown, delivery and statistics for one target."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import signing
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
    EVENT_DELIVERY,
    SAVE_DELAY,
    STORAGE_VERSION,
    Outcome,
    SignatureFormat,
)

_LOGGER = logging.getLogger(__name__)

USER_AGENT = "ha-signed-webhook"


@dataclass(frozen=True)
class SendResult:
    """What happened to one `send` call."""

    outcome: Outcome
    http_status: int | None = None
    reason: str | None = None
    retry_in: int | None = None

    def as_response(self) -> dict[str, Any]:
        """Return a service-response friendly dict."""
        data: dict[str, Any] = {"status": self.outcome.value}
        if self.http_status is not None:
            data["http_status"] = self.http_status
        if self.reason is not None:
            data["reason"] = self.reason
        if self.retry_in is not None:
            data["retry_in"] = self.retry_in
        return data


class DeliveryError(Exception):
    """Raised by `async_send` when the receiver could not be reached or refused."""

    def __init__(self, result: SendResult) -> None:
        """Keep the result; the message never contains the URL or secret."""
        self.result = result
        detail = (
            f"HTTP {result.http_status}"
            if result.http_status is not None
            else result.reason or "request failed"
        )
        super().__init__(detail)


class WebhookTarget:
    """One configured destination plus its cooldown state and counters."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Create the target; call `async_load` before use."""
        self.hass = hass
        self.entry = entry
        self._lock = asyncio.Lock()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: list[Callable[[], None]] = []

        self.last_sent: float | None = None
        self.last_attempt: float | None = None
        self.last_http_status: int | None = None
        self.last_outcome: str | None = None
        self.last_error: str | None = None
        self.sent = 0
        self.skipped = 0
        self.failed = 0

    # -- configuration (options override the data given at setup) ---------

    def _opt(self, key: str, default: Any = None) -> Any:
        if key in self.entry.options:
            return self.entry.options[key]
        return self.entry.data.get(key, default)

    @property
    def url(self) -> str:
        """The destination URL (never logged)."""
        return self.entry.data[CONF_URL]

    @property
    def secret(self) -> str:
        """The shared signing secret (never logged)."""
        return self.entry.data[CONF_SECRET]

    @property
    def cooldown(self) -> int:
        """Default cooldown in seconds; 0 disables it."""
        return int(self._opt(CONF_COOLDOWN, DEFAULT_COOLDOWN))

    @property
    def timeout(self) -> int:
        """Request timeout in seconds."""
        return int(self._opt(CONF_TIMEOUT, DEFAULT_TIMEOUT))

    @property
    def verify_ssl(self) -> bool:
        """Whether TLS certificates are verified."""
        return bool(self._opt(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL))

    @property
    def signature_format(self) -> SignatureFormat:
        """The configured wire format."""
        return SignatureFormat(
            self._opt(CONF_SIGNATURE_FORMAT, SignatureFormat.TIMESTAMPED.value)
        )

    @property
    def signature_header(self) -> str:
        """Name of the signature header."""
        return self._opt(CONF_SIGNATURE_HEADER, DEFAULT_SIGNATURE_HEADER)

    @property
    def timestamp_header(self) -> str:
        """Name of the separate timestamp header (`timestamp_header` format)."""
        return self._opt(CONF_TIMESTAMP_HEADER, DEFAULT_TIMESTAMP_HEADER)

    # -- derived state -----------------------------------------------------

    @property
    def last_sent_dt(self) -> datetime | None:
        """Time of the last successful delivery."""
        return None if self.last_sent is None else dt_util.utc_from_timestamp(self.last_sent)

    @property
    def last_attempt_dt(self) -> datetime | None:
        """Time of the last delivery attempt."""
        return (
            None
            if self.last_attempt is None
            else dt_util.utc_from_timestamp(self.last_attempt)
        )

    def cooldown_remaining(self, cooldown: int | None = None) -> int:
        """Whole seconds left before another delivery is allowed."""
        window = self.cooldown if cooldown is None else cooldown
        if window <= 0 or self.last_sent is None:
            return 0
        elapsed = dt_util.utcnow().timestamp() - self.last_sent
        if elapsed < 0:  # clock moved backwards: do not block forever
            return 0
        return max(0, int(window - elapsed + 0.999))

    @property
    def cooldown_until(self) -> datetime | None:
        """When the default cooldown window ends, if it is still running."""
        remaining = self.cooldown_remaining()
        if not remaining:
            return None
        return dt_util.utcnow().replace(microsecond=0) + dt_util.dt.timedelta(
            seconds=remaining
        )

    # -- listeners ---------------------------------------------------------

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        """Call `update` whenever statistics change."""
        self._listeners.append(update)

        @callback
        def _remove() -> None:
            if update in self._listeners:
                self._listeners.remove(update)

        return _remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    # -- persistence -------------------------------------------------------

    async def async_load(self) -> None:
        """Restore cooldown state and counters saved before a restart."""
        data = await self._store.async_load() or {}
        self.last_sent = data.get("last_sent")
        self.last_attempt = data.get("last_attempt")
        self.last_http_status = data.get("last_http_status")
        self.last_outcome = data.get("last_outcome")
        self.last_error = data.get("last_error")
        self.sent = int(data.get("sent", 0))
        self.skipped = int(data.get("skipped", 0))
        self.failed = int(data.get("failed", 0))

    def _snapshot(self) -> dict[str, Any]:
        return {
            "last_sent": self.last_sent,
            "last_attempt": self.last_attempt,
            "last_http_status": self.last_http_status,
            "last_outcome": self.last_outcome,
            "last_error": self.last_error,
            "sent": self.sent,
            "skipped": self.skipped,
            "failed": self.failed,
        }

    async def async_flush(self) -> None:
        """Write state to disk now (used on unload)."""
        await self._store.async_save(self._snapshot())

    async def async_remove_storage(self) -> None:
        """Delete the stored state when the entry is removed."""
        await self._store.async_remove()

    # -- sending -----------------------------------------------------------

    async def async_send(
        self,
        payload: Mapping[str, Any],
        *,
        force: bool = False,
        cooldown: int | None = None,
    ) -> SendResult:
        """Sign and POST `payload`, honouring the cooldown.

        Returns a `SKIPPED` result when the cooldown is active. Raises
        `DeliveryError` when the receiver is unreachable or answers with a
        non-2xx status. The cooldown only starts after a successful delivery,
        so a failed attempt can be retried right away.
        """
        async with self._lock:
            if not force:
                remaining = self.cooldown_remaining(cooldown)
                if remaining:
                    return self._record_skip(remaining)
            result = await self._post(payload)
        if result.outcome is Outcome.FAILED:
            raise DeliveryError(result)
        return result

    def _record_skip(self, remaining: int) -> SendResult:
        self.skipped += 1
        self.last_outcome = Outcome.SKIPPED.value
        result = SendResult(Outcome.SKIPPED, reason="cooldown", retry_in=remaining)
        self._finish(result)
        return result

    async def _post(self, payload: Mapping[str, Any]) -> SendResult:
        body = signing.canonical_body(payload)
        now = dt_util.utcnow().timestamp()
        headers = {
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            **signing.build_headers(
                self.secret,
                body,
                self.signature_format,
                signature_header=self.signature_header,
                timestamp_header=self.timestamp_header,
                timestamp=int(now),
            ),
        }
        session = async_get_clientsession(self.hass, verify_ssl=self.verify_ssl)
        self.last_attempt = now
        try:
            async with session.post(
                self.url,
                data=body,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=self.timeout),
                allow_redirects=False,
            ) as resp:
                status = resp.status
        except TimeoutError:
            result = SendResult(Outcome.FAILED, reason="timeout")
        except aiohttp.ClientError as err:
            # Only the exception class is kept: messages can embed the URL.
            result = SendResult(Outcome.FAILED, reason=type(err).__name__)
        else:
            if 200 <= status < 300:
                result = SendResult(Outcome.SENT, http_status=status)
            elif 300 <= status < 400:
                result = SendResult(Outcome.FAILED, http_status=status, reason="redirect")
            else:
                result = SendResult(Outcome.FAILED, http_status=status, reason="http_error")

        if result.outcome is Outcome.SENT:
            self.sent += 1
            self.last_sent = now
            self.last_error = None
        else:
            self.failed += 1
            self.last_error = result.reason
            _LOGGER.warning(
                "Delivery to target %s failed (%s)",
                self.entry.title,
                result.http_status or result.reason,
            )
        self.last_http_status = result.http_status
        self.last_outcome = result.outcome.value
        self._finish(result)
        return result

    def _finish(self, result: SendResult) -> None:
        self._store.async_delay_save(self._snapshot, SAVE_DELAY)
        self.hass.bus.async_fire(
            EVENT_DELIVERY,
            {
                "entry_id": self.entry.entry_id,
                "target": self.entry.title,
                **result.as_response(),
            },
        )
        self._notify()
