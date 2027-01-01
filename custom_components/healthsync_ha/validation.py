"""Validation of incoming samples.

Reasons returned here are logged, so they never contain the value.
"""

from __future__ import annotations

from typing import Any

from homeassistant.const import UnitOfTemperature
from homeassistant.util.unit_conversion import TemperatureConverter

from .metrics import PERCENT, TEMPERATURE, UNIT_ALIASES, base_metric, is_known

# Anything larger is not a reading, and could overflow in a unit conversion.
MAX_MAGNITUDE = 1e15
# Body temperatures outside this are a mislabelled unit, not a person.
BODY_TEMPERATURE_CELSIUS = (10, 50)
SIGNED = {"elevation_gained", "environmental_sound_exposure"}


def value_error(metric: str, value: Any, unit: str) -> str | None:
    """Return why a value cannot be a reading of this metric, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "value is not a number"
    if not abs(value) <= MAX_MAGNITUDE:  # also true for NaN
        return "value is not finite"

    base = base_metric(metric)
    if base in TEMPERATURE:
        unit = UNIT_ALIASES.get(unit, unit)
        if unit in TemperatureConverter.VALID_UNITS:
            low, high = BODY_TEMPERATURE_CELSIUS
            celsius = TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
            if not low <= celsius <= high:
                return "value is not a possible body temperature in this unit"
    elif value < 0 and base not in SIGNED and is_known(metric):
        return "value is negative"
    elif value > 100 and base in PERCENT:
        return "value is over 100 percent"
    return None


def sample_error(metric: Any, unit: str, payload: dict[str, Any]) -> str | None:
    """Return why a sample cannot be used, or None."""
    if not isinstance(metric, str) or not metric:
        return "missing metric name"
    if len(metric) > 100:
        return "metric name is too long"
    if "value" in payload and (error := value_error(metric, payload["value"], unit)):
        return error
    timestamp = payload.get("timestamp")
    if timestamp and not isinstance(timestamp, str):
        return "timestamp is not a string"
    return None
