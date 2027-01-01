"""Diagnostics support for PocketSync.

People attach these files to public issues, so they hold no readings, no names
and no webhook ID.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import PocketSyncConfigEntry
from .const import DEFAULT_OPTIONS_METRIC


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PocketSyncConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    metrics = entry.runtime_data.metrics
    return {
        "entry": {"entry_id": entry.entry_id, "version": entry.version},
        "options": {key: entry.options.get(key, "N/A") for key in DEFAULT_OPTIONS_METRIC},
        "metrics": {
            name: {
                "unit": state.unit,
                "last_updated": state.last_updated.isoformat(),
                "sample_count": len(state.samples),
                "has_device": state.source_device is not None,
            }
            for name, state in metrics.items()
        },
        "statistics": {"total_metrics": len(metrics)},
    }
