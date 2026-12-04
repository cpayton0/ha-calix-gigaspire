"""Config flow for Calix GigaSpire."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_FINGERPRINT,
    CONF_SCAN_INTERVAL,
    CONF_TRACK_CLIENTS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TRACK_CLIENTS,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .pycalix_exos import (
    CalixAuthError,
    CalixClient,
    CalixConnectionError,
    CalixError,
    CalixLockedOutError,
    CalixResponseError,
    CalixTLSError,
    fetch_certificate_fingerprint,
)
from .pycalix_exos.models import SystemInfo

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def normalize_host(value: str) -> str:
    """Accept a bare host or a pasted URL such as ``https://192.0.2.1/#/html/status``.

    Returns just the hostname or IP address (the integration always uses HTTPS on 443).
    """
    value = value.strip()
    if "://" not in value:
        value = "//" + value
    parsed = urlsplit(value)
    host = parsed.hostname or ""
    # urlsplit lowercases hostnames; keep IPv6 literals without brackets.
    return host.strip("[]")


def _format_fingerprint(fp: str) -> str:
    return ":".join(fp[i : i + 2] for i in range(0, len(fp), 2))


class CalixConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a gateway: host and credentials, then confirm the certificate."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> CalixOptionsFlow:
        return CalixOptionsFlow()

    # ------------------------------------------------------------------ helpers
    async def _validate(self, data: dict[str, Any]) -> tuple[SystemInfo | None, dict[str, str]]:
        """Log in once and read system info. Returns (system, errors)."""
        session = async_create_clientsession(
            self.hass, auto_cleanup=False, cookie_jar=aiohttp.DummyCookieJar()
        )
        client = CalixClient(
            session,
            data[CONF_HOST],
            data[CONF_USERNAME],
            data[CONF_PASSWORD],
            fingerprint=data[CONF_FINGERPRINT],
        )
        try:
            await client.login()
            system = await client.get_system()
        except CalixLockedOutError:
            return None, {"base": "locked_out"}
        except CalixAuthError:
            return None, {"base": "invalid_auth"}
        except CalixTLSError:
            return None, {"base": "certificate_changed"}
        except CalixResponseError:
            return None, {"base": "not_supported"}
        except CalixConnectionError:
            return None, {"base": "cannot_connect"}
        except CalixError:
            _LOGGER.exception("Unexpected gateway response")
            return None, {"base": "unknown"}
        finally:
            with contextlib.suppress(CalixError):
                await client.logout()
            await session.close()
        if not (system.serial_number or system.fsan):
            return None, {"base": "not_supported"}
        return system, {}

    async def _fetch_fingerprint(self, host: str) -> str | None:
        try:
            return await fetch_certificate_fingerprint(host)
        except CalixConnectionError:
            return None

    # ------------------------------------------------------------------ user setup
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = normalize_host(user_input[CONF_HOST])
            self._async_abort_entries_match({CONF_HOST: host})
            fingerprint = await self._fetch_fingerprint(host) if host else None
            if not host:
                errors["base"] = "invalid_host"
            elif fingerprint is None:
                errors["base"] = "cannot_connect"
            else:
                self._data = {**user_input, CONF_HOST: host, CONF_FINGERPRINT: fingerprint}
                return await self.async_step_confirm_certificate()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_HOST): str,
                        vol.Required(CONF_USERNAME): str,
                        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                    }
                ),
                {k: v for k, v in (user_input or {}).items() if k != CONF_PASSWORD},
            ),
            errors=errors,
        )

    async def async_step_confirm_certificate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to trust the gateway's self-signed certificate."""
        errors: dict[str, str] = {}
        if user_input is not None:
            system, errors = await self._validate(self._data)
            if system:
                await self.async_set_unique_id(system.serial_number or system.fsan)
                if self.source == "reconfigure":
                    self._abort_if_unique_id_mismatch(reason="wrong_device")
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data_updates=self._data
                    )
                # No side effects on an existing entry: host and certificate pin change
                # together only through Reconfigure.
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"Calix {system.model or 'gateway'}", data=self._data)
        return self.async_show_form(
            step_id="confirm_certificate",
            data_schema=vol.Schema({}),
            description_placeholders={
                "host": self._data[CONF_HOST],
                "fingerprint": _format_fingerprint(self._data[CONF_FINGERPRINT]),
            },
            errors=errors,
        )

    # ------------------------------------------------------------------ reauth
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            system, errors = await self._validate(data)
            if system:
                await self.async_set_unique_id(system.serial_number or system.fsan)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_USERNAME): str,
                        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                    }
                ),
                {CONF_USERNAME: entry.data[CONF_USERNAME]},
            ),
            description_placeholders={"host": entry.data[CONF_HOST]},
            errors=errors,
        )

    # ------------------------------------------------------------------ reconfigure
    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the host, or re-trust a replaced certificate."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = normalize_host(user_input[CONF_HOST])
            fingerprint = await self._fetch_fingerprint(host) if host else None
            if not host:
                errors["base"] = "invalid_host"
            elif fingerprint is None:
                errors["base"] = "cannot_connect"
            else:
                self._data = {**entry.data, CONF_HOST: host, CONF_FINGERPRINT: fingerprint}
                return await self.async_step_confirm_certificate()
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): str}), {CONF_HOST: entry.data[CONF_HOST]}
            ),
            errors=errors,
        )


class CalixOptionsFlow(OptionsFlowWithReload):
    """Polling interval and client tracking."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=5,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Required(
                        CONF_TRACK_CLIENTS,
                        default=options.get(CONF_TRACK_CLIENTS, DEFAULT_TRACK_CLIENTS),
                    ): bool,
                }
            ),
        )
