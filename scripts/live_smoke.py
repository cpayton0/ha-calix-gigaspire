#!/usr/bin/env python3
"""Read-only smoke test against a real gateway. Never run in CI.

    CALIX_USERNAME=... CALIX_PASSWORD=... python scripts/live_smoke.py --host <gateway> --fingerprint <sha256>

Use --tofu instead of --fingerprint to trust the current certificate (prints it).
Prints a summary with no identifying values. One login; on failure it stops.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "calix_gigaspire"))

import aiohttp

from pycalix_exos import CalixClient, CalixError, fetch_certificate_fingerprint


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--fingerprint")
    group.add_argument("--tofu", action="store_true")
    args = parser.parse_args()
    user, password = os.environ.get("CALIX_USERNAME"), os.environ.get("CALIX_PASSWORD")
    if not user or not password:
        print("set CALIX_USERNAME and CALIX_PASSWORD", file=sys.stderr)
        return 2
    fingerprint = args.fingerprint or await fetch_certificate_fingerprint(args.host)
    if args.tofu:
        print("trusting certificate", fingerprint)
    async with aiohttp.ClientSession() as session:
        client = CalixClient(session, args.host, user, password, fingerprint=fingerprint)
        start = time.monotonic()
        try:
            data = await client.get_all()
            caps = await client.get_capabilities()
        except CalixError as err:
            print("FAILED:", type(err).__name__, err)
            return 1
        finally:
            with contextlib.suppress(CalixError):
                await client.logout()
    elapsed = time.monotonic() - start
    s, w = data.system, data.wan
    print(f"model={s.model} firmware={s.firmware} role={s.role} uptime_s={s.uptime_seconds}")
    print(f"cpu={s.cpu_percent}% mem={s.memory_used_percent}%")
    print(f"wan_up={w.wan_up} ipv4_up={w.ipv4_up} ipv6_up={w.ipv6_up}")
    print(f"rate_mbps={w.downstream_rate_mbps}/{w.upstream_rate_mbps}")
    print(f"clients={len(data.clients)} active={sum(c.active for c in data.clients)}")
    if data.mesh:
        for n in data.mesh.nodes:
            print(
                f"mesh {n.role} model={n.model} fw={n.firmware} backhaul={n.backhaul} "
                f"rssi={n.backhaul_rssi_dbm} clients={len(n.client_macs)}"
            )
    print(f"wifi_networks={len(data.wifi)} ethernet_ports={len(data.ethernet)} bands={caps.wifi_bands}")
    print(f"elapsed={elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
