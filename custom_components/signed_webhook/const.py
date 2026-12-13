"""Constants for the Signed Webhook integration."""

from __future__ import annotations

from enum import StrEnum

DOMAIN = "signed_webhook"

CONF_URL = "url"
CONF_SECRET = "secret"
CONF_SIGNATURE_FORMAT = "signature_format"
CONF_SIGNATURE_HEADER = "signature_header"
CONF_TIMESTAMP_HEADER = "timestamp_header"
CONF_COOLDOWN = "cooldown"
CONF_TIMEOUT = "timeout"
CONF_VERIFY_SSL = "verify_ssl"

DEFAULT_SIGNATURE_HEADER = "X-Signature"
DEFAULT_TIMESTAMP_HEADER = "X-Timestamp"
DEFAULT_COOLDOWN = 0
DEFAULT_TIMEOUT = 15
DEFAULT_VERIFY_SSL = True

MIN_SECRET_LENGTH = 16
MAX_COOLDOWN = 86400
MAX_TIMEOUT = 120

SERVICE_SEND = "send"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_PAYLOAD = "payload"
ATTR_FORCE = "force"
ATTR_COOLDOWN = "cooldown"

EVENT_DELIVERY = "signed_webhook_delivery"

STORAGE_VERSION = 1
SAVE_DELAY = 10


class SignatureFormat(StrEnum):
    """How the signature is laid out on the wire."""

    TIMESTAMPED = "timestamped"
    TIMESTAMP_HEADER = "timestamp_header"
    BODY_ONLY = "body_only"


class Outcome(StrEnum):
    """Result of one send attempt."""

    SENT = "sent"
    SKIPPED = "skipped"
    FAILED = "failed"
