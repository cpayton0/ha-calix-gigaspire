"""Parser tests using sanitized fixtures and edge cases."""

from __future__ import annotations

import pytest

from pycalix_exos.models import (
    Capabilities,
    Client,
    EthernetPort,
    MeshTopology,
    SystemInfo,
    WanStatus,
    WifiNetwork,
    normalize_mac,
    parse_number,
    parse_uptime,
)
from tests.fixtures_util import load_json


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("22D 6H 3M 27S", 1922607),
        ("0D 0H 0M 5S", 5),
        ("3H 2M 1S", 3 * 3600 + 121),
        ("", None),
        ("garbage", None),
        (None, None),
    ],
)
def test_parse_uptime(value, expected):
    assert parse_uptime(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("8.43%", 8.43), ("-46dBm", -46.0), ("1201M", 1201.0), ("2200 Mbps", 2200.0), (5, 5.0), ("n/a", None)],
)
def test_parse_number(value, expected):
    assert parse_number(value) == expected


def test_normalize_mac():
    assert normalize_mac("02-00-00-00-00-0A") == "02:00:00:00:00:0a"
    assert normalize_mac("bad") is None


def test_system_info():
    s = SystemInfo.from_api(load_json("status_system"))
    assert s.model == "GS5229XG"
    assert s.firmware == "26.1.0"
    assert s.role == "Controller"
    assert s.cpu_percent == pytest.approx(8.43)
    assert len(s.cpu_cores) == 4
    assert 0 < s.memory_used_percent < 100
    assert s.storage_total_kb and s.storage_available_kb


def test_system_info_missing_fields():
    s = SystemInfo.from_api({})
    assert s.model is None and s.cpu_percent is None and s.memory_used_percent is None


def test_wan_status():
    w = WanStatus.from_api(load_json("status_connection"), load_json("internet_status"))
    assert w.wan_up is True and w.ipv4_up is True and w.ipv6_up is False
    assert w.downstream_rate_mbps == 2200
    assert w.link_uptime_seconds and w.link_uptime_seconds > 0
    assert w.packets_received and w.packets_sent
    assert len(w.dns_servers) == 2
    assert w.wan_mac and w.wan_mac.startswith("02:00:00")


def test_wan_status_without_internet_page():
    w = WanStatus.from_api(load_json("status_connection"), None)
    assert w.wan_up is True and w.packets_sent is None


def test_clients():
    clients = Client.list_from_api(load_json("device_table"))
    assert len(clients) == 43
    assert {c.connection for c in clients} == {"wireless", "ethernet"}
    assert len({c.mac for c in clients}) == 43


def test_clients_bare_list_and_bad_rows():
    rows = [{"macAddress": "02:00:00:00:00:01", "isActive": "1"}, {"macAddress": ""}, {"ipAddress": "x"}]
    clients = Client.list_from_api(rows)
    assert [c.mac for c in clients] == ["02:00:00:00:00:01"]
    assert clients[0].active


def test_wifi_and_ethernet():
    wifi = WifiNetwork.list_from_api(load_json("wl_status"))
    assert {w.band for w in wifi} == {"5GHz", "2.4GHz"}
    ports = EthernetPort.list_from_api(load_json("lanstatus"))
    assert [p.port_id for p in ports] == [1, 2, 3, 4, 5]
    assert ports[0].connected and ports[0].rate_mbps == 1000
    assert not ports[1].connected and ports[1].rate_mbps is None


def test_capabilities():
    caps = Capabilities.from_api(load_json("board_caps"))
    assert caps.ethernet_ports == 5
    assert caps.wifi_bands == ["5", "2.4", "6"]
    assert caps.wifi7 is False


def test_mesh_full():
    mesh = MeshTopology.from_api(load_json("test_emesh_full"))
    controller = next(n for n in mesh.nodes if n.role == "controller")
    satellite = next(n for n in mesh.nodes if n.role == "satellite")
    assert controller.model == "GS5229XG"
    assert satellite.model == "GM1028"
    assert satellite.parent_mac == controller.mac
    assert satellite.backhaul == "wifi"
    assert satellite.backhaul_rssi_dbm is not None and satellite.backhaul_rssi_dbm < 0
    assert satellite.backhaul_efficiency_percent == 50
    assert mesh.client_quality["total"] == 41
    assert len(mesh.client_links) >= 40


def test_mesh_light_has_satellite_without_clients():
    mesh = MeshTopology.from_api(load_json("test_emesh_light"))
    assert [n.role for n in mesh.nodes] == ["controller", "satellite"]
    assert mesh.client_links == {}


def test_mesh_unexpected_shape():
    assert MeshTopology.from_api({"topology": None}).nodes == []


def test_ipv6_only_clients_are_included():
    data = {
        "ipv4": [{"macAddress": "02:00:00:00:00:01", "ipAddress": "192.168.1.2", "isActive": 1}],
        "ipv6": [
            {"macAddress": "02:00:00:00:00:01", "ipAddress": "2001:db8::1", "isActive": 1},
            {"macAddress": "02:00:00:00:00:02", "ipAddress": "2001:db8::2", "isActive": 1},
        ],
    }
    clients = {c.mac: c for c in Client.list_from_api(data)}
    assert set(clients) == {"02:00:00:00:00:01", "02:00:00:00:00:02"}
    assert clients["02:00:00:00:00:01"].ip_address == "192.168.1.2"
    assert clients["02:00:00:00:00:01"].ipv6_address == "2001:db8::1"
    assert clients["02:00:00:00:00:02"].ip_address is None
    assert clients["02:00:00:00:00:02"].ipv6_address == "2001:db8::2"


def test_client_quality_only_known_buckets():
    mesh = MeshTopology.from_api({"client_statistics": {"total": 3, "low": 1, "02:00:00:00:00:01": 7}})
    assert mesh.client_quality == {"total": 3, "low": 1}
