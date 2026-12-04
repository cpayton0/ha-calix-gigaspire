"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.calix_gigaspire.const import (
    CONF_FINGERPRINT,
    CONF_SCAN_INTERVAL,
    CONF_TRACK_CLIENTS,
    DOMAIN,
)
from custom_components.calix_gigaspire.pycalix_exos import (
    CalixAuthError,
    CalixConnectionError,
    CalixLockedOutError,
    CalixResponseError,
)

from .conftest import ENTRY_DATA, FINGERPRINT, SERIAL

USER_INPUT = {CONF_HOST: "192.0.2.1", CONF_USERNAME: "admin", CONF_PASSWORD: "secret-password"}


@pytest.fixture(autouse=True)
def no_setup():
    with patch("custom_components.calix_gigaspire.async_setup_entry", return_value=True) as m:
        yield m


async def test_user_flow(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_certificate"
    assert "AB:AB" in result["description_placeholders"]["fingerprint"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Calix GS5229XG"
    assert result["data"] == {**USER_INPUT, CONF_FINGERPRINT: FINGERPRINT}
    assert result["result"].unique_id == SERIAL
    mock_client.login.assert_awaited_once()


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (CalixAuthError("bad"), "invalid_auth"),
        (CalixLockedOutError("locked"), "locked_out"),
        (CalixConnectionError("down"), "cannot_connect"),
        (CalixResponseError("odd"), "not_supported"),
    ],
)
async def test_user_flow_errors_then_recover(
    hass: HomeAssistant, mock_client: AsyncMock, error: Exception, key: str
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    mock_client.login.side_effect = error
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    # A failed login is never retried automatically.
    assert mock_client.login.await_count == 1
    mock_client.login.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_unreachable_host(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    with patch(
        "custom_components.calix_gigaspire.config_flow.fetch_certificate_fingerprint",
        side_effect=CalixConnectionError("down"),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "cannot_connect"}
    mock_client.login.assert_not_awaited()


async def test_duplicate_gateway(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_HOST: "192.0.2.50"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    # No side effects: host and certificate pin only change together via Reconfigure.
    assert config_entry.data == ENTRY_DATA


async def test_reauth(hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    mock_client.login.side_effect = CalixAuthError("bad")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "admin", CONF_PASSWORD: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    mock_client.login.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "admin", CONF_PASSWORD: "new-password"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "new-password"


async def test_reconfigure_wrong_device(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    mock_client.get_system.return_value.serial_number = "999999999999"
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: "192.0.2.9"})
    assert result["step_id"] == "confirm_certificate"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert config_entry.data == ENTRY_DATA


async def test_reconfigure_new_host(
    hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: "192.0.2.9"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == "192.0.2.9"


async def test_options(hass: HomeAssistant, mock_client: AsyncMock, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 120, CONF_TRACK_CLIENTS: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_SCAN_INTERVAL: 120, CONF_TRACK_CLIENTS: True}


async def test_password_is_not_echoed_in_form(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    with patch(
        "custom_components.calix_gigaspire.config_flow.fetch_certificate_fingerprint",
        side_effect=CalixConnectionError("down"),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "cannot_connect"}
    suggested = {
        str(key): (key.description or {}).get("suggested_value") for key in result["data_schema"].schema
    }
    assert suggested[CONF_USERNAME] == USER_INPUT[CONF_USERNAME]
    assert suggested[CONF_PASSWORD] is None


@pytest.mark.parametrize(
    ("entered", "expected"),
    [
        ("192.0.2.1", "192.0.2.1"),
        (" http://192.0.2.1 ", "192.0.2.1"),
        ("https://192.0.2.1/#/html/utilities/utilities/wizard", "192.0.2.1"),
        ("https://gateway.local:443/", "gateway.local"),
        ("https://[2001:db8::1]/", "2001:db8::1"),
    ],
)
async def test_pasted_url_is_normalized(
    hass: HomeAssistant, mock_client: AsyncMock, entered: str, expected: str
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_HOST: entered}
    )
    assert result["step_id"] == "confirm_certificate"
    assert result["description_placeholders"]["host"] == expected
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["data"][CONF_HOST] == expected


async def test_empty_host_after_normalizing(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_HOST: "https://"}
    )
    assert result["errors"] == {"base": "invalid_host"}
