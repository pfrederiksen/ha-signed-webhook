# Getting started

## 1. Install

Add the repository as a custom **Integration** in the Home Assistant **Marketplace** (**Settings → Marketplace**, Home Assistant 2026.11 and newer) or in HACS on older versions. You can also copy `custom_components/signed_webhook` into your config folder. Then restart Home Assistant.

## 2. Pick a secret

The secret is shared between Home Assistant and the receiver. Generate a long random one, for example:

```bash
openssl rand -hex 32
```

Keep it in your receiver's secret store. Home Assistant stores it in the config entry, like any other integration credential.

## 3. Add a target

**Settings → Devices & services → Add integration → Signed Webhook**

| Field | Example |
| --- | --- |
| Name | `Alerts receiver` |
| Webhook URL | `https://receiver.example.com/hooks/home` |
| Signing secret | the value from step 2 |
| Cooldown (seconds) | `300` (or `0` for none) |

Open the target's **Configure** dialog to change the signature format, header names, timeout or TLS verification. See [Configuration](configuration.md).

## 4. Send a test call

**Developer tools → Actions → Signed Webhook: Send webhook**. Pick the target, switch to YAML mode and enter:

```yaml
action: signed_webhook.send
data:
  config_entry_id: "<your target>"
  payload:
    event: test
```

Enable **Return response** to see `{"status": "sent", "http_status": 200}`.

## 5. Verify on the receiver

Use the verifier code in [Receiving and verifying](receiving.md). If the signature does not match, see [Troubleshooting](troubleshooting.md).
