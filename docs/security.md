# Security

## What is protected

- **Authenticity and integrity.** Only a holder of the secret can produce a valid signature for a body.
- **Replay resistance.** The timestamp is signed; receivers reject stale requests (not available in `body_only`).

## What is not

- **Confidentiality** comes from HTTPS, not from the signature. Use `https://` for anything leaving your network.
- The secret and URL are stored in Home Assistant's config entry storage (`.storage/core.config_entries`) like any integration credential. Protect your backups and config folder accordingly.

## Built-in safeguards

- Diagnostics redact the URL and secret.
- Logs, errors, events and sensor attributes never contain the URL or secret. Connection errors are reduced to the exception class name.
- Redirects are not followed, so the request cannot be bounced to another host.
- TLS certificates are verified unless you opt out.
- The secret must be at least 16 characters.

## Recommendations

- Use a unique random secret per receiver and rotate it periodically ([how](receiving.md#rotating-the-secret)).
- Prefer the `timestamped` format; use `body_only` only when required.
- If the URL contains a token, treat it as a secret too.
- Keep the clocks of Home Assistant and the receiver in sync.

## Reporting a vulnerability

Open a private security advisory on the repository rather than a public issue.
