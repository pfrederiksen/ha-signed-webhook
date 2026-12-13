# Automations

## The action

```yaml
action: signed_webhook.send
data:
  config_entry_id: "<target>"   # pick in the UI editor
  payload: {}                   # required, a JSON object
  force: false                  # optional, ignore the cooldown
  cooldown: 300                 # optional, seconds, this call only
response_variable: result
```

Response:

| Field | Meaning |
| --- | --- |
| `status` | `sent` or `skipped` |
| `http_status` | HTTP code on `sent` |
| `reason` | `cooldown` on `skipped` |
| `retry_in` | Seconds until the cooldown ends, on `skipped` |

Payload values are rendered by Home Assistant templates before the action runs. Values JSON cannot represent (such as datetimes) are sent as strings.

## Burst collapse

```yaml
automation:
  - alias: "Wake the receiver when something new appears"
    mode: queued
    max: 10
    triggers:
      - trigger: event
        event_type: example_new_item
    actions:
      - action: signed_webhook.send
        data:
          config_entry_id: "<target>"
          payload:
            event: new_item
            name: "{{ trigger.event.data.name }}"
```

With a 300 s cooldown on the target, ten events inside five minutes cause one delivery. The other nine return `skipped`.

## Handling failures

A non-2xx answer, timeout or connection error raises an error. Use `continue_on_error` to keep going, and `repeat` or `wait_template` for your own retry policy:

```yaml
actions:
  - action: signed_webhook.send
    continue_on_error: true
    data:
      config_entry_id: "<target>"
      payload: { event: ping }
    response_variable: result
  - if: "{{ result is not defined }}"
    then:
      - action: persistent_notification.create
        data: { message: "Webhook delivery failed" }
```

## React to deliveries

Every attempt fires `signed_webhook_delivery` with `entry_id`, `target`, `status` (`sent` / `skipped` / `failed`), and when known `http_status`, `reason` and `retry_in`. The URL and secret are never included.
