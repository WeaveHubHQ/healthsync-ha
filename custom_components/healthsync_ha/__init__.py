"""PocketSync (formerly HealthSync HA): health data from iPhone and Android."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_WEBHOOK_ID, DEFAULT_OPTIONS_METRIC, PLATFORMS
from .webhook import AppleHealthManager

type PocketSyncConfigEntry = ConfigEntry[AppleHealthManager]


async def async_setup_entry(hass: HomeAssistant, entry: PocketSyncConfigEntry) -> bool:
    """Set up PocketSync from a config entry."""
    manager = AppleHealthManager(hass, entry.entry_id, {**DEFAULT_OPTIONS_METRIC, **entry.options})
    entry.runtime_data = manager
    # Always the ID from setup. Older versions let the options hold another one,
    # which was never registered.
    entry.async_on_unload(manager.register(entry.data[CONF_WEBHOOK_ID]))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(async_update_options))
    return True


async def async_update_options(hass: HomeAssistant, entry: PocketSyncConfigEntry) -> None:
    """Reload the config entry to apply new options."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PocketSyncConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
