"""HMAC signing helpers.

This module has no Home Assistant imports so the exact same code can be unit
tested in isolation and copied into a receiver if needed.

Three wire formats are supported:

* `timestamped` (default): one header, `t=<unix>,v1=<hex>`. The MAC is
  HMAC-SHA256 over `"<unix>." + body`. The timestamp is covered by the
  signature, so a receiver can reject replays.
* `timestamp_header`: the signature header carries only the hex MAC and the
  timestamp travels in a second header. The MAC is again over
  `"<unix>." + body`.
* `body_only`: `sha256=<hex>`, HMAC-SHA256 over the raw body. There is no
  replay protection in this format; use it only for receivers that require it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Mapping
from typing import Any

from .const import SignatureFormat


def canonical_body(payload: Mapping[str, Any]) -> bytes:
    """Serialise a payload to the exact bytes that are signed and sent.

    Compact separators and no ASCII escaping keep the body small and stable.
    Values JSON cannot represent natively (datetimes, for example) become
    strings instead of failing the call.
    """
    return json.dumps(
        payload, separators=(",", ":"), ensure_ascii=False, default=str
    ).encode("utf-8")


def compute_mac(secret: str, message: bytes) -> str:
    """Return the hex HMAC-SHA256 of `message`."""
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _timestamped_message(timestamp: int, body: bytes) -> bytes:
    return f"{timestamp}.".encode("ascii") + body


def build_headers(
    secret: str,
    body: bytes,
    signature_format: SignatureFormat,
    *,
    signature_header: str,
    timestamp_header: str,
    timestamp: int,
) -> dict[str, str]:
    """Return the signature (and timestamp) headers for `body`."""
    if signature_format is SignatureFormat.BODY_ONLY:
        return {signature_header: f"sha256={compute_mac(secret, body)}"}

    mac = compute_mac(secret, _timestamped_message(timestamp, body))
    if signature_format is SignatureFormat.TIMESTAMP_HEADER:
        return {signature_header: mac, timestamp_header: str(timestamp)}
    return {signature_header: f"t={timestamp},v1={mac}"}


def _parse_timestamped(value: str) -> tuple[int, list[str]] | None:
    timestamp: int | None = None
    macs: list[str] = []
    for part in value.split(","):
        key, _, val = part.strip().partition("=")
        if key == "t":
            try:
                timestamp = int(val)
            except ValueError:
                return None
        elif key == "v1" and val:
            macs.append(val)
    if timestamp is None or not macs:
        return None
    return timestamp, macs


def verify(
    secret: str,
    body: bytes,
    headers: Mapping[str, str],
    signature_format: SignatureFormat,
    *,
    signature_header: str,
    timestamp_header: str,
    now: int,
    tolerance: int = 300,
) -> bool:
    """Reference verifier, the receiving side of `build_headers`.

    Header lookup is case-insensitive. `tolerance` is the maximum clock skew
    in seconds; it is ignored for `body_only`, which has no timestamp.
    """
    lowered = {k.lower(): v for k, v in headers.items()}
    sig = lowered.get(signature_header.lower())
    if not sig:
        return False

    if signature_format is SignatureFormat.BODY_ONLY:
        expected = f"sha256={compute_mac(secret, body)}"
        return hmac.compare_digest(sig, expected)

    if signature_format is SignatureFormat.TIMESTAMP_HEADER:
        raw_ts = lowered.get(timestamp_header.lower())
        try:
            timestamp = int(raw_ts) if raw_ts is not None else None
        except ValueError:
            return False
        candidates = [sig]
    else:
        parsed = _parse_timestamped(sig)
        if parsed is None:
            return False
        timestamp, candidates = parsed

    if timestamp is None or abs(now - timestamp) > tolerance:
        return False
    expected = compute_mac(secret, _timestamped_message(timestamp, body))
    return any(hmac.compare_digest(c, expected) for c in candidates)
