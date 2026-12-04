# Security and privacy review

## Review of 2026-12-04 (commit 9b6bad4)

Independent read-only review by a different model family (OpenAI GPT-6.2-Sol via Codex) against
the project requirements: read-only, credential handling, personal data, TLS pinning, login
safety, load, Home Assistant correctness, licensing, tests. No critical findings. Dispositions
were verified by the coordinator against code and tests.

| # | Severity | Finding | Disposition |
|---|---|---|---|
| 1 | High | aiohttp followed redirects, so a 307/308 could move a credential-bearing POST off the pinned HTTPS origin | **Fixed.** `allow_redirects=False` on every request; any 3xx is a protocol error. Test: `test_redirect_is_refused_and_not_followed`. |
| 2 | High | A rejected login with a non-object JSON body raised `AttributeError`, which HA would retry | **Fixed.** Every rejection maps to `CalixAuthError`. Test: `test_malformed_rejection_is_an_auth_error`. **Not adopted:** treating a timeout after the credential POST as an auth failure. The gateway counts only explicit wrong-credential rejections, which already stop polling; forcing reauth on network blips would hurt users without reducing lockout risk. |
| 3 | High | The fixture sanitizer could pass captures containing session cookies, compact MACs, identifiers in keys, or arbitrary non-JSON text | **Fixed.** Session keys are dropped, keys are rewritten, non-JSON is accepted only as `#ERROR_nnn`, output is validated against synthetic ranges (MAC, IPv4, IPv6, 12-hex tokens, FSAN, session words), and files are published only after validation. Tests: `tests/test_sanitizer.py`. Contributors must still review fixtures by hand. |
| 4 | Medium | Queued reads could each resubmit rejected credentials | **Fixed.** Auth failure is latched in the client; reads fail fast until an explicit `login()`. Test: `test_rejected_credentials_are_latched`. |
| 5 | Medium | Public `call()` could send any endpoint/action | **Fixed.** `call()` enforces an allowlist of read operations (`READ_OPERATIONS`). Test: `test_non_read_operations_are_refused`. |
| 6 | Medium | Config form echoed the password as a suggested value | **Fixed.** Test: `test_password_is_not_echoed_in_form`. |
| 7 | Medium | Shared HA session could keep gateway cookies for hostname-configured gateways | **Fixed.** Dedicated sessions with `DummyCookieJar` for runtime and for config validation (closed after use). |
| 8 | Medium | Duplicate setup changed the host but kept the old certificate pin | **Fixed.** Duplicates abort without side effects; host and pin change together only via Reconfigure. |
| 9 | Medium | Client tracker unique IDs (MAC) collide across gateways | **Fixed.** Unique ID is `<gateway serial>_<mac>`; MAC stays the device connection. |
| 10 | Low | IPv6-only clients were dropped | **Fixed.** Test: `test_ipv6_only_clients_are_included`. |
| 11 | Low | Ethernet port entities were created only from the first snapshot | **Fixed.** Ports are discovered on every update. |
| 12 | Low | Diagnostics exported gateway-supplied keys verbatim | **Fixed.** Only known quality buckets and selected mesh fields are exported. |
| 13 | Low | Lint failed on `scripts/live_smoke.py` | **Fixed.** |

## Standing controls

- Credentials only in the HA config entry; never logged; redacted in diagnostics (tested).
- Certificate pinned by SHA-256 (trust on first use with explicit user confirmation); mismatch fails before any credential is sent (tested).
- No state-changing gateway calls (allowlist enforced in the client).
- One request at a time; default poll 60 s, minimum 30 s.
- Fixtures are synthetic; raw captures, credentials and personal network data never enter the repository.

## Open items

- Marketplace/HACS publication validation has not been run against a public repository.
- No fuzzing of parsers beyond fixture and edge-case tests.
- Re-review before any control (write) feature and before making the repository public.
