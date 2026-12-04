"""Binary sensors for Calix GigaSpire."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CalixConfigEntry, CalixCoordinator
from .entity import CalixGatewayEntity, CalixSatelliteEntity, satellite_nodes
from .pycalix_exos import GatewayData

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GatewayBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[GatewayData], bool | None]


GATEWAY_BINARY_SENSORS: tuple[GatewayBinaryDescription, ...] = (
    GatewayBinaryDescription(
        key="wan_connected",
        translation_key="wan_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=lambda d: d.wan.wan_up,
    ),
    GatewayBinaryDescription(
        key="ipv4_connected",
        translation_key="ipv4_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.wan.ipv4_up,
    ),
    GatewayBinaryDescription(
        key="ipv6_connected",
        translation_key="ipv6_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.wan.ipv6_up,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CalixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(GatewayBinarySensor(coordinator, d) for d in GATEWAY_BINARY_SENSORS)

    known: set[str] = set()

    @callback
    def add_satellites() -> None:
        new = [mac for mac in satellite_nodes(coordinator) if mac not in known]
        if new:
            known.update(new)
            async_add_entities(SatelliteOnlineSensor(coordinator, mac) for mac in new)

    add_satellites()
    entry.async_on_unload(coordinator.async_add_listener(add_satellites))


class GatewayBinarySensor(CalixGatewayEntity, BinarySensorEntity):
    entity_description: GatewayBinaryDescription

    def __init__(self, coordinator: CalixCoordinator, description: GatewayBinaryDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.coordinator.data)


class SatelliteOnlineSensor(CalixSatelliteEntity, BinarySensorEntity):
    """On while the satellite appears in the gateway's mesh topology."""

    _attr_translation_key = "satellite_online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: CalixCoordinator, mac: str) -> None:
        super().__init__(coordinator, mac, "online")

    @property
    def available(self) -> bool:
        # The gateway must have answered with a topology to say anything about satellites.
        return super().available and self.coordinator.data.mesh is not None

    @property
    def is_on(self) -> bool:
        return self.node is not None
