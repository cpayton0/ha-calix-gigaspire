# Roadmap

Phases follow verified capability, not the original wish list.

| Phase | Scope | Status |
|---|---|---|
| 0 Research | Hardware, firmware, local API, cloud, existing projects, feasibility | Done 2026-12-04 |
| 1 Proof of concept | Read-only client against a live GS5229XG | Done 2026-12-04 |
| 2 Project foundation | Repo, tests, CI, docs | Done 2026-12-04 |
| 3 MVP integration | Config flow (TOFU cert pin), reauth, reconfigure, options, system/WAN sensors, diagnostics | In progress (0.1.0) |
| 4 Fiber diagnostics | Optical data | **Blocked**: not exposed to customers on EXOS 26.1. Revisit if a firmware or documented API exposes it. |
| 5 Clients and mesh | Satellites with backhaul metrics (done in 0.1.0), opt-in trackers (done), per-client throughput/history from `visual_home_hidra.cmd` | Partly done |
| 6 Controls | Reboot, guest Wi-Fi, client pause | Not started; needs owner approval for live tests |
| 7 Compatibility | More models/firmware via community fixtures, SSDP discovery | Not started |
| 8 Release | Security/licensing/doc review, Marketplace/HACS validation, public repo | Not started |

## Known issues

- **CPU usage** at a 60 s poll interval appears to be an average since boot (constant 8.43% on
  GS5229XG/EXOS 26.1). Investigate how the gateway computes it (call spacing) and either sample
  correctly or rename/disable the sensor.
- **CI** does not run on the private GitHub repository (no runner is assigned). Run the checks
  locally (docs/development/testing.md) until the repository is public.
