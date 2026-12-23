"""Common Rustatio entity helpers."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_HASSIO
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_BASE_URL, DOMAIN
from .coordinator import RustatioCoordinator
from .url import normalize_base_url


class RustatioEntity(CoordinatorEntity[RustatioCoordinator]):
    """Base entity shared by all Rustatio entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RustatioCoordinator,
        entry_id: str,
    ) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        assert entry is not None
        name = entry.title
        if name == "Rustatio":
            legacy_entries = [
                candidate.entry_id
                for candidate in coordinator.hass.config_entries.async_entries(DOMAIN)
                if candidate.title == name
            ]
            if len(legacy_entries) > 1:
                name = f"Rustatio {legacy_entries.index(entry_id) + 1}"

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name=name,
            manufacturer="r-jean-pierre",
            model="Rustatio Home Assistant integration",
            configuration_url=(
                None
                if entry.source == SOURCE_HASSIO
                else normalize_base_url(entry.data.get(CONF_BASE_URL))
            ),
        )
