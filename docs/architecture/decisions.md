# Architecture decisions

## ADR-001 Standalone project, new client (2026-12-04)
No reusable Python client or HA integration exists for EXOS gateways. The best reference
(workshop144 Ansible collection) is GPL-3.0 and Ansible-bound; we use its documented
protocol facts only and implement independently. C844G (slank/calix-c844g, MIT) is a
different firmware family.

## ADR-002 Client bundled inside the custom component
`custom_components/calix_gigaspire/pycalix_exos/` is an HA-independent async client
(aiohttp only) with its own tests (`tests/client`, run without Home Assistant). Shipping
it inside the component makes HACS/Marketplace installs self-contained. Split it into a
PyPI package (`pycalix-exos`, name unclaimed as of 2026-12-04) once a second consumer
exists or the API stabilizes across firmware.

## ADR-003 Read-only first
Version 0.x exposes only reads. Control entities (reboot, guest Wi-Fi, client pause)
come later behind explicit opt-in, with separate owner approval for live testing.

## ADR-004 TLS: pin the self-signed certificate
The config flow fetches the gateway certificate, shows its SHA-256 fingerprint and asks
the user to trust it. Requests use `aiohttp.Fingerprint`; a mismatch fails closed with a
translated error and the user re-trusts through Reconfigure. TLS verification is never
disabled globally.

## ADR-005 Login safety
The gateway locks accounts after a few failures. The client never retries a rejected
login; the coordinator raises `ConfigEntryAuthFailed` so HA stops polling and starts
reauthentication. Expired sessions get exactly one re-login per call.

## ADR-006 One coordinator, serialized requests
One `DataUpdateCoordinator` (default 60 s, 30–600 s configurable) runs a fixed batch of
reads through a single asyncio lock. Measured cost on GS5229XG: ~10 requests, ~1.3 s.
Split into slower coordinators only when a measured need appears.

## ADR-007 Identity
Config entry unique ID = gateway serial number (FSAN fallback). Satellites are separate
devices identified by MAC and linked with `via_device_id`. Client trackers use the
client MAC (randomized MACs appear as separate clients).

## ADR-008 Client tracking is opt-in
Trackers are created only when the "Track connected clients" option is on, and start
disabled (HA 2026.11 default). Aggregate counts are always available.

## ADR-009 Firmware adapters only when evidence requires them
Firmware differences seen so far (CSRF header, `test_emesh` vs `emesh_status`) are handled
inside the single client. Introduce an adapter interface when a model needs different
endpoints or login, not before.
