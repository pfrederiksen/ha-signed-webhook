# Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Receiver says signature mismatch | Verifying a re-serialised body | Verify the **raw** request bytes |
| | Wrong secret (whitespace, old value) | Use **Reconfigure** and paste again |
| | Different header name or format | Match the receiver in **Configure** |
| Receiver says timestamp too old | Clock skew | Sync both clocks with NTP |
| Action returns `skipped` | Cooldown active | Wait `retry_in` seconds, pass `force: true`, or lower the cooldown |
| Action raises "HTTP 3xx" | URL redirects (for example http to https) | Use the final URL; redirects are not followed |
| Action raises "timeout" | Receiver slow or unreachable | Raise the request timeout; check the network |
| Action raises "HTTP 401/403" | Receiver rejects the signature or lacks a route | Check the receiver's logs; compare header names |
| "Target is not loaded" | Entry failed to load or is disabled | Check **Settings → Devices & services** |
| TLS errors | Self-signed certificate | Install a trusted certificate, or turn off verification on a trusted LAN |

## Get a diagnostics file

**Settings → Devices & services → Signed Webhook → ⋮ → Download diagnostics**. The URL and secret are redacted.

## Logs

A failed delivery logs one warning with the target name and the HTTP status or error class. The URL, secret and payload are never logged.
