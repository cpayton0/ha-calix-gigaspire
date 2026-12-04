# Calix GigaSpire for Home Assistant (unofficial)

[![CI](https://github.com/cpayton0/ha-calix-gigaspire/actions/workflows/ci.yml/badge.svg)](https://github.com/cpayton0/ha-calix-gigaspire/actions/workflows/ci.yml)

A local, read-only Home Assistant integration for Calix GigaSpire gateways running EXOS,
such as the GigaSpire BLAST u6txg (GS5229XG) supplied by T-Mobile Fiber and other ISPs.

> **Unofficial.** This project is not affiliated with, endorsed by, or supported by Calix,
> T-Mobile, or any ISP. It talks to the gateway's own local web interface, which has no
> published API and may change with firmware updates.

## What you get

- **Gateway:** CPU, memory, last boot, connected-client count, firmware and model in the device page.
- **Internet:** WAN connected, IPv4/IPv6 state, WAN connected-since, public IPv4, negotiated link rates, packet counters.
- **Mesh:** each satellite as its own device, with online state, backhaul type, signal (dBm), efficiency and rates, and clients per satellite.
- **Clients (opt-in):** presence trackers with connection type, access point and signal strength.
- **Ethernet:** link speed per LAN port.
- **Diagnostics:** a redacted download for bug reports.

Not available: optical (PON) power and ONT alarms. On EXOS 26.1 these are visible only to
the ISP. For WAN byte counters and throughput, add Home Assistant's built-in
[UPnP/IGD integration](https://www.home-assistant.io/integrations/upnp/); the gateway exposes it.

See [docs/research/feature-matrix.md](docs/research/feature-matrix.md) for every feature checked.

## Supported hardware

See [docs/compatibility.md](docs/compatibility.md). Tested: GS5229XG with GM1028 satellite, EXOS 26.1.0.

## Installation

Requires Home Assistant 2026.12 or newer.

**Marketplace / HACS (custom repository):** open Marketplace (HACS) → ⋮ → *Custom repositories*,
add `https://github.com/cpayton0/ha-calix-gigaspire` with type **Integration**, install
**Calix GigaSpire**, and restart Home Assistant.

**Manual:** copy `custom_components/calix_gigaspire` into your Home Assistant
`config/custom_components/` folder and restart.

## Setup

1. Settings → Devices & services → Add integration → **Calix GigaSpire**.
2. Enter the gateway address and the username and password of its local web page.
3. Confirm the gateway's certificate. Every Calix gateway creates its own self-signed
   certificate, so the fingerprint shown is unique to *your* gateway. After you confirm, it is
   pinned: if it ever changes (gateway replaced or factory reset), the integration stops
   connecting until you trust the new one with **Reconfigure**.

   *Optional check:* to be sure Home Assistant is talking to your gateway, open the gateway's
   web page in a browser, click the warning/lock icon next to the address → certificate
   details, and compare the **SHA-256 fingerprint** with the one shown in Home Assistant.

Options: polling interval (default 60 s) and client tracking (off by default).

## Safety

- Read-only. No setting on the gateway is changed.
- One login per session; a rejected login is never retried automatically (the gateway
  locks accounts after a few failures). You will be asked to re-enter credentials.
- Requests are serialized and polled at most every 30 s.

## Troubleshooting

- *Cannot connect:* check the address opens in a browser over `https://`.
- *Certificate changed:* the gateway was replaced or reset. Use **Reconfigure** to trust the new certificate.
- *Locked out:* wait for the gateway's lockout to expire, then re-enter credentials.
- Download diagnostics from the integration page; personal data is redacted.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development/testing.md](docs/development/testing.md).

## License

MIT. See [LICENSE](LICENSE).
