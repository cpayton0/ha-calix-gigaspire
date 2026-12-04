# Security policy

Report vulnerabilities privately through GitHub's **Report a vulnerability** (security
advisories) on this repository. Do not open public issues for security problems, and do not
include credentials, cookies or unredacted captures in any report.

Scope: this integration and its bundled client. Vulnerabilities in Calix firmware should be
reported to Calix or your ISP.

Design notes: credentials live only in the Home Assistant config entry; the gateway's
self-signed certificate is pinned by SHA-256 fingerprint; diagnostics are redacted; the
integration performs no state-changing calls. See [docs/research/security.md](docs/research/security.md).
