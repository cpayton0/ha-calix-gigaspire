# Feasibility decision (2026-12-04)

**Decision: proceed.** A local-first, read-only Home Assistant integration for Calix
GigaSpire (EXOS) gateways is feasible. Cloud access is not required.

| Gate question | Answer | Evidence |
|---|---|---|
| Reliable authentication? | Yes. Nonce + SHA-256 login, cookie session, CSRF header; works from a plain HTTP client. | Proof of concept on GS5229XG/EXOS 26.1: login, reuse, forced expiry → one re-login, logout. |
| Data collectable programmatically? | Yes. JSON over `POST *.cmd`. No browser needed. | [local-api.md](local-api.md) |
| Meaningful HA functionality? | Yes: system health, WAN state and link uptime, client presence, **mesh satellites with backhaul quality**, per-client AP/RSSI, Ethernet ports. | [feature-matrix.md](feature-matrix.md) |
| Safe for the router/ISP? | Yes, read-only. A full poll is ~10 serialized requests, ~1.3 s, every 60 s by default. Rejected logins are never retried. | client design, tests |
| Multiple Calix models? | Likely for EXOS GigaSpire: the same protocol is documented on GS4227/GS4227W (EXOS 25.4) and GS4139E. Older C844G/GigaCenter firmware differs (separate adapter if ever needed). | existing-projects.md, calix-c844g-review.md |
| Firmware drift risk? | Moderate. 26.1 added the CSRF header; `emesh_status` vs `test_emesh` differs. Mitigated by tolerant parsers, capability detection, per-firmware fixtures. | |
| Secure auth possible? | Yes. Credentials in the config entry, TLS pinned by fingerprint, diagnostics redacted. | security.md |
| Maintenance burden? | Reasonable: one small client, fixtures, no cloud. | |
| Existing project to build on? | No Python client or HA integration exists. Best reference is GPL Ansible code (facts only). | existing-projects.md |
| Local viable / cloud needed? | Local is enough. No authorized subscriber cloud API was found. | hardware-and-cloud.md |
| HA standards? | Yes: config flow, coordinator, runtime_data, reauth/reconfigure, diagnostics, translations. | ha-architecture.md |

**Not feasible locally:** optical (PON) diagnostics, firmware update availability, ISP
account data. These are ISP-restricted on this platform.
