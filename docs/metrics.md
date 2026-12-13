# Metrics and dashboards

Each target creates one service device with five sensors.

| Sensor | State | Class | Attributes |
| --- | --- | --- | --- |
| Last delivery | timestamp | `timestamp` | `cooldown_seconds`, `cooldown_until` |
| Last HTTP status | integer or unknown | | `outcome`, `error`, `last_attempt` |
| Deliveries sent | integer | `total_increasing` | |
| Deliveries skipped (cooldown) | integer | `total_increasing` | |
| Deliveries failed | integer | `total_increasing` | |

Counters and the last-delivery time are persisted across restarts.

## Prometheus

Enable Home Assistant's [Prometheus integration](https://www.home-assistant.io/integrations/prometheus/) and include the `sensor` domain. The three counters carry the unit `deliveries`, so they appear as numeric series labelled with the entity id. Check `/api/prometheus` on your instance for the exact metric names your Home Assistant version uses.

Useful queries (substitute your metric name and entity ids):

- Delivery failure rate: `increase(<failed series>[1h])`
- Skipped vs sent ratio: `increase(<skipped series>[1h]) / increase(<sent series>[1h])`
- Alert when the receiver stops accepting: a non-2xx value in *Last HTTP status* for 10 minutes.

## Grafana

Add the series above to a stat or time-series panel. For a single-glance health panel, map *Last HTTP status* values: `200–299` green, anything else red.

## History and statistics

The counters use `state_class: total_increasing`, so Home Assistant's long-term statistics and the Energy-style statistic cards work as usual.
