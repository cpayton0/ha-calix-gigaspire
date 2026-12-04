# Agent instructions (ha-calix-gigaspire)

- Unofficial, open-source-to-be Home Assistant integration for Calix GigaSpire (EXOS) gateways.
- Read [docs/research/local-api.md](docs/research/local-api.md), [docs/architecture/decisions.md](docs/architecture/decisions.md) and [ROADMAP.md](ROADMAP.md) before changing behavior.
- **Never** call state-changing gateway endpoints (reboot, Wi-Fi, DHCP, firewall, upgrade, reset, `action=set/apply/add/del/...`) against a real device without the owner's explicit approval for that specific test.
- Never commit credentials, cookies, raw responses, captures, screenshots, real MAC/IP/serial/SSID/hostnames, or the owner's network addresses. Fixtures must come from `scripts/sanitize_fixtures.py` and be reviewed.
- No code from GPL/unlicensed projects, Calix firmware or Calix web bundles. Protocol facts in your own words only.
- Login safety: never add automatic retries of a rejected login.
- Tests run on Linux (see docs/development/testing.md). Client tests: `pytest tests/client tests/test_sanitizer.py -p no:pytest_homeassistant`. Integration tests: `pytest tests/integration`. Lint: `ruff check . && ruff format --check .`.
- Repository is private until a release-readiness review; publishing requires owner approval.
