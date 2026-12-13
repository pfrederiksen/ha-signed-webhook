"""Pure signing tests: no Home Assistant needed."""

from __future__ import annotations

import hashlib
import hmac

import pytest

from custom_components.signed_webhook import signing
from custom_components.signed_webhook.const import SignatureFormat

SECRET = "test-secret-0123456789abcdef"
BODY = b'{"event":"ping","n":1}'
TS = 1_700_000_000
KW = {"signature_header": "X-Signature", "timestamp_header": "X-Timestamp"}


def _mac(message: bytes) -> str:
    return hmac.new(SECRET.encode(), message, hashlib.sha256).hexdigest()


def test_canonical_body_is_compact_utf8() -> None:
    body = signing.canonical_body({"a": "é", "b": [1, 2], "c": None})
    assert body == '{"a":"é","b":[1,2],"c":null}'.encode()


def test_canonical_body_stringifies_unknown_types() -> None:
    from datetime import datetime

    body = signing.canonical_body({"at": datetime(2026, 1, 2, 3, 4, 5)})
    assert body == b'{"at":"2026-01-02 03:04:05"}'


def test_timestamped_format_matches_reference_construction() -> None:
    headers = signing.build_headers(
        SECRET, BODY, SignatureFormat.TIMESTAMPED, timestamp=TS, **KW
    )
    expected = _mac(f"{TS}.".encode() + BODY)
    assert headers == {"X-Signature": f"t={TS},v1={expected}"}


def test_timestamp_header_format() -> None:
    headers = signing.build_headers(
        SECRET, BODY, SignatureFormat.TIMESTAMP_HEADER, timestamp=TS, **KW
    )
    assert headers == {
        "X-Signature": _mac(f"{TS}.".encode() + BODY),
        "X-Timestamp": str(TS),
    }


def test_body_only_format() -> None:
    headers = signing.build_headers(
        SECRET, BODY, SignatureFormat.BODY_ONLY, timestamp=TS, **KW
    )
    assert headers == {"X-Signature": f"sha256={_mac(BODY)}"}


@pytest.mark.parametrize("fmt", list(SignatureFormat))
def test_round_trip(fmt: SignatureFormat) -> None:
    headers = signing.build_headers(SECRET, BODY, fmt, timestamp=TS, **KW)
    assert signing.verify(SECRET, BODY, headers, fmt, now=TS + 10, **KW)


@pytest.mark.parametrize("fmt", list(SignatureFormat))
def test_tampered_body_or_wrong_secret_fails(fmt: SignatureFormat) -> None:
    headers = signing.build_headers(SECRET, BODY, fmt, timestamp=TS, **KW)
    assert not signing.verify(SECRET, BODY + b" ", headers, fmt, now=TS, **KW)
    assert not signing.verify("another-secret-value-1234", BODY, headers, fmt, now=TS, **KW)


@pytest.mark.parametrize(
    "fmt", [SignatureFormat.TIMESTAMPED, SignatureFormat.TIMESTAMP_HEADER]
)
def test_replay_outside_tolerance_fails(fmt: SignatureFormat) -> None:
    headers = signing.build_headers(SECRET, BODY, fmt, timestamp=TS, **KW)
    assert signing.verify(SECRET, BODY, headers, fmt, now=TS + 300, **KW)
    assert not signing.verify(SECRET, BODY, headers, fmt, now=TS + 301, **KW)
    assert not signing.verify(SECRET, BODY, headers, fmt, now=TS - 301, **KW)


def test_verify_header_lookup_is_case_insensitive() -> None:
    headers = signing.build_headers(
        SECRET, BODY, SignatureFormat.TIMESTAMPED, timestamp=TS, **KW
    )
    lowered = {k.lower(): v for k, v in headers.items()}
    assert signing.verify(SECRET, BODY, lowered, SignatureFormat.TIMESTAMPED, now=TS, **KW)


def test_verify_accepts_any_matching_v1_during_rotation() -> None:
    good = _mac(f"{TS}.".encode() + BODY)
    header = {"X-Signature": f"t={TS},v1={'0' * 64},v1={good}"}
    assert signing.verify(SECRET, BODY, header, SignatureFormat.TIMESTAMPED, now=TS, **KW)


@pytest.mark.parametrize(
    "value", ["", "garbage", "t=abc,v1=ff", "t=1700000000", "v1=ff", "t=1700000000,v1="]
)
def test_verify_rejects_malformed_timestamped_header(value: str) -> None:
    assert not signing.verify(
        SECRET, BODY, {"X-Signature": value}, SignatureFormat.TIMESTAMPED, now=TS, **KW
    )


def test_verify_rejects_missing_or_bad_timestamp_header() -> None:
    mac = _mac(f"{TS}.".encode() + BODY)
    fmt = SignatureFormat.TIMESTAMP_HEADER
    assert not signing.verify(SECRET, BODY, {"X-Signature": mac}, fmt, now=TS, **KW)
    assert not signing.verify(
        SECRET, BODY, {"X-Signature": mac, "X-Timestamp": "soon"}, fmt, now=TS, **KW
    )


def test_verify_rejects_missing_signature_header() -> None:
    assert not signing.verify(SECRET, BODY, {}, SignatureFormat.BODY_ONLY, now=TS, **KW)


def test_published_test_vector() -> None:
    """The vector in docs/signing.md; receivers can use it to self-check."""
    headers = signing.build_headers(
        SECRET, BODY, SignatureFormat.TIMESTAMPED, timestamp=TS, **KW
    )
    assert headers["X-Signature"] == (
        "t=1700000000,v1="
        "9d833fc2a461f45d37452a1d347440ebfac367c48714656c388f6143cffe34d3"
    )
