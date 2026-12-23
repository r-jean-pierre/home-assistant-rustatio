"""Integration-level tests for Rustatio entities."""

from __future__ import annotations

import pytest

from homeassistant.config_entries import (
    SOURCE_HASSIO,
    SOURCE_REAUTH,
    ConfigEntryState,
)
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.translation import async_get_translations

from custom_components.rustatio.api import (
    RustatioApiError,
    RustatioAuthError,
    RustatioConnectionError,
)
from custom_components.rustatio.const import CONF_BASE_URL, DOMAIN

from .conftest import INSTANCE_SUMMARIES, WATCH_STATUS, MockRustatioApi
from .ha_test_support import AiohttpClientMocker, MockConfigEntry


def _state(hass: HomeAssistant, entity_id: str) -> State:
    """Return an entity state and fail clearly if the entity is missing."""
    state = hass.states.get(entity_id)
    assert state is not None
    return state


def _rustatio_device(registry: dr.DeviceRegistry, entry_id: str) -> dr.DeviceEntry | None:
    """Look up the registered device using the API shared by both HA versions."""
    return next(
        (
            device
            for device in dr.async_entries_for_config_entry(registry, entry_id)
            if (DOMAIN, entry_id) in device.identifiers
        ),
        None,
    )


async def test_devices_distinguish_legacy_servers_and_preserve_customization(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
) -> None:
    """Keep existing registry entries while giving legacy devices distinct names."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    first = _rustatio_device(devices, setup_rustatio.entry_id)
    assert first is not None
    first_device_id = first.id
    devices.async_update_device(first_device_id, name_by_user="My first Rustatio")
    original_id = "sensor.rustatio_managed_torrents"
    custom_id = "sensor.my_torrent_count"
    original = entities.async_get(original_id)
    assert original is not None
    entities.async_update_entity(original_id, new_entity_id=custom_id, name="My count")
    await hass.async_block_till_done()

    second_url = "https://rustatio.other.test:8443/Proxy/Rustatio"
    second_entry = MockConfigEntry(
        domain=DOMAIN, title="Rustatio", data={CONF_BASE_URL: second_url}
    )
    second_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second_entry.entry_id)
    assert await hass.config_entries.async_reload(setup_rustatio.entry_id)
    await hass.async_block_till_done()

    first = _rustatio_device(devices, setup_rustatio.entry_id)
    second = _rustatio_device(devices, second_entry.entry_id)
    assert first is not None and second is not None
    assert first.id == first_device_id
    assert first.name != second.name
    assert first.name_by_user == "My first Rustatio"
    assert second.configuration_url == second_url
    customized = entities.async_get(custom_id)
    assert customized is not None
    assert customized.id == original.id
    assert customized.unique_id == original.unique_id
    assert customized.name == "My count"


@pytest.mark.parametrize(
    "url",
    [
        "http://user:password@rustatio.test",
        "https://rustatio.test/proxy?token=private",
        "ftp://rustatio.test",
        "http://rustatio.test:99999",
        "http://rustatio%40private.test",
    ],
)
async def test_devices_omit_unsafe_configuration_links(
    hass: HomeAssistant, setup_rustatio: MockConfigEntry, url: str
) -> None:
    """Verify legacy URLs cannot publish unsafe links after a reload."""
    registry = dr.async_get(hass)
    entry_id = setup_rustatio.entry_id
    device = _rustatio_device(registry, entry_id)
    assert device is not None
    assert device.configuration_url is not None
    hass.config_entries.async_update_entry(
        setup_rustatio,
        title="Primary Rustatio",
        data={CONF_BASE_URL: url},
    )
    assert await hass.config_entries.async_reload(entry_id)
    await hass.async_block_till_done()

    device = _rustatio_device(registry, entry_id)
    assert device is not None
    assert device.name == "Primary Rustatio"
    assert device.configuration_url is None


@pytest.mark.parametrize(
    ("existing_device", "server_available"),
    [(False, True), (True, True), (True, False)],
)
async def test_supervisor_device_omits_visit_but_polls_the_discovered_url(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    existing_device: bool,
    server_available: bool,
) -> None:
    """Keep the internal API URL private to the integration."""
    base_url = "http://supervisor-service.test:8080"
    entry = MockConfigEntry(
        domain=DOMAIN,
        source=SOURCE_HASSIO,
        unique_id="discovery-uuid",
        title="Rustatio",
        data={CONF_BASE_URL: base_url},
    )
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    identifier = (DOMAIN, entry.entry_id)
    old_device = None
    if existing_device:
        old_device = registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={identifier},
            name="Rustatio",
            configuration_url=base_url,
        )
        registry.async_update_device(old_device.id, name_by_user="My Rustatio")

    aioclient_mock.get(
        f"{base_url}/api/instances/summary",
        status=200 if server_available else 503,
        json={"success": True, "data": INSTANCE_SUMMARIES},
    )
    aioclient_mock.get(
        f"{base_url}/api/watch/status",
        json={"success": True, "data": WATCH_STATUS},
    )
    assert await hass.config_entries.async_setup(entry.entry_id) is server_available
    await hass.async_block_till_done()

    assert entry.data[CONF_BASE_URL] == base_url
    assert aioclient_mock.call_count == 2
    device = _rustatio_device(registry, entry.entry_id)
    assert device is not None
    assert device.configuration_url is None
    if old_device is not None:
        assert device.id == old_device.id
        assert device.name_by_user == "My Rustatio"
    if server_available:
        entity_id = er.async_get(hass).async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_managed_torrents"
        )
        assert entity_id is not None
        assert _state(hass, entity_id).state == "3"


async def test_entities_expose_expected_aggregates(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
) -> None:
    """Test the public Home Assistant entity states."""
    managed = _state(hass, "sensor.rustatio_managed_torrents")
    assert managed.state == "3"
    assert managed.attributes["torrent_states"] == {
        "running": 1,
        "stopped": 1,
        "idle": 1,
    }
    assert managed.attributes["torrent_sources"] == {
        "watch_folder": 2,
        "manual": 1,
    }

    assert _state(hass, "sensor.rustatio_running_torrents").state == "1"
    assert (
        _state(hass, "sensor.rustatio_torrents_with_tracker_errors").state
        == "1"
    )

    watch = _state(hass, "sensor.rustatio_torrent_files_in_watch_folder")
    assert watch.state == "4"
    assert watch.attributes["loaded_torrent_files"] == 3
    assert watch.attributes["watch_enabled"] is True
    assert watch.attributes["watch_folder"] == "/torrents"
    assert watch.attributes["auto_start"] is False

    upload_rate = _state(hass, "sensor.rustatio_simulated_upload_rate")
    assert float(upload_rate.state) == pytest.approx(12.5)
    assert upload_rate.attributes[ATTR_UNIT_OF_MEASUREMENT] == "kB/s"

    download_rate = _state(hass, "sensor.rustatio_simulated_download_rate")
    assert float(download_rate.state) == pytest.approx(1.0)
    assert download_rate.attributes[ATTR_UNIT_OF_MEASUREMENT] == "kB/s"

    total_size = _state(hass, "sensor.rustatio_total_torrent_size")
    assert float(total_size.state) == pytest.approx(1.5)
    assert total_size.attributes[ATTR_UNIT_OF_MEASUREMENT] == "TB"

    uploaded = _state(hass, "sensor.rustatio_simulated_uploaded")
    assert float(uploaded.state) == pytest.approx(2.0)
    assert uploaded.attributes[ATTR_UNIT_OF_MEASUREMENT] == "GB"

    downloaded = _state(hass, "sensor.rustatio_simulated_downloaded")
    assert float(downloaded.state) == pytest.approx(1.0)
    assert downloaded.attributes[ATTR_UNIT_OF_MEASUREMENT] == "GB"

    connected = _state(hass, "binary_sensor.rustatio_connected")
    assert connected.state == STATE_ON


@pytest.mark.parametrize(
    ("language", "labels"),
    [
        (
            "en",
            (
                "Torrent states",
                "Torrent sources",
                "Loaded torrent files",
                "Folder monitoring enabled",
                "Watch folder",
                "Automatically start torrents",
            ),
        ),
        (
            "fr",
            (
                "États des torrents",
                "Sources des torrents",
                "Fichiers torrent chargés",
                "Surveillance du dossier activée",
                "Dossier surveillé",
                "Démarrage automatique des torrents",
            ),
        ),
    ],
)
async def test_sensor_attribute_labels(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
    language: str,
    labels: tuple[str, ...],
) -> None:
    """Load translated labels for the stable state attribute keys."""
    translations = await async_get_translations(
        hass, language, "entity", integrations={DOMAIN}
    )
    prefix = f"component.{DOMAIN}.entity.sensor."
    expected_keys = [
        "managed_torrents.state_attributes.torrent_states.name",
        "managed_torrents.state_attributes.torrent_sources.name",
        "torrent_files.state_attributes.loaded_torrent_files.name",
        "torrent_files.state_attributes.watch_enabled.name",
        "torrent_files.state_attributes.watch_folder.name",
        "torrent_files.state_attributes.auto_start.name",
    ]
    assert {
        key.removeprefix(prefix): value
        for key, value in translations.items()
        if key.startswith(prefix) and ".state_attributes." in key
    } == dict(zip(expected_keys, labels, strict=True))


async def test_entities_become_unavailable_and_recover(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Test availability behavior when Rustatio disappears and returns."""
    mock_rustatio_api.summaries.side_effect = RustatioConnectionError("offline")

    await setup_rustatio.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert (
        _state(hass, "sensor.rustatio_managed_torrents").state
        == STATE_UNAVAILABLE
    )
    assert _state(hass, "binary_sensor.rustatio_connected").state == STATE_OFF

    mock_rustatio_api.summaries.side_effect = None
    mock_rustatio_api.summaries.return_value = INSTANCE_SUMMARIES

    await setup_rustatio.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert _state(hass, "sensor.rustatio_managed_torrents").state == "3"
    assert _state(hass, "binary_sensor.rustatio_connected").state == STATE_ON


async def test_incomplete_statistics_use_safe_defaults(
    setup_rustatio: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
) -> None:
    """Keep legitimate values and discard invalid statistics."""
    exact_bytes = 2**53 + 1
    mock_rustatio_api.summaries.return_value = [
        {
            "state": None,
            "source": None,
            "trackerError": "",
            "totalSize": exact_bytes,
            "uploaded": float("nan"),
            "downloaded": float("inf"),
            "currentUploadRate": float("nan"),
            "currentDownloadRate": 1.5,
        },
        {
            "state": "RUNNING",
            "source": "MANUAL",
            "trackerError": "   ",
            "totalSize": float("-inf"),
            "uploaded": 12.75,
            "downloaded": True,
            "currentUploadRate": 10**400,
            "currentDownloadRate": float("inf"),
        },
        {
            "state": "",
            "source": " ",
            "trackerError": "tracker unreachable",
            "totalSize": "123",
            "uploaded": None,
            "currentUploadRate": 2,
            "currentDownloadRate": "100",
        },
        {
            "isTrackerInvalid": True,
            "currentUploadRate": True,
            "currentDownloadRate": None,
        },
    ]
    mock_rustatio_api.watch_status.return_value = {
        "enabled": None,
        "watch_dir": None,
        "auto_start": None,
        "file_count": float("nan"),
        "loaded_count": 2.0,
    }

    coordinator = setup_rustatio.runtime_data
    await coordinator.async_refresh()

    assert coordinator.last_update_success
    data = coordinator.data
    assert data.managed_torrents == 4
    assert data.running_torrents == 1
    assert data.torrent_states == {"unknown": 3, "running": 1}
    assert data.torrent_sources == {"unknown": 3, "manual": 1}
    assert data.torrents_with_tracker_errors == 2
    assert data.total_torrent_size == exact_bytes
    assert data.uploaded == 12
    assert data.downloaded == 0
    assert data.upload_rate == 2.0
    assert data.download_rate == 1.5
    assert data.watch_folder == ""
    assert not data.watch_enabled
    assert not data.watch_auto_start
    assert data.torrent_files == 0
    assert data.loaded_torrent_files == 2

    mock_rustatio_api.summaries.return_value = [{"currentUploadRate": 1e308}] * 2
    await coordinator.async_refresh()
    assert coordinator.data.upload_rate == 0.0


async def test_polling_auth_failure_starts_reauth(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A rejected token starts reauthentication without disclosing API details."""
    mock_rustatio_api.watch_status.side_effect = RustatioAuthError("private auth detail")
    await setup_rustatio.runtime_data.async_refresh()
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert any(
        flow["context"]["source"] == SOURCE_REAUTH
        and flow["context"]["entry_id"] == setup_rustatio.entry_id
        for flow in flows
    )
    assert "private auth detail" not in caplog.text


async def test_polling_api_error_logs_safe_message(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
    mock_rustatio_api: MockRustatioApi,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Make entities unavailable while keeping server error content out of logs."""
    mock_rustatio_api.summaries.side_effect = RustatioApiError("private server detail")
    await setup_rustatio.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert _state(hass, "sensor.rustatio_managed_torrents").state == STATE_UNAVAILABLE
    assert "Rustatio API request failed" in caplog.text
    assert "private server detail" not in caplog.text


async def test_unload_config_entry(
    hass: HomeAssistant,
    setup_rustatio: MockConfigEntry,
) -> None:
    """Test that the Rustatio config entry unloads cleanly."""
    assert await hass.config_entries.async_unload(setup_rustatio.entry_id)
    await hass.async_block_till_done()

    assert setup_rustatio.state is ConfigEntryState.NOT_LOADED

    # HA may retain restored unavailable states after an entity platform unload.
    # Their presence is therefore not evidence that the config entry failed
    # to unload.
    managed = hass.states.get("sensor.rustatio_managed_torrents")
    if managed is not None:
        assert managed.state == STATE_UNAVAILABLE
        assert managed.attributes.get("restored") is True
