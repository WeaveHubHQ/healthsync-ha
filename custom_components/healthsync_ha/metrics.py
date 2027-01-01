"""What each metric the apps send means to Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTemperature
from homeassistant.util.unit_conversion import (
    BaseUnitConverter,
    DistanceConverter,
    EnergyConverter,
    MassConverter,
    TemperatureConverter,
)

from .const import (
    CONF_DISTANCE_UNIT,
    CONF_ENERGY_UNIT,
    CONF_HYDRATION_UNIT,
    CONF_TEMPERATURE_UNIT,
    CONF_WEIGHT_UNIT,
)

DAILY_TOTAL = "_daily_total"

WEIGHT = {"weight", "lean_body_mass"}
DISTANCE = {"distance", "distance_walking_running", "distance_cycling"}
# Lengths nobody reads in miles or kilometres. They stay in metres.
METRES = {"distance_swimming", "elevation_gained"}
ENERGY = {"active_energy_burned", "basal_energy_burned", "total_energy_burned"}
TEMPERATURE = {"basal_body_temperature", "body_temperature"}
DURATION = {"apple_exercise_time", "exercise_time"}
PERCENT = {"oxygen_saturation", "body_fat_percentage"}
OTHER_MEASUREMENTS = PERCENT | {
    "basal_metabolic_rate",
    "blood_glucose",
    "blood_pressure_diastolic",
    "blood_pressure_systolic",
    "bmi",
    "body_mass_index",
    "environmental_sound_exposure",
    "flights_climbed",
    "heart_rate",
    "heart_rate_variability",
    "heart_rate_variability_rmssd",
    "heart_rate_variability_sdnn",
    "hydration",
    "nike_fuel",
    "respiratory_rate",
    "resting_heart_rate",
    "step_count",
    "steps",
    "swimming_stroke_count",
    "vo2_max",
}
TEST_METRICS = {"connectivity_test", "test_connection"}

# Spellings the apps and the options use for Home Assistant's own units.
UNIT_ALIASES = {
    "C": UnitOfTemperature.CELSIUS,
    "degC": UnitOfTemperature.CELSIUS,
    "F": UnitOfTemperature.FAHRENHEIT,
    "degF": UnitOfTemperature.FAHRENHEIT,
}


def base_metric(metric: str) -> str:
    """Return the metric a daily total adds up, or the metric itself."""
    return metric.removesuffix(DAILY_TOTAL)


def _unit_preference(metric: str) -> tuple[str, type[BaseUnitConverter]] | None:
    """Return the unit option that applies to a metric, and its converter."""
    base = base_metric(metric)
    if base in WEIGHT:
        return CONF_WEIGHT_UNIT, MassConverter
    if base in DISTANCE or base.startswith("workout_distance_"):
        return CONF_DISTANCE_UNIT, DistanceConverter
    if base in ENERGY or base.startswith("workout_energy_"):
        return CONF_ENERGY_UNIT, EnergyConverter
    if base in TEMPERATURE:
        return CONF_TEMPERATURE_UNIT, TemperatureConverter
    return None


def device_class(metric: str) -> SensorDeviceClass | None:
    """Return the device class for a metric."""
    base = base_metric(metric)
    if base in METRES:
        return SensorDeviceClass.DISTANCE
    if base in DURATION or base.startswith(("sleep_", "workout_duration_")):
        return SensorDeviceClass.DURATION
    match _unit_preference(metric):
        case (option, _) if option == CONF_WEIGHT_UNIT:
            return SensorDeviceClass.WEIGHT
        case (option, _) if option == CONF_DISTANCE_UNIT:
            return SensorDeviceClass.DISTANCE
        case (option, _) if option == CONF_TEMPERATURE_UNIT:
            return SensorDeviceClass.TEMPERATURE
        # Home Assistant allows the energy class on totals only, not on single samples.
        case (option, _) if option == CONF_ENERGY_UNIT and metric.endswith(DAILY_TOTAL):
            return SensorDeviceClass.ENERGY
    return None


def state_class(metric: str) -> SensorStateClass | None:
    """Return the state class for a metric, None if it is not one we know."""
    if metric.endswith(DAILY_TOTAL):
        # Not TOTAL_INCREASING: the phone can revise today's total down.
        return SensorStateClass.TOTAL
    if (
        metric in OTHER_MEASUREMENTS
        or metric.startswith("workout_")
        or device_class(metric)
        or _unit_preference(metric)
    ):
        return SensorStateClass.MEASUREMENT
    return None


def is_known(metric: str) -> bool:
    """Return whether this is a metric the apps are known to send."""
    return metric in TEST_METRICS or state_class(base_metric(metric)) is not None


def preferred_unit(metric: str, options: Mapping[str, Any]) -> str | None:
    """Return the unit the user chose for a metric, if an option covers it."""
    if (preference := _unit_preference(metric)) is None:
        return None
    unit = options.get(preference[0])
    return UNIT_ALIASES.get(unit, unit)


def convert(metric: str, value: float, unit: str, options: Mapping[str, Any]) -> tuple[float, str]:
    """Convert a value to the unit the user chose."""
    if metric == "hydration":
        # Kept in the apps' own spelling of fluid ounces: changing the unit would
        # break the statistics Home Assistant already holds.
        target = options.get(CONF_HYDRATION_UNIT)
        if target == "L" and unit in ("fl oz", "fl_oz", "fl oz US"):
            return value * 0.0295735, "L"
        if target == "fl_oz" and unit in ("L", "l"):
            return value / 0.0295735, "fl oz US"
        return value, unit

    if (preference := _unit_preference(metric)) is None:
        return value, unit
    converter = preference[1]
    unit = UNIT_ALIASES.get(unit, unit) if converter is TemperatureConverter else unit
    target = preferred_unit(metric, options)
    if unit == target or not {unit, target} <= converter.VALID_UNITS:
        return value, unit
    return converter.convert(value, unit, target), target
