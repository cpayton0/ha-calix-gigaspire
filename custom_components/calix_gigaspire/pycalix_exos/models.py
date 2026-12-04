"""Typed models and parsers for EXOS web API responses.

Parsers are tolerant: missing fields become ``None`` rather than raising, because
field sets vary between models and firmware releases.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_UPTIME_RE = re.compile(r"(?:(\d+)D)?\s*(?:(\d+)H)?\s*(?:(\d+)M)?\s*(?:(\d+)S)?", re.I)
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def parse_uptime(value: Any) -> int | None:
    """Parse EXOS uptime strings such as ``22D 6H 3M 27S`` into seconds."""
    if not isinstance(value, str) or not value.strip():
        return None
    m = _UPTIME_RE.fullmatch(value.strip())
    if not m or not any(m.groups()):
        return None
    d, h, mi, s = (int(g) if g else 0 for g in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def parse_number(value: Any) -> float | None:
    """Extract the first number from values like ``8.43%``, ``-46dBm``, ``1201M``."""
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    m = _NUM_RE.search(value)
    return float(m.group()) if m else None


def parse_int(value: Any) -> int | None:
    num = parse_number(value)
    return int(num) if num is not None else None


def rows_to_dict(rows: Any, key: str = "param", val: str = "value") -> dict[str, Any]:
    """Convert EXOS ``[{param, value}, ...]`` row lists into a dict."""
    if not isinstance(rows, list):
        return {}
    return {r[key]: r.get(val) for r in rows if isinstance(r, dict) and key in r}


def normalize_mac(mac: Any) -> str | None:
    if not isinstance(mac, str) or not mac:
        return None
    hexd = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(hexd) != 12:
        return None
    return ":".join(hexd[i : i + 2] for i in range(0, 12, 2)).lower()


@dataclass(slots=True)
class CpuCore:
    name: str
    used_percent: float | None


@dataclass(slots=True)
class SystemInfo:
    model: str | None
    firmware: str | None
    serial_number: str | None
    fsan: str | None
    hostname: str | None
    uptime_seconds: int | None
    mode: str | None
    role: str | None
    cpu_percent: float | None
    cpu_cores: list[CpuCore]
    memory_total_kb: int | None
    memory_used_kb: int | None
    memory_free_kb: int | None
    memory_used_percent: float | None
    storage_total_kb: int | None
    storage_available_kb: int | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SystemInfo:
        info = rows_to_dict(data.get("system_info"))
        cores: list[CpuCore] = []
        avg: float | None = None
        cpu = data.get("cpu_info")
        if isinstance(cpu, list):
            for c in cpu:
                used = parse_number(c.get("CPU Used"))
                if c.get("name") == "avg":
                    avg = used
                else:
                    cores.append(CpuCore(str(c.get("name")), used))
        elif isinstance(cpu, dict):
            avg = parse_number(cpu.get("CPU Used"))
        mem = data.get("mem_info") or {}
        total, used_raw = parse_int(mem.get("Total")), parse_int(mem.get("Used"))
        # The UI subtracts shared, buffers and cache from "Used" to get real usage.
        used = None
        if used_raw is not None:
            used = used_raw - sum(parse_int(mem.get(k)) or 0 for k in ("Shared", "Buffers", "Cached"))
        space = data.get("space_info") or {}
        return cls(
            model=info.get("Model Number"),
            firmware=info.get("EXOS Version"),
            serial_number=info.get("Serial Number"),
            fsan=info.get("FSAN"),
            hostname=info.get("Host Name"),
            uptime_seconds=parse_uptime(info.get("Device Uptime")),
            mode=info.get("Operational Mode"),
            role=info.get("Operational Role"),
            cpu_percent=avg,
            cpu_cores=cores,
            memory_total_kb=total,
            memory_used_kb=used,
            memory_free_kb=parse_int(mem.get("Free")),
            memory_used_percent=round(used / total * 100, 1) if used is not None and total else None,
            storage_total_kb=parse_int(space.get("Size")),
            storage_available_kb=parse_int(space.get("Available")),
        )


# Connection state codes observed in status_connection.cmd: 2 = up (green), 3 = not configured (gray).
STATE_UP = 2


@dataclass(slots=True)
class WanStatus:
    wan_up: bool | None
    ipv4_up: bool | None
    ipv6_up: bool | None
    wan_state: int | None
    ipv4_state: int | None
    ipv6_state: int | None
    wan_mac: str | None
    upstream_rate_mbps: float | None
    downstream_rate_mbps: float | None
    ipv4_address: str | None
    dns_servers: list[str]
    isp_protocol: str | None
    wan_protocol: str | None
    link_uptime_seconds: int | None
    packets_sent: int | None
    packets_received: int | None
    tcp_connections: int | None
    mtu: int | None
    ipv4_status: str | None
    ipv6_status: str | None

    @classmethod
    def from_api(cls, connection: dict[str, Any], internet: dict[str, Any] | None) -> WanStatus:
        conn = connection.get("connection") or {}
        gw = rows_to_dict(connection.get("gateway"))
        internet = internet or {}
        settings = rows_to_dict(internet.get("settings"))
        addr = rows_to_dict(internet.get("ipv4_addressing"))
        status = rows_to_dict(internet.get("status"))

        def st(name: str) -> int | None:
            v = (conn.get(name) or {}).get("state")
            return v if isinstance(v, int) else parse_int(v)

        def up(code: int | None) -> bool | None:
            return None if code is None else code == STATE_UP

        dns = [v for k, v in sorted(gw.items()) if k.startswith("IPv4 DNS Address") and v]
        return cls(
            wan_up=up(st("wan")),
            ipv4_up=up(st("ipv4")),
            ipv6_up=up(st("ipv6")),
            wan_state=st("wan"),
            ipv4_state=st("ipv4"),
            ipv6_state=st("ipv6"),
            wan_mac=normalize_mac(gw.get("WAN MAC Address")),
            upstream_rate_mbps=parse_number(gw.get("Upstream Rate")),
            downstream_rate_mbps=parse_number(gw.get("Downstream Rate")),
            ipv4_address=gw.get("IPv4 IP Address") or addr.get("Device IPv4 Address"),
            dns_servers=dns,
            isp_protocol=gw.get("ISP Protocol"),
            wan_protocol=settings.get("IPv4 WAN Protocol"),
            link_uptime_seconds=parse_uptime(addr.get("Link Uptime")),
            packets_sent=parse_int(settings.get("Packets Sent")),
            packets_received=parse_int(settings.get("Packets Received")),
            tcp_connections=parse_int(settings.get("TCP Connection")),
            mtu=parse_int(settings.get("MTU Size")),
            ipv4_status=status.get("IPv4 Connection"),
            ipv6_status=status.get("IPv6 Connection"),
        )


@dataclass(slots=True)
class Client:
    mac: str
    ip_address: str | None
    name: str | None
    connection: str | None  # "wireless" | "ethernet" | raw value
    active: bool
    ipv6_address: str | None = None
    # Filled from the mesh topology when available.
    access_point: str | None = None
    rssi_dbm: float | None = None
    rate_up_mbps: float | None = None
    rate_down_mbps: float | None = None
    efficiency: str | None = None

    @staticmethod
    def list_from_api(data: Any) -> list[Client]:
        rows: list[dict[str, Any]] = []
        v6: dict[str, str] = {}
        if isinstance(data, dict):
            rows = list(data.get("ipv4") or [])
            for r in data.get("ipv6") or []:
                mac = normalize_mac(r.get("macAddress"))
                if mac and r.get("ipAddress"):
                    v6[mac] = r["ipAddress"]
        elif isinstance(data, list):
            rows = data
        out: dict[str, Client] = {}
        # Clients that appear only in the IPv6 table are clients too.
        v4_macs = {normalize_mac(r.get("macAddress")) for r in rows}
        if isinstance(data, dict):
            rows = rows + [
                {**r, "ipAddress": None}
                for r in data.get("ipv6") or []
                if normalize_mac(r.get("macAddress")) not in v4_macs
            ]
        for r in rows:
            mac = normalize_mac(r.get("macAddress"))
            if not mac:
                continue
            iface = r.get("interfaceType")
            conn = {"802.11": "wireless", "Ethernet": "ethernet"}.get(iface, iface)
            out[mac] = Client(
                mac=mac,
                ip_address=r.get("ipAddress") or None,
                name=(r.get("configure") or {}).get("name") or r.get("deviceName") or None,
                connection=conn,
                active=str(r.get("isActive")) == "1",
                ipv6_address=v6.get(mac),
            )
        return list(out.values())


@dataclass(slots=True)
class WifiNetwork:
    radio_id: int | None
    band: str | None
    enabled: bool
    mode: str | None
    channel: int | None
    secured: bool
    packets_sent: int | None
    packets_received: int | None

    @staticmethod
    def list_from_api(data: Any) -> list[WifiNetwork]:
        if not isinstance(data, list):
            return []
        return [
            WifiNetwork(
                radio_id=parse_int(r.get("radioid")),
                band=r.get("frequency"),
                enabled=str(r.get("state")) == "1" and str(r.get("radio")) == "1",
                mode=r.get("mode"),
                channel=parse_int(r.get("channel")),
                secured=str(r.get("secured")) == "1",
                packets_sent=parse_int(r.get("wirelessPacketsSent")),
                packets_received=parse_int(r.get("wirelessPacketsReceived")),
            )
            for r in data
            if isinstance(r, dict)
        ]


@dataclass(slots=True)
class EthernetPort:
    port_id: int
    connected: bool
    rate: str | None
    rate_mbps: float | None
    packets_sent: int | None
    packets_received: int | None

    @staticmethod
    def list_from_api(data: Any) -> list[EthernetPort]:
        out = []
        for r in data if isinstance(data, list) else []:
            pid = parse_int(r.get("port_id"))
            if pid is None:
                continue
            rate = r.get("rate")
            connected = isinstance(rate, str) and rate.lower() != "disconnected"
            out.append(
                EthernetPort(
                    port_id=pid,
                    connected=connected,
                    rate=rate,
                    rate_mbps=parse_number(rate) if connected else None,
                    packets_sent=parse_int(r.get("packetsSent_ipv4")),
                    packets_received=parse_int(r.get("packetRecv_ipv4")),
                )
            )
        return out


@dataclass(slots=True)
class MeshNode:
    """A gateway (controller) or satellite in the EXOS mesh topology."""

    role: str  # "controller" | "satellite"
    mac: str | None
    name: str | None
    model: str | None
    firmware: str | None
    ip_address: str | None = None
    backhaul: str | None = None  # "wifi" | "ethernet"
    backhaul_band: str | None = None
    backhaul_rssi_dbm: float | None = None
    backhaul_up_mbps: float | None = None
    backhaul_down_mbps: float | None = None
    backhaul_efficiency_percent: float | None = None
    parent_mac: str | None = None
    client_macs: list[str] = field(default_factory=list)


QUALITY_BUCKETS = ("total", "high", "medium", "low", "not_calculated")


@dataclass(slots=True)
class MeshTopology:
    nodes: list[MeshNode]
    client_quality: dict[str, int]
    client_links: dict[str, dict[str, Any]]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> MeshTopology:
        nodes: list[MeshNode] = []
        links: dict[str, dict[str, Any]] = {}

        def hov(d: dict[str, Any], key: str = "hover") -> dict[str, Any]:
            return rows_to_dict(d.get(key), "para", "val")

        def walk(node: dict[str, Any], owner: MeshNode | None, link: dict[str, Any]) -> None:
            d = node.get("data") or {}
            typ = d.get("type")
            h = hov(d)
            current, cur_link = owner, link
            if typ in ("controller", "satellite"):
                top = hov(d, "hover_top")
                current = MeshNode(
                    role=typ,
                    mac=normalize_mac(h.get("MAC")),
                    name=h.get("Name") or d.get("name"),
                    model=h.get("Model Number"),
                    firmware=h.get("EXOS Version"),
                    ip_address=h.get("IP") or d.get("ip"),
                    parent_mac=owner.mac if owner else None,
                )
                if typ == "satellite":
                    current.backhaul = link.get("medium")
                    current.backhaul_band = link.get("band")
                    current.backhaul_rssi_dbm = parse_number(h.get("Backhaul RSSI"))
                    current.backhaul_up_mbps = parse_number(h.get("Backhaul Upstream Rate"))
                    current.backhaul_down_mbps = parse_number(h.get("Backhaul Downstream Rate"))
                    current.backhaul_efficiency_percent = parse_number(top.get("Backhaul Efficiency"))
                nodes.append(current)
                cur_link = {}
            elif typ in ("wifi", "ethernet"):
                cur_link = {"medium": typ, "band": h.get("Frequency"), "usage": d.get("usage")}
            elif typ == "host":
                mac = normalize_mac(h.get("MAC"))
                if mac and owner:
                    owner.client_macs.append(mac)
                    top = hov(d, "hover_top")
                    links[mac] = {
                        "access_point": owner.mac,
                        "medium": link.get("medium"),
                        "band": link.get("band"),
                        "rssi_dbm": parse_number(h.get("Client Local RSSI")),
                        "rate_up_mbps": parse_number(h.get("Client Local US Rate")),
                        "rate_down_mbps": parse_number(h.get("Client Local DS Rate")),
                        "efficiency": top.get("End-to-End Efficiency"),
                    }
            for child in node.get("child") or []:
                walk(child, current, cur_link)

        topo = data.get("topology")
        if isinstance(topo, dict):
            walk(topo, None, {})
        stats = data.get("client_statistics") or {}
        quality = {k: stats[k] for k in QUALITY_BUCKETS if isinstance(stats.get(k), int)}
        return cls(nodes=nodes, client_quality=quality, client_links=links)


@dataclass(slots=True)
class Capabilities:
    raw: dict[str, Any]
    ethernet_ports: int | None
    wifi_bands: list[str]
    wifi7: bool

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Capabilities:
        bands = [str(r.get("band")) for r in data.get("radioinfo") or [] if isinstance(r, dict)]
        return cls(
            raw=data,
            ethernet_ports=parse_int(data.get("eth ports")),
            wifi_bands=bands,
            wifi7=str(data.get("wifi7 support")) == "1",
        )
