"""Setup, entities, availability and diagnostics."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.calix_gigaspire.const import CONF_TRACK_CLIENTS, DOMAIN
from custom_components.calix_gigaspire.diagnostics import async_get_config_entry_diagnostics
from custom_components.calix_gigaspire.pycalix_exos import CalixAuthError, CalixConnectionError

from .conftest import ENTRY_DATA, SERIAL


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _entity_id(hass: HomeAssistant, platform: str, unique_suffix: str) -> str:
    """Find an entity by unique ID suffix; gateway keys first, then satellite keys."""
    registry = er.async_get(hass)
    entries = [e for e in registry.entities.values() if e.platform == DOMAIN and e.domain == platform]
    matches = [e.entity_id for e in entries if e.unique_id == f"{SERIAL}{unique_suffix}"] or [
        e.entity_id
        for e in entries
        if e.unique_id.endswith(unique_suffix) and not e.unique_id.startswith(SERIAL)
    ]
    assert len(matches) == 1, (unique_suffix, matches)
    return matches[0]


async def test_setup_creates_gateway_and_satellite(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), config_entry.entry_id)
    gateway = next(d for d in devices if d.model == "GS5229XG")
    satellite = next(d for d in devices if d.model == "GM1028")
    assert satellite.via_device_id == gateway.id
    assert gateway.sw_version == "26.1.0"

    assert hass.states.get(_entity_id(hass, "binary_sensor", "_wan_connected")).state == STATE_ON
    assert hass.states.get(_entity_id(hass, "sensor", "_connected_clients")).state == "41"
    assert hass.states.get(_entity_id(hass, "binary_sensor", "_online")).state == STATE_ON
    rssi = hass.states.get(_entity_id(hass, "sensor", "_backhaul_rssi"))
    assert float(rssi.state) < 0
    assert rssi.attributes["unit_of_measurement"] == "dBm"
    port1 = hass.states.get(_entity_id(hass, "sensor", "_ethernet_port_1_speed"))
    assert port1.state == "1000.0"
    # No trackers unless the option is enabled.
    assert not [e for e in er.async_get(hass).entities.values() if e.domain == "device_tracker"]


async def test_satellite_goes_offline(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, config_entry)
    online = _entity_id(hass, "binary_sensor", "_online")
    rssi = _entity_id(hass, "sensor", "_backhaul_rssi")
    data = mock_client.get_all.return_value
    # Each poll returns new objects, as the real client does.
    mesh = replace(data.mesh, nodes=[n for n in data.mesh.nodes if n.role != "satellite"])
    mock_client.get_all.return_value = replace(data, mesh=mesh)
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(online).state == STATE_OFF
    assert hass.states.get(rssi).state == STATE_UNAVAILABLE


async def test_connection_error_marks_unavailable_then_recovers(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, config_entry)
    wan = _entity_id(hass, "binary_sensor", "_wan_connected")
    mock_client.get_all.side_effect = CalixConnectionError("down")
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(wan).state == STATE_UNAVAILABLE
    mock_client.get_all.side_effect = None
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(wan).state == STATE_ON


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    mock_client.get_all.side_effect = CalixAuthError("bad")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == SOURCE_REAUTH for f in flows)


async def test_setup_retry_when_unreachable(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    mock_client.get_all.side_effect = CalixConnectionError("down")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_client_trackers_when_enabled(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options={CONF_TRACK_CLIENTS: True})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    trackers = [e for e in er.async_get(hass).entities.values() if e.domain == "device_tracker"]
    assert len(trackers) == 43
    assert all(e.disabled_by is not None for e in trackers)
    # Unique IDs are scoped to the gateway so two gateways can track the same client.
    assert all(e.unique_id.startswith(f"{SERIAL}_") for e in trackers)


async def test_unload_logs_out(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_client.logout.assert_awaited()


async def test_diagnostics_are_redacted(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = json.dumps(diag, default=str)
    data = mock_client.get_all.return_value
    for secret in (
        ENTRY_DATA["password"],
        ENTRY_DATA["username"],
        ENTRY_DATA["host"],
        ENTRY_DATA["fingerprint"],
        data.wan.ipv4_address,
        data.wan.wan_mac,
        *(c.mac for c in data.clients),
        *(n.mac for n in data.mesh.nodes),
    ):
        assert secret not in text
    assert diag["system"]["model"] == "GS5229XG"
    assert diag["clients"]["total"] == 43
