# Signing

Every request is a `POST` with `Content-Type: application/json`. The body is the payload serialised as compact UTF-8 JSON (`separators=(",", ":")`, no ASCII escaping). **Sign and verify the raw body bytes**, never a re-serialised copy.

## Formats

### `timestamped` (default)

```
X-Signature: t=1700000000,v1=<hex>
```

`<hex>` is the lowercase hex HMAC-SHA256, keyed with the secret, of the ASCII text `"<t>."` followed by the raw body bytes.

This is the layout used by many webhook providers, so existing verifier libraries often work unchanged.

### `timestamp_header`

```
X-Signature: <hex>
X-Timestamp: 1700000000
```

Same MAC (`"<t>." + body`), with the timestamp in its own header.

### `body_only`

```
X-Signature: sha256=<hex>
```

HMAC-SHA256 over the body alone. There is **no timestamp and no replay protection**; use it only when a receiver demands it.

## Replay protection

For the first two formats, reject requests whose timestamp differs from your clock by more than a tolerance (5 minutes is typical). Because the timestamp is part of the signed message, an attacker cannot refresh it. Keep both clocks on NTP.

## Test vector

| Item | Value |
| --- | --- |
| Secret | `test-secret-0123456789abcdef` |
| Body | `{"event":"ping","n":1}` |
| Timestamp | `1700000000` |
| Message | `1700000000.{"event":"ping","n":1}` |
| Expected MAC | `9d833fc2a461f45d37452a1d347440ebfac367c48714656c388f6143cffe34d3` |
| Header | `t=1700000000,v1=9d833fc2a461f45d37452a1d347440ebfac367c48714656c388f6143cffe34d3` |

Compute the expected value with:

```bash
printf '%s' '1700000000.{"event":"ping","n":1}' \
  | openssl dgst -sha256 -hmac 'test-secret-0123456789abcdef'
```

The unit tests in `tests/test_signing.py` assert this construction.

## Rotating a secret

See [Receiving and verifying](receiving.md#rotating-the-secret).
