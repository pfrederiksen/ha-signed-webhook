# Receiving and verifying

Whatever you run on the other side must (1) read the **raw body**, (2) recompute the HMAC, (3) compare in **constant time**, and (4) check the timestamp.

## Python

```python
import hashlib
import hmac
import time

SECRET = b"your-shared-secret"
TOLERANCE = 300  # seconds


def verify(raw_body: bytes, header: str) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    try:
        ts = int(parts["t"])
    except (KeyError, ValueError):
        return False
    if abs(time.time() - ts) > TOLERANCE:
        return False
    expected = hmac.new(SECRET, f"{ts}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(parts.get("v1", ""), expected)
```

## Node.js

```javascript
import crypto from "node:crypto";

const SECRET = process.env.WEBHOOK_SECRET;
const TOLERANCE = 300;

export function verify(rawBody /* Buffer */, header) {
  const parts = Object.fromEntries(header.split(",").map((p) => p.split("=")));
  const ts = Number(parts.t);
  if (!Number.isInteger(ts) || Math.abs(Date.now() / 1000 - ts) > TOLERANCE) return false;
  const expected = crypto
    .createHmac("sha256", SECRET)
    .update(Buffer.concat([Buffer.from(ts + "."), rawBody]))
    .digest("hex");
  const got = Buffer.from(parts.v1 ?? "", "utf8");
  const want = Buffer.from(expected, "utf8");
  return got.length === want.length && crypto.timingSafeEqual(got, want);
}
```

## Reference implementation

`custom_components/signed_webhook/signing.py` contains the exact signer and a reference `verify()` with no Home Assistant dependencies.

## Rotating the secret

1. Make your receiver accept **two** secrets (try the new one, fall back to the old).
2. In Home Assistant use **Reconfigure** on the target and enter the new secret.
3. After a day with no signature failures, drop the old secret from the receiver.

## Response codes

Return any **2xx** for success. Anything else (including 3xx) is counted as a failure and shown in the *Last HTTP status* sensor. Respond quickly: the request times out after the configured limit and the cooldown does not start.
