"""Rustatio integration for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_HASSIO, ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RustatioApi
from .const import CONF_BASE_URL, CONF_TOKEN, DOMAIN
from .coordinator import RustatioCoordinator

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR)

type RustatioConfigEntry = ConfigEntry[RustatioCoordinator]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RustatioConfigEntry,
) -> bool:
    """Set up Rustatio from a config entry."""
    if entry.source == SOURCE_HASSIO:
        # Clear links created by older versions even if polling now fails.
        registry = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if (
                (DOMAIN, entry.entry_id) in device.identifiers
                and device.configuration_url is not None
            ):
                registry.async_update_device(device.id, configuration_url=None)

    api = RustatioApi(
        async_get_clientsession(hass),
        entry.data[CONF_BASE_URL],
        entry.data.get(CONF_TOKEN),
    )

    coordinator = RustatioCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: RustatioConfigEntry,
) -> bool:
    """Unload a Rustatio config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
