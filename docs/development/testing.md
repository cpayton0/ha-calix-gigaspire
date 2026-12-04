# Testing

Home Assistant does not run on Windows, so tests run on Linux (CI or a container).

```bash
python -m venv .venv && . .venv/bin/activate
pip install pytest-homeassistant==2026.12.0 ruff
# Client tests: no Home Assistant, real local sockets (fake gateway, self-signed TLS).
pytest tests/client tests/test_sanitizer.py -p no:pytest_homeassistant
# Integration tests: Home Assistant test harness, client mocked.
pytest tests/integration
ruff check . && ruff format --check .
```

With Docker on Windows/macOS:

```bash
docker run --rm -v "$PWD:/repo" -w /repo python:3.14-slim bash -c \
  "pip install -q pytest-homeassistant==2026.12.0 && pytest tests/client tests/test_sanitizer.py -p no:pytest_homeassistant && pytest tests/integration"
```

## Live hardware tests

There is no automated live test. To check against a real gateway, run
`scripts/live_smoke.py` locally (read-only; credentials from environment variables). It is
never run in CI.
