"""Base entities for Calix GigaSpire."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import CalixCoordinator
from .pycalix_exos.models import MeshNode


def gateway_id(coordinator: CalixCoordinator) -> str:
    """Stable gateway identifier: the config entry unique ID (serial number)."""
    return str(coordinator.config_entry.unique_id)


def controller_node(coordinator: CalixCoordinator) -> MeshNode | None:
    mesh = coordinator.data.mesh if coordinator.data else None
    if not mesh:
        return None
    return next((n for n in mesh.nodes if n.role == "controller"), None)


def satellite_nodes(coordinator: CalixCoordinator) -> dict[str, MeshNode]:
    mesh = coordinator.data.mesh if coordinator.data else None
    if not mesh:
        return {}
    return {n.mac: n for n in mesh.nodes if n.role == "satellite" and n.mac}


def gateway_device_info(coordinator: CalixCoordinator) -> DeviceInfo:
    system = coordinator.data.system
    node = controller_node(coordinator)
    connections = {(CONNECTION_NETWORK_MAC, node.mac)} if node and node.mac else set()
    return DeviceInfo(
        identifiers={(DOMAIN, gateway_id(coordinator))},
        connections=connections,
        manufacturer=MANUFACTURER,
        model=system.model,
        name=f"{MANUFACTURER} {system.model or 'gateway'}",
        sw_version=system.firmware,
        serial_number=system.serial_number or None,
        configuration_url=f"https://{coordinator.client.host}",
    )


class CalixGatewayEntity(CoordinatorEntity[CalixCoordinator]):
    """Entity attached to the gateway device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CalixCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{gateway_id(coordinator)}_{key}"
        self._attr_device_info = gateway_device_info(coordinator)


class CalixSatelliteEntity(CoordinatorEntity[CalixCoordinator]):
    """Entity attached to a mesh satellite device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CalixCoordinator, mac: str, key: str) -> None:
        super().__init__(coordinator)
        self._mac = mac
        self._attr_unique_id = f"{mac}_{key}"
        node = satellite_nodes(coordinator).get(mac)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_NETWORK_MAC, mac)},
            manufacturer=MANUFACTURER,
            model=node.model if node else None,
            name=(node.name if node and node.name else f"Satellite {mac[-5:]}"),
            sw_version=node.firmware if node else None,
            via_device_id=coordinator.gateway_device_id,
        )

    @property
    def node(self) -> MeshNode | None:
        return satellite_nodes(self.coordinator).get(self._mac)
