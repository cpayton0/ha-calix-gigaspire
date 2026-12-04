"""Presence tracking of LAN clients (opt-in)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_TRACK_CLIENTS, DEFAULT_TRACK_CLIENTS
from .coordinator import CalixConfigEntry, CalixCoordinator
from .entity import gateway_id
from .pycalix_exos.models import Client

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CalixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if not entry.options.get(CONF_TRACK_CLIENTS, DEFAULT_TRACK_CLIENTS):
        return
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_clients() -> None:
        new = [c.mac for c in coordinator.data.clients if c.mac not in known]
        if new:
            known.update(new)
            async_add_entities(CalixClientTracker(coordinator, mac) for mac in new)

    add_clients()
    entry.async_on_unload(coordinator.async_add_listener(add_clients))


class CalixClientTracker(CoordinatorEntity[CalixCoordinator], ScannerEntity):
    """A LAN client seen in the gateway's device table.

    Trackers are disabled by default (Home Assistant 2026.11+); enable the ones you need.
    """

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, coordinator: CalixCoordinator, mac: str) -> None:
        super().__init__(coordinator)
        self._mac = mac
        client = self._client
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_NETWORK_MAC, mac)},
            name=(client.name if client and client.name else mac),
        )

    @property
    def _client(self) -> Client | None:
        return next((c for c in self.coordinator.data.clients if c.mac == self._mac), None)

    @property
    def mac_address(self) -> str:
        return self._mac

    @property
    def unique_id(self) -> str:
        # Scoped to the gateway so a client seen by two gateways gets two trackers.
        return f"{gateway_id(self.coordinator)}_{self._mac}"

    @property
    def is_connected(self) -> bool:
        client = self._client
        return bool(client and client.active)

    @property
    def ip_address(self) -> str | None:
        client = self._client
        return client.ip_address if client else None

    @property
    def hostname(self) -> str | None:
        client = self._client
        return client.name if client else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        client = self._client
        if not client:
            return {}
        attrs: dict[str, Any] = {"connection": client.connection}
        if client.access_point:
            attrs["access_point"] = client.access_point
        if client.rssi_dbm is not None:
            attrs["rssi"] = client.rssi_dbm
        return attrs
