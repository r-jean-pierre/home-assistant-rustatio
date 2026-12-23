"""Tests for the Rustatio config flow."""

from __future__ import annotations

import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from pytest_homeassistant.common import MockConfigEntry

from custom_components.rustatio.api import (
    RustatioApiError,
    RustatioAuthError,
    RustatioConnectionError,
)
from custom_components.rustatio.config_flow import CONF_CLEAR_TOKEN
from custom_components.rustatio.const import CONF_BASE_URL, CONF_TOKEN, DOMAIN

from .conftest import BASE_URL, TOKEN, MockRustatioApi


async def test_user_flow_success(
    hass: HomeAssistant,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test successful initial configuration and input normalization."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: "  http://rustatio.test:8080/  ",
            CONF_TOKEN: "  test-token  ",
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Rustatio (rustatio.test:8080)"
    assert result["data"] == {
        CONF_BASE_URL: BASE_URL,
        CONF_TOKEN: TOKEN,
    }


async def test_user_flow_distinguishes_servers_behind_same_proxy(
    hass: HomeAssistant,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Keep distinct titles when two proxy prefixes share an authority."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        title="Rustatio (proxy.test)",
        data={CONF_BASE_URL: "https://proxy.test/first"},
    )
    existing.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BASE_URL: "https://proxy.test/second"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"].startswith("Rustatio (proxy.test)")
    assert result["title"] != existing.title
    assert "/second" not in result["title"]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (RustatioConnectionError("offline"), "cannot_connect"),
        (RustatioAuthError("denied"), "invalid_auth"),
        (RustatioApiError("bad response"), "invalid_response"),
        (RuntimeError("unexpected"), "unknown"),
    ],
)
async def test_user_flow_recovers_from_validation_errors(
    hass: HomeAssistant,
    mock_rustatio_api: MockRustatioApi,
    error: Exception,
    expected: str,
) -> None:
    """Test validation errors and recovery in the same config flow."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )

    mock_rustatio_api.summaries.side_effect = error

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: BASE_URL,
            CONF_TOKEN: TOKEN,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    mock_rustatio_api.summaries.side_effect = None

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: BASE_URL,
            CONF_TOKEN: TOKEN,
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_validates_watch_status(
    hass: HomeAssistant,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test that both Rustatio endpoints are validated during setup."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )

    mock_rustatio_api.watch_status.side_effect = RustatioApiError("bad watch data")

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: "HTTP://RUSTATIO.TEST:8080/",
            CONF_TOKEN: "",
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_response"}


async def test_duplicate_server_is_rejected(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test duplicate base URLs are not allowed."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: "HTTP://RUSTATIO.TEST:8080/",
            CONF_TOKEN: "",
        },
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test changing the Rustatio URL and token."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": mock_config_entry.entry_id,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert CONF_TOKEN not in result["data_schema"]({})

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: "http://new-rustatio.test:8080/",
            CONF_TOKEN: "new-token",
        },
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data == {
        CONF_BASE_URL: "http://new-rustatio.test:8080",
        CONF_TOKEN: "new-token",
    }

    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "url",
    ["rustatio.test", "ftp://rustatio.test", "http:///proxy", "http://host:99999",
     "http://user:secret@host/proxy", "http://host/proxy?token=secret",
     "http://host/proxy#fragment", "http://bad host/proxy"],
)
async def test_user_rejects_invalid_url(
    hass: HomeAssistant, mock_rustatio_api: MockRustatioApi, url: str
) -> None:
    """Reject invalid URLs before contacting the server."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BASE_URL: url}
    )
    assert result["errors"] == {CONF_BASE_URL: "invalid_url"}
    assert result["data_schema"]({})[CONF_BASE_URL] != url
    mock_rustatio_api.summaries.assert_not_awaited()


async def test_proxy_url_survives_network_error(
    hass: HomeAssistant, mock_rustatio_api: MockRustatioApi
) -> None:
    """Preserve the case and escaping of a proxy prefix across retries."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    mock_rustatio_api.summaries.side_effect = RustatioConnectionError("offline")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_BASE_URL: "HTTPS://RUSTATIO.TEST:443/Services/Rust%2Fio/", CONF_TOKEN: TOKEN},
    )
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["data_schema"]({}) == {
        CONF_BASE_URL: "https://rustatio.test/Services/Rust%2Fio",
    }


def _discovery(config: dict) -> HassioServiceInfo:
    return HassioServiceInfo(config=config, name="Rustatio", slug="rustatio", uuid="rustatio-uuid")


@pytest.mark.parametrize("token", ["", TOKEN])
async def test_hassio_confirms_before_creating_entry(
    hass: HomeAssistant, mock_rustatio_api: MockRustatioApi, token: str
) -> None:
    """Confirm discovery and allow recovery from connection and token errors."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_HASSIO},
        data=_discovery({"host": "RUSTATIO.TEST", "port": "8080"}),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "hassio_confirm"
    assert not hass.config_entries.async_entries(DOMAIN)
    mock_rustatio_api.summaries.assert_not_awaited()
    flow_id = result["flow_id"]

    mock_rustatio_api.summaries.side_effect = RustatioConnectionError("offline")
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["errors"] == {"base": "cannot_connect"}
    if token:
        mock_rustatio_api.summaries.side_effect = RustatioAuthError("denied")
        result = await hass.config_entries.flow.async_configure(flow_id, {})
        assert result["errors"] == {"base": "invalid_auth"}
        assert CONF_TOKEN not in result["data_schema"]({})

    mock_rustatio_api.summaries.side_effect = None
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_TOKEN: token})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_BASE_URL: BASE_URL, CONF_TOKEN: token}
    assert result["result"].unique_id == "rustatio-uuid"


@pytest.mark.parametrize("config", [{}, {"host": "host", "port": "abc"},
                                    {"host": "host/path", "port": 80}])
async def test_hassio_rejects_invalid_discovery(hass: HomeAssistant, config: dict) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=_discovery(config)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_discovery_info"


@pytest.mark.parametrize("same_url", [True, False])
async def test_hassio_existing_entry(
    hass: HomeAssistant, mock_rustatio_api: MockRustatioApi, same_url: bool
) -> None:
    """Deduplicate a manual entry, or update an existing discovered entry in place."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=None if same_url else "rustatio-uuid",
        data={CONF_BASE_URL: BASE_URL, CONF_TOKEN: TOKEN},
    )
    entry.add_to_hass(hass)
    host = "rustatio.test" if same_url else "moved.test"
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_HASSIO},
        data=_discovery({"host": host, "port": 8080}),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert entry.data == {CONF_BASE_URL: f"http://{host}:8080", CONF_TOKEN: TOKEN}
    await hass.async_block_till_done()


@pytest.mark.parametrize("clear_token", [True, False])
async def test_reconfigure_keep_or_clear_token(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi, clear_token: bool
) -> None:
    """Keep the saved token at the same URL or clear it explicitly."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE,
                 "entry_id": mock_config_entry.entry_id},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BASE_URL: BASE_URL, CONF_CLEAR_TOKEN: clear_token}
    )
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_TOKEN] == ("" if clear_token else TOKEN)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("url", "token_fields", "errors"),
    [
        ("ftp://invalid", {}, {CONF_BASE_URL: "invalid_url"}),
        ("http://other.test/proxy", {}, {CONF_TOKEN: "token_required_for_new_url"}),
        (BASE_URL, {CONF_CLEAR_TOKEN: True, CONF_TOKEN: "replacement"},
         {CONF_TOKEN: "conflicting_token_options"}),
    ],
)
async def test_reconfigure_rejects_unsafe_input(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi, url: str, token_fields: dict, errors: dict
) -> None:
    """Require explicit token intent before contacting a changed endpoint."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE,
                 "entry_id": mock_config_entry.entry_id},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BASE_URL: url, **token_fields}
    )
    assert result["errors"] == errors
    assert CONF_TOKEN not in result["data_schema"]({})
    assert mock_config_entry.data == {CONF_BASE_URL: BASE_URL, CONF_TOKEN: TOKEN}
    mock_rustatio_api.summaries.assert_not_awaited()


async def test_reconfigure_rejects_duplicate_server(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test reconfigure cannot collide with another Rustatio entry."""
    mock_config_entry.add_to_hass(hass)
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Other Rustatio",
        data={
            CONF_BASE_URL: "http://other-rustatio.test:8080",
            CONF_TOKEN: "",
        },
    )
    second_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": mock_config_entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE_URL: "http://other-rustatio.test:8080",
            CONF_TOKEN: "",
        },
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_success(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test replacing a rejected Rustatio token."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_REAUTH,
            "entry_id": mock_config_entry.entry_id,
        },
        data=mock_config_entry.data,
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert CONF_TOKEN not in result["data_schema"]({})

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_TOKEN: "replacement-token"},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_TOKEN] == "replacement-token"

    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_reauth_recovers_from_invalid_token(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test a reauthentication flow can recover from another bad token."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_REAUTH,
            "entry_id": mock_config_entry.entry_id,
        },
        data=mock_config_entry.data,
    )

    mock_rustatio_api.summaries.side_effect = RustatioAuthError("denied")

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_TOKEN: "still-wrong"},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert CONF_TOKEN not in result["data_schema"]({})

    mock_rustatio_api.summaries.side_effect = None

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_TOKEN: ""},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_TOKEN] == ""

    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
