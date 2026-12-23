"""Tests for the public contents of Rustatio diagnostics."""

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.rustatio.api import RustatioConnectionError
from custom_components.rustatio.const import CONF_BASE_URL, CONF_TOKEN
from custom_components.rustatio.diagnostics import async_get_config_entry_diagnostics

from .conftest import MockRustatioApi


async def test_diagnostics_only_include_allowed_fields(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Keep config data and arbitrary upstream strings out of downloads."""
    secrets = (
        "private-title",
        "192.168.65.12",
        "private-token",
        "/private/folder",
        "private-state",
        "private-source",
        "private-tracker-detail",
    )
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        title=secrets[0],
        data={CONF_BASE_URL: f"http://{secrets[1]}:8080", CONF_TOKEN: secrets[2]},
    )
    mock_rustatio_api.summaries.return_value = [
        {"state": secrets[4], "source": secrets[5], "trackerError": secrets[6]}
    ]
    mock_rustatio_api.watch_status.return_value = {
        "watch_dir": secrets[3],
        "enabled": True,
        "file_count": 2,
        "loaded_count": 1,
    }
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    report = await async_get_config_entry_diagnostics(hass, mock_config_entry)
    assert report == {
        "loaded": True,
        "last_update_success": True,
        "statistics": {
            "managed_torrents": 1,
            "running_torrents": 0,
            "torrents_with_tracker_errors": 1,
            "watch_enabled": True,
            "watch_auto_start": False,
            "torrent_files": 2,
            "loaded_torrent_files": 1,
        },
    }
    serialized = json.dumps(report)
    assert all(secret not in serialized for secret in secrets)


async def test_diagnostics_when_polling_fails_or_entry_is_unloaded(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Return status alone without stale data or upstream exceptions."""
    mock_rustatio_api.summaries.side_effect = RustatioConnectionError("private-error")
    await setup_rustatio.runtime_data.async_refresh()
    assert await async_get_config_entry_diagnostics(hass, setup_rustatio) == {
        "loaded": True,
        "last_update_success": False,
    }

    assert await hass.config_entries.async_unload(setup_rustatio.entry_id)
    await hass.async_block_till_done()
    assert await async_get_config_entry_diagnostics(hass, setup_rustatio) == {
        "loaded": False,
    }
