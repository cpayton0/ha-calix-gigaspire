"""Sensors for Calix GigaSpire gateways and mesh satellites."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import TIMESTAMP_TOLERANCE
from .coordinator import CalixConfigEntry, CalixCoordinator
from .entity import CalixGatewayEntity, CalixSatelliteEntity, satellite_nodes
from .pycalix_exos import GatewayData
from .pycalix_exos.models import MeshNode

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GatewaySensorDescription(SensorEntityDescription):
    value_fn: Callable[[GatewayData], float | int | str | None]
    timestamp_from_uptime: bool = False


@dataclass(frozen=True, kw_only=True)
class SatelliteSensorDescription(SensorEntityDescription):
    value_fn: Callable[[MeshNode], float | int | str | None]


def _active_clients(data: GatewayData) -> int:
    return sum(1 for c in data.clients if c.active)


def _mem_mb(kb: int | None) -> float | None:
    return round(kb / 1024, 1) if kb is not None else None


GATEWAY_SENSORS: tuple[GatewaySensorDescription, ...] = (
    GatewaySensorDescription(
        key="last_boot",
        translation_key="last_boot",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.system.uptime_seconds,
        timestamp_from_uptime=True,
    ),
    GatewaySensorDescription(
        key="cpu_usage",
        translation_key="cpu_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda d: d.system.cpu_percent,
    ),
    GatewaySensorDescription(
        key="memory_usage",
        translation_key="memory_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda d: d.system.memory_used_percent,
    ),
    GatewaySensorDescription(
        key="storage_available",
        translation_key="storage_available",
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _mem_mb(d.system.storage_available_kb),
    ),
    GatewaySensorDescription(
        key="connected_clients",
        translation_key="connected_clients",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_active_clients,
    ),
    GatewaySensorDescription(
        key="wan_connected_since",
        translation_key="wan_connected_since",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.wan.link_uptime_seconds,
        timestamp_from_uptime=True,
    ),
    GatewaySensorDescription(
        key="wan_ipv4_address",
        translation_key="wan_ipv4_address",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.wan.ipv4_address,
    ),
    GatewaySensorDescription(
        key="wan_downstream_rate",
        translation_key="wan_downstream_rate",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.wan.downstream_rate_mbps,
    ),
    GatewaySensorDescription(
        key="wan_upstream_rate",
        translation_key="wan_upstream_rate",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.wan.upstream_rate_mbps,
    ),
    GatewaySensorDescription(
        key="wan_packets_sent",
        translation_key="wan_packets_sent",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.wan.packets_sent,
    ),
    GatewaySensorDescription(
        key="wan_packets_received",
        translation_key="wan_packets_received",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.wan.packets_received,
    ),
    GatewaySensorDescription(
        key="tcp_connections",
        translation_key="tcp_connections",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.wan.tcp_connections,
    ),
    GatewaySensorDescription(
        key="clients_poor_link",
        translation_key="clients_poor_link",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.mesh.client_quality.get("low") if d.mesh else None,
    ),
)

SATELLITE_SENSORS: tuple[SatelliteSensorDescription, ...] = (
    SatelliteSensorDescription(
        key="backhaul_rssi",
        translation_key="backhaul_rssi",
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda n: n.backhaul_rssi_dbm,
    ),
    SatelliteSensorDescription(
        key="backhaul_efficiency",
        translation_key="backhaul_efficiency",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda n: n.backhaul_efficiency_percent,
    ),
    SatelliteSensorDescription(
        key="backhaul_downstream_rate",
        translation_key="backhaul_downstream_rate",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda n: n.backhaul_down_mbps,
    ),
    SatelliteSensorDescription(
        key="backhaul_upstream_rate",
        translation_key="backhaul_upstream_rate",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda n: n.backhaul_up_mbps,
    ),
    SatelliteSensorDescription(
        key="connected_clients",
        translation_key="connected_clients",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda n: len(n.client_macs),
    ),
    SatelliteSensorDescription(
        key="backhaul_type",
        translation_key="backhaul_type",
        device_class=SensorDeviceClass.ENUM,
        options=["wifi", "ethernet"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda n: n.backhaul,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CalixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(GatewaySensor(coordinator, d) for d in GATEWAY_SENSORS)

    known: set[str] = set()
    known_ports: set[int] = set()

    @callback
    def add_ports() -> None:
        new = [p.port_id for p in coordinator.data.ethernet if p.port_id not in known_ports]
        if new:
            known_ports.update(new)
            async_add_entities(EthernetPortSensor(coordinator, port_id) for port_id in new)

    add_ports()
    entry.async_on_unload(coordinator.async_add_listener(add_ports))

    @callback
    def add_satellites() -> None:
        new = [mac for mac in satellite_nodes(coordinator) if mac not in known]
        if not new:
            return
        known.update(new)
        async_add_entities(SatelliteSensor(coordinator, mac, d) for mac in new for d in SATELLITE_SENSORS)

    add_satellites()
    entry.async_on_unload(coordinator.async_add_listener(add_satellites))


class GatewaySensor(CalixGatewayEntity, SensorEntity):
    entity_description: GatewaySensorDescription

    def __init__(self, coordinator: CalixCoordinator, description: GatewaySensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._last_timestamp: datetime | None = None

    @property
    def native_value(self) -> float | int | str | datetime | None:
        value = self.entity_description.value_fn(self.coordinator.data)
        if not self.entity_description.timestamp_from_uptime:
            return value
        if not isinstance(value, int):
            return None
        started = dt_util.utcnow().replace(microsecond=0) - timedelta(seconds=value)
        # Keep the previous timestamp unless it moved more than the tolerance, so the
        # state does not change on every poll because of clock jitter.
        if self._last_timestamp is None or abs(started - self._last_timestamp) > TIMESTAMP_TOLERANCE:
            self._last_timestamp = started
        return self._last_timestamp


class EthernetPortSensor(CalixGatewayEntity, SensorEntity):
    """Negotiated link speed of a LAN Ethernet port (0 when disconnected)."""

    _attr_translation_key = "ethernet_port_speed"
    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: CalixCoordinator, port_id: int) -> None:
        super().__init__(coordinator, f"ethernet_port_{port_id}_speed")
        self._port_id = port_id
        self._attr_translation_placeholders = {"port": str(port_id)}

    @property
    def native_value(self) -> float | None:
        port = next((p for p in self.coordinator.data.ethernet if p.port_id == self._port_id), None)
        if port is None:
            return None
        return port.rate_mbps if port.connected else 0


class SatelliteSensor(CalixSatelliteEntity, SensorEntity):
    entity_description: SatelliteSensorDescription

    def __init__(
        self, coordinator: CalixCoordinator, mac: str, description: SatelliteSensorDescription
    ) -> None:
        super().__init__(coordinator, mac, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        return super().available and self.node is not None

    @property
    def native_value(self) -> float | int | str | None:
        node = self.node
        return self.entity_description.value_fn(node) if node else None
