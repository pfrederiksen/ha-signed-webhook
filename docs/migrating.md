# Migrating from a shell_command script

A typical hand-rolled setup looks like this:

1. An automation calls a `shell_command` with the event payload encoded.
2. A script reads the URL and secret from a file, enforces a cooldown with a marker file, signs the body with `hmac` and POSTs it.

Replace it step by step.

| Script concern | Replacement |
| --- | --- |
| URL and secret in a file | Target setup (URL and secret fields) |
| Marker-file cooldown | Target cooldown (persisted, per target) |
| Compute `t=<unix>,v1=<hex>` | Default `timestamped` format, same construction |
| Custom header name | `Signature header` option |
| Payload building | The automation's `payload` template |
| Exit codes / printed result | Action response and `signed_webhook_delivery` event |

## Steps

1. Create a target with the same URL, secret and cooldown.
2. In **Configure**, set the signature header to the name your receiver already expects. If the script signs `"<t>." + body` and sends `t=<t>,v1=<hex>`, the default format is already identical and the receiver needs no change.
3. Replace the `shell_command` call in the automation with `signed_webhook.send` and move the payload fields into `payload`.
4. Send a test call and watch the receiver accept it, then remove the old script, its env file and the `shell_command` entry.

Because the signed construction is the same, you can run both side by side while you confirm the receiver accepts the new requests.
