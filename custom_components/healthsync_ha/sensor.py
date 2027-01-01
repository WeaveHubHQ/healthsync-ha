"""Sensor platform for PocketSync."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    DEVICE_CLASS_UNITS,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from . import PocketSyncConfigEntry
from .const import (
    DEFAULT_METRIC_UNITS,
    DOMAIN,
    signal_metric_update,
    signal_new_metric,
)
from .metrics import base_metric, convert, device_class, preferred_unit, state_class
from .timestamps import parse_timestamp
from .webhook import AppleHealthManager, MetricState


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PocketSyncConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensors for a config entry."""
    manager = entry.runtime_data

    entity_registry = er.async_get(hass)
    known_metrics = set(manager.metrics)
    prefix = f"{entry.entry_id}_"
    for er_entry in er.async_entries_for_config_entry(entity_registry, entry.entry_id):
        if er_entry.domain != "sensor":
            continue
        unique_id = er_entry.unique_id or ""
        if unique_id.startswith(prefix):
            metric = unique_id[len(prefix) :]
            if metric:
                known_metrics.add(metric)
                # Home Assistant keeps the unit it suggested when it first saw the
                # entity. Without this a changed unit option would not show. A unit
                # the user set on the entity itself is stored apart and still wins.
                unit = preferred_unit(metric, manager.options)
                suggested = er_entry.options.get("sensor.private", {})
                if (
                    unit
                    and device_class(metric)
                    and suggested.get("suggested_unit_of_measurement") != unit
                ):
                    entity_registry.async_update_entity_options(
                        er_entry.entity_id,
                        "sensor.private",
                        {"suggested_unit_of_measurement": unit},
                    )

    entities = [AppleHealthMetricSensor(entry, manager, metric) for metric in sorted(known_metrics)]
    async_add_entities(entities)

    added_metrics = set(known_metrics)

    @callback
    def _add_metric(metric: str) -> None:
        if metric in added_metrics:
            return
        added_metrics.add(metric)
        async_add_entities([AppleHealthMetricSensor(entry, manager, metric)])

    entry.async_on_unload(
        async_dispatcher_connect(hass, signal_new_metric(entry.entry_id), _add_metric)
    )


class AppleHealthMetricSensor(SensorEntity, RestoreEntity):
    """A sensor representing a single health metric."""

    _attr_should_poll = False

    def __init__(
        self, entry: PocketSyncConfigEntry, manager: AppleHealthManager, metric: str
    ) -> None:
        self.entry = entry
        self.manager = manager
        self.metric = metric
        self._attr_unique_id = f"{entry.entry_id}_{metric}"
        friendly_metric = metric.replace("_", " ").title()
        self._attr_name = f"{entry.title} {friendly_metric}"
        self._unit = preferred_unit(metric, manager.options) or DEFAULT_METRIC_UNITS.get(metric)
        self._attr_state_class = state_class(metric)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="WeaveHub",
            model="PocketSync",
            sw_version=None,  # clears the made-up version older releases stored
        )

    async def async_added_to_hass(self) -> None:
        """Register dispatcher callbacks."""
        # Listen for metric-specific updates (more efficient than global signal)
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_metric_update(self.entry.entry_id, self.metric),
                self.async_write_ha_state,
            )
        )

        # Restore last known state so HA doesn't show "unknown" after restarts/idle.
        restored = await self._async_restored_state()
        current = self._state
        # A batch can arrive before this runs, and can hold older samples.
        if restored and (current is None or restored.last_updated > current.last_updated):
            self.manager.metrics[self.metric] = restored

    async def _async_restored_state(self) -> MetricState | None:
        """Return the state from before the restart, in the units chosen now."""
        if (last_state := await self.async_get_last_state()) is None:
            return None
        try:
            value = float(last_state.state)
        except ValueError:  # unknown, unavailable
            return None
        if not math.isfinite(value):
            return None
        attributes = last_state.attributes
        value, unit = convert(
            self.metric,
            value,
            attributes.get("unit_of_measurement") or self._unit or "",
            self.manager.options,
        )
        now = dt_util.utcnow()
        restored = MetricState(
            value=value,
            unit=unit,
            last_updated=min(parse_timestamp(attributes.get("last_updated")) or now, now),
            source_device=attributes.get("source_device"),
        )
        restored.samples.append(value)
        return restored

    @property
    def available(self) -> bool:
        """Entity is always available - we show last known value even if no recent data."""
        return True

    @property
    def native_value(self) -> Any:
        state = self._state
        return None if state is None else state.value

    @property
    def native_unit_of_measurement(self) -> str | None:
        state = self._state
        return state.unit if state else self._unit

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._state
        return state.as_attributes() if state else {}

    @property
    def device_class(self) -> SensorDeviceClass | None:
        """Return the device class, if the unit that was sent allows it."""
        wanted = device_class(self.metric)
        if wanted and self.native_unit_of_measurement not in DEVICE_CLASS_UNITS[wanted]:
            return None
        return wanted

    @property
    def suggested_unit_of_measurement(self) -> str | None:
        """Keep the unit from the options instead of Home Assistant's unit system."""
        return self.native_unit_of_measurement if self.device_class else None

    @property
    def last_reset(self) -> datetime | None:
        """Return the local midnight a daily total started from."""
        if self.state_class != SensorStateClass.TOTAL or (state := self._state) is None:
            return None
        return dt_util.start_of_local_day(dt_util.as_local(state.last_updated))

    @property
    def icon(self) -> str | None:
        """Return the icon for this sensor."""
        icon_map = {
            "heart_rate": "mdi:heart-pulse",
            "resting_heart_rate": "mdi:heart",
            "heart_rate_variability_sdnn": "mdi:heart-flash",
            "respiratory_rate": "mdi:lungs",
            "vo2_max": "mdi:run",
            "blood_glucose": "mdi:diabetes",
            "weight": "mdi:scale-bathroom",
            "oxygen_saturation": "mdi:water-percent",
            "active_energy_burned": "mdi:fire",
            "basal_energy_burned": "mdi:fire-circle",
            "distance_walking_running": "mdi:walk",
            "distance_cycling": "mdi:bike",
            "flights_climbed": "mdi:stairs-up",
            "body_fat_percentage": "mdi:percent",
            "lean_body_mass": "mdi:human",
            "bmi": "mdi:human-male-height",
            "basal_body_temperature": "mdi:thermometer",
            "hydration": "mdi:cup-water",
            "environmental_sound_exposure": "mdi:volume-high",
            "blood_pressure_systolic": "mdi:heart-cog",
            "blood_pressure_diastolic": "mdi:heart-cog",
            "steps": "mdi:shoe-print",
        }
        return icon_map.get(self.metric)

    @property
    def suggested_display_precision(self) -> int | None:
        """Return the suggested display precision for this sensor."""
        metric = base_metric(self.metric)
        # No decimals for counts
        if metric in ("steps", "flights_climbed"):
            return 0
        # One decimal for most measurements
        if metric in (
            "heart_rate",
            "resting_heart_rate",
            "weight",
            "bmi",
            "basal_body_temperature",
            "body_temperature",
        ):
            return 1
        # Two decimals for precise measurements
        if metric in (
            "distance_walking_running",
            "distance_cycling",
            "body_fat_percentage",
        ):
            return 2
        return None

    @property
    def _state(self) -> MetricState | None:
        return self.manager.metrics.get(self.metric)
