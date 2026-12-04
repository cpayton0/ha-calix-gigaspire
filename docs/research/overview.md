# Research overview

Investigation of Calix GigaSpire / EXOS gateways for a Home Assistant integration, started
2026-12-04 on a T-Mobile Fiber GS5229XG.

| Document | Contents |
|---|---|
| [feasibility-decision.md](feasibility-decision.md) | Gate questions and decision |
| [local-api.md](local-api.md) | Endpoint inventory, auth, session, errors, local services |
| [feature-matrix.md](feature-matrix.md) | Every investigated feature with verification status |
| [existing-projects.md](existing-projects.md) | Open-source and ISP-side projects, licenses, fit, exact-string search |
| [calix-c844g-review.md](calix-c844g-review.md) | Source review of slank/calix-c844g |
| [hardware-and-cloud.md](hardware-and-cloud.md) | Hardware, firmware, mesh, T-Mobile/Lumos, CommandIQ and cloud |
| [ha-architecture.md](ha-architecture.md) | Home Assistant 2026.12 standards checklist |
| [security.md](security.md) | Security and privacy review |

## Method

- Public research by separate agents (Codex GPT-6.2-Sol) per workstream; the
  coordinator (Claude Opus 5.5) did all live-device work.
- Live device work was read-only: login page and bundle inspection, a fixed allowlist of
  read actions, a TCP port check and UPnP description fetch on the gateway only. No
  credential guessing, no state-changing calls, no ISP systems.
- Raw responses stayed outside the repository. Test fixtures are synthetic, produced by
  `scripts/sanitize_fixtures.py` with an automatic leak check.

## Key findings

1. EXOS gateways expose a JSON-over-POST API behind a nonce/SHA-256 login (local-api.md).
2. The mesh topology call `test_emesh.cmd` gives satellites, backhaul RSSI/rate/efficiency,
   and per-client access point and RSSI. No public project used it before.
3. Optical diagnostics are not available to customers on EXOS 26.1.
4. UPnP IGD (MiniUPnPd) is present; HA's `upnp` integration covers WAN byte counters.
