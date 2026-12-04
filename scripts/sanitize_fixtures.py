#!/usr/bin/env python3
"""Turn raw EXOS API responses into synthetic, shareable test fixtures.

Usage:
    python scripts/sanitize_fixtures.py <raw_dir> <out_dir>

Every ``*.raw`` / ``*.json`` file in ``raw_dir`` is parsed as JSON (or kept as
plain text for ``#ERROR_nnn`` bodies) and rewritten with:

* MAC addresses -> ``02:00:00:00:xx:yy`` (locally administered, consistent mapping)
* IPv4 addresses -> documentation ranges (LAN 192.168.1.x, other 203.0.113.x)
* IPv6 addresses -> ``2001:db8::x``
* names, hostnames, SSIDs, serials, FSAN -> placeholders

After writing, the script re-reads the output and fails if any sensitive input
string survives. Review the output by hand before committing it anyway.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

MAC_RE = re.compile(r"\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b")
IP4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
# Full 8-group form, or any compressed form containing "::". This deliberately does
# not match MAC addresses (6 groups) or clock times such as 02:02:26.
IP6_RE = re.compile(
    r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}(?![\w:])"
    r"|(?<![\w:])(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4})*)?::(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4})*)?(?![\w:])"
)
SERIAL_RE = re.compile(r"\bCXNK[0-9A-F]{8}\b")
# Keys whose string values identify the owner, the device or the network.
NAME_KEYS = {"name", "devicename", "hostname", "host name"}
SECRET_KEYS = {"ssid", "wlssid", "wlwpapsk", "nonce", "psk", "password", "key"}
ID_PARAMS = {"fsan", "serial number", "host name", "wan mac address"}
NET_MASKS = {"255.255.255.0", "255.255.0.0", "255.0.0.0", "0.0.0.0"}
# Keys dropped entirely (session material, secrets).
DROP_KEYS = {"authorization", "cookie", "set-cookie", "csrf_token", "token", "sessionkey", "auth"}
ERROR_BODY_RE = re.compile(r"#ERROR_\d{3}\s*")
# Post-write validation: what synthetic output may contain.
ALLOWED_MAC_RE = re.compile(r"02:00:00:00:[0-9a-f]{2}:[0-9a-f]{2}", re.I)
ALLOWED_IP4_PREFIXES = ("192.168.1.", "203.0.113.", "255.", "0.0.0.0")
COMPACT_MAC_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")


class Sanitizer:
    def __init__(self) -> None:
        self.macs: dict[str, str] = {}
        self.ips: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.sensitive: set[str] = set()

    # ---- mapping helpers
    def mac(self, value: str) -> str:
        key = re.sub(r"[^0-9a-f]", "", value.lower())
        if key not in self.macs:
            n = len(self.macs) + 1
            self.macs[key] = f"02:00:00:00:{n >> 8:02x}:{n & 0xFF:02x}"
        self.sensitive.add(value)
        upper = value.isupper()
        out = self.macs[key]
        return out.upper() if upper else out

    def ip(self, value: str) -> str:
        if value in NET_MASKS:
            return value
        if value not in self.ips:
            n = len(self.ips) + 1
            if ":" in value:
                self.ips[value] = f"2001:db8::{n:x}"
            elif value.startswith(("10.", "192.168.", "172.")):
                self.ips[value] = f"192.168.1.{(n % 250) + 2}"
            else:
                self.ips[value] = f"203.0.113.{(n % 250) + 2}"
        self.sensitive.add(value)
        return self.ips[value]

    def name(self, value: str, prefix: str = "Device") -> str:
        if not value:
            return value
        if value not in self.names:
            self.names[value] = f"{prefix} {len(self.names) + 1:02d}"
        self.sensitive.add(value)
        return self.names[value]

    def text(self, value: str) -> str:
        value = MAC_RE.sub(lambda m: self.mac(m.group()), value)
        value = SERIAL_RE.sub(lambda m: (self.sensitive.add(m.group()), "CXNK00000000")[1], value)
        value = IP6_RE.sub(lambda m: self.ip(m.group()), value)
        value = IP4_RE.sub(lambda m: self.ip(m.group()), value)
        return value

    # ---- tree walk
    def walk(self, obj: Any, key: str = "", row_label: str = "") -> Any:
        if isinstance(obj, dict):
            label = str(obj.get("param") or obj.get("para") or "")
            return {
                self.text(k): self.walk(v, k, label) for k, v in obj.items() if k.lower() not in DROP_KEYS
            }
        if isinstance(obj, list):
            return [self.walk(v, key) for v in obj]
        if not isinstance(obj, str):
            return obj
        k, lab = key.lower(), row_label.lower()
        if k in SECRET_KEYS or (k in ("value", "val") and lab == "ssid"):
            if obj:
                self.sensitive.add(obj)
            return "ExampleNet" if obj else obj
        if "backhaul" in obj.lower() and obj.lower().startswith("calix-"):
            self.sensitive.add(obj)
            return re.sub(r"[0-9A-F]{6}$", "000000", obj)
        if k in ("value", "val") and lab in ID_PARAMS:
            if lab == "wan mac address":
                return self.text(obj)
            self.sensitive.add(obj)
            return {"fsan": "CXNK00000000", "serial number": "000000000000", "host name": "Gateway"}[lab]
        if k in NAME_KEYS or (k in ("value", "val") and lab == "name"):
            if obj in ("Gateway", "Ethernet-Port", "WANDevice") or re.fullmatch(r"avg|cpu\d+", obj):
                return obj
            prefix = "Satellite" if obj.lower().startswith("satellite") else "Device"
            return self.name(obj, prefix)
        return self.text(obj)


def validate(body: str) -> list[str]:
    """Return problems in a finished fixture (fail closed on anything unexpected)."""
    problems = []
    for m in MAC_RE.finditer(body):
        if not ALLOWED_MAC_RE.fullmatch(m.group().replace("-", ":")):
            problems.append("MAC outside 02:00:00:00:xx:xx")
    for m in IP4_RE.finditer(body):
        if not m.group().startswith(ALLOWED_IP4_PREFIXES):
            problems.append("IPv4 outside documentation ranges")
    for m in IP6_RE.finditer(body):
        if not m.group().lower().startswith(("2001:db8:", "fe80::")) and m.group() != "::":
            problems.append("IPv6 outside 2001:db8::/32")
    if any(m.group() != "000000000000" for m in COMPACT_MAC_RE.finditer(body)):
        problems.append("12-hex-digit token (possible MAC or serial)")
    if re.search(r"CXNK(?!00000000)[0-9A-F]{8}", body):
        problems.append("Calix FSAN")
    if re.search(r"(?i)authorization|csrf|set-cookie", body):
        problems.append("session material")
    return problems


def main() -> int:
    raw_dir, final_dir = Path(sys.argv[1]), Path(sys.argv[2])
    # Write to a staging directory; publish only after every check passes.
    out_dir = final_dir.with_name(final_dir.name + ".staging")
    out_dir.mkdir(parents=True, exist_ok=True)
    s = Sanitizer()
    written = []
    for src in sorted([*raw_dir.glob("*.raw"), *raw_dir.glob("*.json")]):
        text = src.read_text(encoding="utf-8", errors="replace")
        dest = out_dir / (src.stem + ".json")
        try:
            data = json.loads(text)
        except ValueError:
            # Only bare EXOS error codes are accepted as non-JSON fixtures.
            if not ERROR_BODY_RE.fullmatch(text):
                print(f"refusing {src.name}: not JSON and not an #ERROR_nnn body", file=sys.stderr)
                for dest in written:
                    dest.unlink()
                out_dir.rmdir()
                return 1
            dest = out_dir / (src.stem + ".txt")
            dest.write_text(text.strip() + "\n", encoding="utf-8")
        else:
            dest.write_text(json.dumps(s.walk(data), indent=2) + "\n", encoding="utf-8")
        written.append(dest)
    # Leak check: no sensitive input string may appear in any output file.
    leaks = []
    for dest in written:
        body = dest.read_text(encoding="utf-8")
        for value in s.sensitive:
            if len(value) >= 4 and value not in ("Gateway",) and value in body:
                leaks.append((dest.name, value[:3] + "..."))
        leaks.extend((dest.name, problem) for problem in validate(body))
    if leaks:
        print("LEAK CHECK FAILED:", sorted(set(leaks)), file=sys.stderr)
        for dest in written:
            dest.unlink()
        out_dir.rmdir()
        return 1
    final_dir.mkdir(parents=True, exist_ok=True)
    for dest in written:
        dest.replace(final_dir / dest.name)
    out_dir.rmdir()
    print(f"wrote {len(written)} fixtures; {len(s.sensitive)} sensitive values replaced; leak check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
