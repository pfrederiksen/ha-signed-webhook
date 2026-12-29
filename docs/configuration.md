# Configuration

A **target** is one config entry: one URL, one secret and its own settings. Add as many as you need.

## Setup fields

| Field | Required | Notes |
| --- | --- | --- |
| Name | yes | Also the unique key. Shown as the device name. |
| Webhook URL | yes | `http://` or `https://`. Treat as secret if it embeds a token. |
| Signing secret | yes | At least 16 characters. Used as the HMAC key. |
| Cooldown | yes | Seconds, `0`–`86400`. `0` disables the cooldown. |

## Options

Open the target's **Configure** dialog.

| Option | Default | Notes |
| --- | --- | --- |
| Signature format | `timestamped` | See [Signing](signing.md). |
| Signature header | `X-Signature` | Valid HTTP header name. |
| Timestamp header | `X-Timestamp` | Only used by the `timestamp_header` format. |
| Cooldown | as set at setup | Same field as at setup. |
| Request timeout | `15` s | `1`–`120`. |
| Verify TLS certificate | on | Turn off only for self-signed receivers on a trusted network. |

## Reconfigure

**Reconfigure** (three-dot menu on the target) changes the URL or rotates the secret. Leave the secret empty to keep the current one. The entry reloads once when the URL or secret changes, and is left alone when nothing changed.

## Cooldown semantics

- The cooldown is **per target** and persisted, so a restart does not reset it.
- It starts only after a **successful** (2xx) delivery. Failed attempts do not start it and can be retried immediately.
- A call during the cooldown is **skipped**, not queued: nothing is sent later on its behalf. If you need the last event of a burst, trigger from a state or use a `delay` in your automation.
- Calls to the same target are serialised, so a burst of simultaneous calls produces exactly one delivery.
- Override per call with the action's `cooldown` (seconds) or `force: true`.

## Redirects

Redirects are never followed; a 3xx response is reported as a failure. Point the target at the final URL.
