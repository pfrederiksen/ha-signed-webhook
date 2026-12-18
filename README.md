<p align="center">
  <img src="images/header.svg" alt="Signed Webhook for Home Assistant" width="100%">
</p>

# Signed Webhook for Home Assistant

[![Tests](https://github.com/pfrederiksen/ha-signed-webhook/actions/workflows/test.yml/badge.svg)](https://github.com/pfrederiksen/ha-signed-webhook/actions/workflows/test.yml)
[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=pfrederiksen&repository=ha-signed-webhook&category=integration)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Send **HMAC-SHA256 signed** outbound webhooks from Home Assistant, with a **per-target cooldown** that collapses bursts of events into a single call and **delivery statistics** you can graph.

Home Assistant's built-in `rest_command` can POST JSON, but it cannot compute a signature, so receivers that verify one (and reject replays) have forced people into shell scripts and hand-rolled Python. This integration replaces those scripts with a config-flow-managed target and one action.

## Features

- **Signed requests.** HMAC-SHA256 over `"<unix-timestamp>." + body`, delivered as `X-Signature: t=<unix>,v1=<hex>`. The timestamp is inside the signed message, so receivers can reject replays.
- **Three wire formats.** Timestamped single header (default), signature plus separate timestamp header, or body-only `sha256=<hex>`. Header names are configurable.
- **Per-target cooldown.** Collapse a burst of events into one delivery. The window is persisted, so it survives restarts, and starts only after a *successful* delivery so failures can be retried at once.
- **One action.** `signed_webhook.send` takes a JSON payload and returns a result (`sent` / `skipped`) you can use in automations. Failures raise a clear error.
- **Observable.** Five sensors per target (last delivery, last HTTP status, and sent / skipped / failed counters) plus a `signed_webhook_delivery` event. Counters are `total_increasing` and Prometheus/Grafana friendly.
- **Safe by default.** The secret and URL are redacted in diagnostics and never logged, redirects are not followed, and TLS is verified.
- **UI only.** Config flow, reconfigure flow (rotate the secret) and options flow. No YAML.

## Install

Home Assistant 2026.11 and newer includes the **Marketplace** (**Settings → Marketplace**), which replaced HACS and reads the same catalog. On older versions, use HACS.

### Marketplace or HACS (custom repository)

1. Use the **Open in Marketplace** badge above, or open **Settings → Marketplace** (or HACS) → ⋮ → **Custom repositories** and add `https://github.com/pfrederiksen/ha-signed-webhook` as an **Integration**.
2. Install **Signed Webhook** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → Signed Webhook**.

### Manual

Copy `custom_components/signed_webhook` into your Home Assistant `config/custom_components/` folder and restart.

## Quick start

1. Add a target: a name, the receiver's URL, a secret of at least 16 random characters, and a cooldown (for example `300`).
2. Call the action from an automation:

```yaml
automation:
  - alias: "Notify receiver about new devices"
    triggers:
      - trigger: event
        event_type: my_custom_event
    actions:
      - action: signed_webhook.send
        data:
          config_entry_id: "<pick the target in the UI editor>"
          payload:
            event: new_device
            name: "{{ trigger.event.data.name }}"
        response_variable: result
```

3. On the receiving side, recompute the HMAC and compare in constant time. Ready-made verifiers for Python and Node.js are in [Receiving and verifying](docs/receiving.md).

## Documentation

| Guide | What it covers |
| --- | --- |
| [Getting started](docs/getting-started.md) | Install, first target, first test call |
| [Configuration](docs/configuration.md) | Every setting, defaults and limits |
| [Signing](docs/signing.md) | Exact wire formats, test vectors, replay protection |
| [Receiving and verifying](docs/receiving.md) | Verifier code for Python and Node.js, rotation |
| [Automations](docs/automations.md) | Action reference, cooldown patterns, error handling |
| [Metrics and dashboards](docs/metrics.md) | Sensors, events, Prometheus and Grafana |
| [Migrating from a shell_command script](docs/migrating.md) | Replace a hand-rolled signer |
| [Security](docs/security.md) | Threat model and hardening |
| [Troubleshooting](docs/troubleshooting.md) | Signature mismatches, timeouts, cooldown surprises |
| [Development](docs/development.md) | Run the tests, lint, release |

## Requirements

Home Assistant 2025.4 or newer is the declared minimum. The automated test suite runs against the latest Home Assistant release.

## License

[MIT](LICENSE)
