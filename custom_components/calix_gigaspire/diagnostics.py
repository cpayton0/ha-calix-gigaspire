"""Diagnostics for Calix GigaSpire. Only summaries; identifying fields are redacted."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_FINGERPRINT
from .coordinator import CalixConfigEntry

TO_REDACT = {
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    CONF_FINGERPRINT,
    "serial_number",
    "fsan",
    "hostname",
    "wan_mac",
    "ipv4_address",
    "dns_servers",
    "mac",
    "name",
    "ip_address",
    "parent_mac",
    "client_macs",
    "unique_id",
    "title",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: CalixConfigEntry) -> dict[str, Any]:
    data = entry.runtime_data.data
    mesh = data.mesh
    return async_redact_data(
        {
            "entry": {"data": dict(entry.data), "options": dict(entry.options)},
            "system": asdict(data.system),
            "wan": asdict(data.wan),
            "clients": {
                "total": len(data.clients),
                "active": sum(c.active for c in data.clients),
                "wireless": sum(c.connection == "wireless" for c in data.clients),
                "ethernet": sum(c.connection == "ethernet" for c in data.clients),
                "mapped_to_access_point": sum(c.access_point is not None for c in data.clients),
            },
            "mesh": None
            if mesh is None
            else {
                "nodes": [{**asdict(n), "client_count": len(n.client_macs)} for n in mesh.nodes],
                "client_quality": mesh.client_quality,
            },
            "wifi": [asdict(w) for w in data.wifi],
            "ethernet": [asdict(p) for p in data.ethernet],
        },
        TO_REDACT,
    )
