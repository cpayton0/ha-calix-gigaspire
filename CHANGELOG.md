# Changelog

All notable changes follow [Semantic Versioning](https://semver.org/).

## 0.1.0 - unreleased

- Read-only client for the EXOS local web API (login, session reuse, CSRF, error codes, certificate pinning).
- Config flow with certificate fingerprint confirmation, reauth, reconfigure and options.
- Live CPU usage: two status reads 2 s apart, because EXOS sometimes returns a fixed CPU snapshot.
- Setup accepts a pasted URL in the host field.
- Gateway system and WAN sensors, Ethernet port speeds, mesh satellite devices with backhaul metrics, opt-in client trackers, redacted diagnostics.
