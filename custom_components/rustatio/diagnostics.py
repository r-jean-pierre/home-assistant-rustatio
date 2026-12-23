"""Privacy-preserving diagnostics for Rustatio."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from . import RustatioConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RustatioConfigEntry
) -> dict[str, object]:
    """Return only explicitly selected counters and status flags."""
    if entry.state is not ConfigEntryState.LOADED:
        return {"loaded": False}

    coordinator = entry.runtime_data
    result: dict[str, object] = {
        "loaded": True,
        "last_update_success": coordinator.last_update_success,
    }
    if coordinator.last_update_success:
        data = coordinator.data
        result["statistics"] = {
            "managed_torrents": data.managed_torrents,
            "running_torrents": data.running_torrents,
            "torrents_with_tracker_errors": data.torrents_with_tracker_errors,
            "watch_enabled": data.watch_enabled,
            "watch_auto_start": data.watch_auto_start,
            "torrent_files": data.torrent_files,
            "loaded_torrent_files": data.loaded_torrent_files,
        }
    return result
