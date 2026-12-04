"""Data update coordinator for Calix GigaSpire."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .pycalix_exos import (
    CalixAuthError,
    CalixClient,
    CalixError,
    CalixTLSError,
    GatewayData,
)

_LOGGER = logging.getLogger(__name__)

type CalixConfigEntry = ConfigEntry[CalixCoordinator]


class CalixCoordinator(DataUpdateCoordinator[GatewayData]):
    """Polls the gateway with one serialized batch of read calls per interval."""

    config_entry: CalixConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CalixConfigEntry, client: CalixClient) -> None:
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
            always_update=False,
        )
        self.client = client
        self.gateway_device_id: str | None = None

    async def _async_update_data(self) -> GatewayData:
        try:
            return await self.client.get_all(mesh_full=True)
        except CalixAuthError as err:
            # Never keep retrying a rejected login: the gateway locks the account.
            raise ConfigEntryAuthFailed(str(err)) from err
        except CalixTLSError as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="certificate_mismatch") from err
        except CalixError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": type(err).__name__},
            ) from err

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        try:
            await self.client.logout()
        except CalixError:
            _LOGGER.debug("logout failed during shutdown", exc_info=True)
