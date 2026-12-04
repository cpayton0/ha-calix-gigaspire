"""The Calix GigaSpire integration (unofficial)."""

from __future__ import annotations

import aiohttp
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .const import CONF_FINGERPRINT
from .coordinator import CalixConfigEntry, CalixCoordinator
from .entity import gateway_device_info
from .pycalix_exos import CalixClient

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.DEVICE_TRACKER, Platform.SENSOR]


def create_session(hass: HomeAssistant) -> aiohttp.ClientSession:
    """A dedicated session without a cookie jar.

    The client keeps the gateway's session cookies itself, so they never land in Home
    Assistant's shared cookie jar. Sessions created during entry setup are closed by Home
    Assistant when the entry unloads.
    """
    return async_create_clientsession(hass, cookie_jar=aiohttp.DummyCookieJar())


def create_client(hass: HomeAssistant, data: dict, session: aiohttp.ClientSession) -> CalixClient:
    """Build a client from config entry data."""
    return CalixClient(
        session,
        data[CONF_HOST],
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        fingerprint=data[CONF_FINGERPRINT],
    )


async def async_setup_entry(hass: HomeAssistant, entry: CalixConfigEntry) -> bool:
    """Set up a gateway from a config entry."""
    coordinator = CalixCoordinator(hass, entry, create_client(hass, dict(entry.data), create_session(hass)))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # Register the gateway first so satellites can link to it with via_device_id.
    device = dr.async_get(hass).async_get_or_create_from_info(
        config_entry_id=entry.entry_id, device_info=gateway_device_info(coordinator)
    )
    coordinator.gateway_device_id = device.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CalixConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
