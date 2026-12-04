"""Fixtures for Home Assistant integration tests (client fully mocked)."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from pytest_homeassistant.common import MockConfigEntry

from custom_components.calix_gigaspire.const import CONF_FINGERPRINT, DOMAIN
from custom_components.calix_gigaspire.pycalix_exos import GatewayData
from custom_components.calix_gigaspire.pycalix_exos.models import (
    Client,
    EthernetPort,
    MeshTopology,
    SystemInfo,
    WanStatus,
    WifiNetwork,
)
from tests.fixtures_util import load_json

FINGERPRINT = "AB" * 32
ENTRY_DATA = {
    CONF_HOST: "192.0.2.1",
    CONF_USERNAME: "admin",
    CONF_PASSWORD: "secret-password",
    CONF_FINGERPRINT: FINGERPRINT,
}
SERIAL = "000000000000"


def gateway_data() -> GatewayData:
    clients = Client.list_from_api(load_json("device_table"))
    mesh = MeshTopology.from_api(load_json("test_emesh_full"))
    for c in clients:
        link = mesh.client_links.get(c.mac)
        if link:
            c.access_point = link["access_point"]
            c.rssi_dbm = link["rssi_dbm"]
    return GatewayData(
        system=SystemInfo.from_api(load_json("status_system")),
        wan=WanStatus.from_api(load_json("status_connection"), load_json("internet_status")),
        clients=clients,
        mesh=mesh,
        wifi=WifiNetwork.list_from_api(load_json("wl_status")),
        ethernet=EthernetPort.list_from_api(load_json("lanstatus")),
    )


@pytest.fixture
def mock_client() -> Generator[AsyncMock]:
    """Patch the client everywhere the integration creates one."""
    data = gateway_data()
    with (
        patch("custom_components.calix_gigaspire.CalixClient", autospec=True) as cls,
        patch("custom_components.calix_gigaspire.config_flow.CalixClient", new=cls),
        patch(
            "custom_components.calix_gigaspire.config_flow.fetch_certificate_fingerprint",
            return_value=FINGERPRINT,
        ),
    ):
        client = cls.return_value
        client.host = ENTRY_DATA[CONF_HOST]
        client.get_all.return_value = data
        client.get_system.return_value = data.system
        yield client


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN, title="Calix GS5229XG", data=ENTRY_DATA, unique_id=SERIAL, version=1
    )
