"""Delivery statistics as sensors (Prometheus / Grafana friendly)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import SignedWebhookConfigEntry
from .const import DOMAIN
from .sender import WebhookTarget


@dataclass(frozen=True, kw_only=True)
class SignedWebhookSensorDescription(SensorEntityDescription):
    """Describe a statistic and how to read it from a target."""

    value_fn: Callable[[WebhookTarget], StateType | datetime]
    attrs_fn: Callable[[WebhookTarget], dict[str, Any]] | None = None


def _last_sent_attrs(target: WebhookTarget) -> dict[str, Any]:
    until = target.cooldown_until
    return {
        "cooldown_seconds": target.cooldown,
        "cooldown_until": until.isoformat() if until else None,
    }


def _status_attrs(target: WebhookTarget) -> dict[str, Any]:
    attempt = target.last_attempt_dt
    return {
        "outcome": target.last_outcome,
        "error": target.last_error,
        "last_attempt": attempt.isoformat() if attempt else None,
    }


SENSORS: tuple[SignedWebhookSensorDescription, ...] = (
    SignedWebhookSensorDescription(
        key="last_sent",
        translation_key="last_sent",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda t: t.last_sent_dt,
        attrs_fn=_last_sent_attrs,
    ),
    SignedWebhookSensorDescription(
        key="last_http_status",
        translation_key="last_http_status",
        value_fn=lambda t: t.last_http_status,
        attrs_fn=_status_attrs,
    ),
    SignedWebhookSensorDescription(
        key="deliveries_sent",
        translation_key="deliveries_sent",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda t: t.sent,
    ),
    SignedWebhookSensorDescription(
        key="deliveries_skipped",
        translation_key="deliveries_skipped",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda t: t.skipped,
    ),
    SignedWebhookSensorDescription(
        key="deliveries_failed",
        translation_key="deliveries_failed",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda t: t.failed,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SignedWebhookConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the statistics sensors for a target."""
    target = entry.runtime_data
    async_add_entities(
        SignedWebhookSensor(entry, target, description) for description in SENSORS
    )


class SignedWebhookSensor(SensorEntity):
    """One statistic of one target, pushed on every delivery attempt."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: SignedWebhookSensorDescription

    def __init__(
        self,
        entry: SignedWebhookConfigEntry,
        target: WebhookTarget,
        description: SignedWebhookSensorDescription,
    ) -> None:
        """Bind the sensor to its target."""
        self.entity_description = description
        self._target = target
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> StateType | datetime:
        """Current value of the statistic."""
        return self.entity_description.value_fn(self._target)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Extra detail for this statistic, if any."""
        fn = self.entity_description.attrs_fn
        return fn(self._target) if fn else None

    async def async_added_to_hass(self) -> None:
        """Subscribe to delivery updates."""
        self.async_on_remove(self._target.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
