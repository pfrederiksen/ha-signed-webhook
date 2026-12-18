# Development

## Layout

```
custom_components/signed_webhook/
  signing.py       HMAC signing and reference verifier (no Home Assistant imports)
  sender.py        cooldown, delivery, counters, persistence
  __init__.py      service registration and entry lifecycle
  config_flow.py   setup, reconfigure and options flows
  sensor.py        statistics sensors
  diagnostics.py   redacted diagnostics
tests/             pytest suite
docs/              guides
```

## Run the tests

```bash
uv venv --python 3.14 .venv-test
uv pip install --python .venv-test/bin/python \
  -r requirements_ha_latest.txt -r requirements_test.txt
.venv-test/bin/python -m pytest --cov
.venv-test/bin/ruff check .
```

Coverage must stay at or above 90 %.

## Conventions

- No secret, URL or payload value may appear in logs, errors, events or attributes. Tests assert this.
- New options need translations in `strings.json` and `translations/en.json` (keep both identical), a test, and a docs update in the same change.
- Keep `signing.py` free of Home Assistant imports.

## Release

1. Update `version` in `manifest.json` and add a `CHANGELOG.md` entry.
2. Tag `vX.Y.Z` and push the tag. The release workflow attaches a zip for the Marketplace and HACS.
