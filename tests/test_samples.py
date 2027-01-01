"""What the webhook accepts, and what the sensors show for it."""

import logging
from datetime import timedelta

import pytest
from homeassistant.components.sensor import DEVICE_CLASS_STATE_CLASSES, DEVICE_CLASS_UNITS
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.healthsync_ha.validation import value_error

from .conftest import METRIC_UNITS, NOON, US_UNITS, WEBHOOK_ID, sample
from .payloads import ANDROID, IPHONE, UNUSUAL


@pytest.mark.parametrize("options", [METRIC_UNITS, US_UNITS], ids=["metric", "us"])
async def test_every_app_sample_gets_statistics(make, caplog, options):
    setup = await make(options)
    everything = IPHONE + ANDROID
    assert await setup.send(*everything) == 200

    for metric, *_ in everything:
        state = setup.state(metric)
        assert state, metric
        if metric == "connectivity_test":
            continue
        daily = metric.endswith("_daily_total")
        attrs = state.attributes
        assert attrs["state_class"] == ("total" if daily else "measurement"), metric
        assert ("last_reset" in attrs) == daily, metric
        if device_class := attrs.get("device_class"):
            assert attrs["state_class"] in DEVICE_CLASS_STATE_CLASSES[device_class], metric
            assert attrs["unit_of_measurement"] in DEVICE_CLASS_UNITS[device_class], metric
    assert not [
        r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.WARNING and "sensor.health" in r.getMessage()
    ]
    assert "unknown metric" not in caplog.text


@pytest.mark.parametrize(("metric", "value", "unit"), UNUSUAL)
async def test_unusual_readings_are_kept(make, metric, value, unit):
    setup = await make(US_UNITS)
    assert await setup.send((metric, value, unit)) == 200
    assert setup.number(metric) == pytest.approx(value)


@pytest.mark.parametrize(
    ("metric", "value", "unit"),
    [
        ("heart_rate", True, "bpm"),
        ("heart_rate", "72", "bpm"),
        ("heart_rate", None, "bpm"),
        ("heart_rate", {"a": 1}, "bpm"),
        ("heart_rate", 1e300, "bpm"),
        ("heart_rate", -1, "bpm"),
        ("steps_daily_total", -1, "count"),
        ("workout_distance_running", -1, "mi"),
        ("oxygen_saturation", 101, "%"),
        ("body_fat_percentage", 101, "%"),
        ("basal_body_temperature", 97.7, "degC"),
        ("body_temperature", 36.8, "degF"),
    ],
)
async def test_impossible_sample_does_not_cost_the_batch(make, metric, value, unit):
    """A non-2xx answer would make the apps resend the same batch forever."""
    setup = await make()
    assert await setup.send((metric, value, unit), ("weight", 80, "kg")) == 200
    assert setup.state(metric) is None
    assert setup.number("weight") == 80


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), 10**400])
def test_not_finite_is_refused(value):
    """Checked here because newer Home Assistant versions refuse such JSON themselves."""
    assert value_error("heart_rate", value, "bpm") == "value is not finite"


@pytest.mark.parametrize("value", [-3, 0])
async def test_signed_measurements_may_be_negative(make, value):
    setup = await make()
    await setup.send(
        ("elevation_gained", value, "m"), ("environmental_sound_exposure", value, "dB")
    )
    assert setup.number("elevation_gained") == value
    assert setup.number("environmental_sound_exposure") == value


async def test_log_has_no_health_values_or_webhook_id(make, caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.healthsync_ha")
    setup = await make()
    await setup.send(
        ("heart_rate", 7654321, "bpm"),
        ("heart_rate", -7654321, "bpm"),
        ("weight", "7654321", "kg"),
        ("something_new", 7654321, "x"),
    )
    await setup.post({"metric": "heart_rate", "value": 7654321})
    await setup.hass.config_entries.async_reload(setup.entry.entry_id)
    ours = "\n".join(
        r.getMessage() for r in caplog.records if r.name.startswith("custom_components.")
    )
    assert "heart_rate" in ours
    assert "negative" in ours
    assert "7654321" not in ours
    assert "phone" not in ours
    assert WEBHOOK_ID not in ours


async def test_unknown_metric_is_kept_and_warned_about_once(make, caplog):
    setup = await make()
    for value in (1, 2, 3):
        await setup.send(("something_new", value, "x"))
    assert setup.number("something_new") == 3
    warnings = [r.getMessage() for r in caplog.records if "unknown metric" in r.getMessage()]
    assert len(warnings) == 1 and "something_new" in warnings[0]


METRIC_VALUES = [
    ("weight", 100, "lb", 45.359237, "kg"),
    ("distance", 1, "mi", 1.609344, "km"),
    ("distance_daily_total", 1, "mi", 1.609344, "km"),
    ("distance_walking_running_daily_total", 1, "mi", 1.609344, "km"),
    ("workout_distance_running", 1, "mi", 1.609344, "km"),
    ("workout_energy_running", 10, "kcal", 41.84, "kJ"),
    ("active_energy_burned", 10, "kcal", 41.84, "kJ"),
    ("active_energy_burned_daily_total", 10, "kcal", 41.84, "kJ"),
    ("total_energy_burned", 10, "kcal", 41.84, "kJ"),
    ("basal_body_temperature", 98.6, "degF", 37, "°C"),
    ("body_temperature", 37, "C", 37, "°C"),
    ("distance_swimming", 400, "m", 400, "m"),
    ("distance_swimming_daily_total", 400, "m", 400, "m"),
    ("elevation_gained", 12, "m", 12, "m"),
    ("hydration", 10, "fl oz US", 0.295735, "L"),
]
US_VALUES = [
    ("weight", 100, "lb", 100, "lb"),
    ("distance_daily_total", 1, "mi", 1, "mi"),
    ("active_energy_burned_daily_total", 10, "kcal", 10, "kcal"),
    ("basal_body_temperature", 98.6, "degF", 98.6, "°F"),
    ("body_temperature", 37, "C", 98.6, "°F"),
    ("distance_swimming", 400, "m", 400, "m"),
    ("elevation_gained", 12, "m", 12, "m"),
]


@pytest.mark.parametrize("system", [METRIC_SYSTEM, US_CUSTOMARY_SYSTEM], ids=["ha-metric", "ha-us"])
@pytest.mark.parametrize(
    ("options", "expected"), [(METRIC_UNITS, METRIC_VALUES), (US_UNITS, US_VALUES)], ids=["m", "us"]
)
async def test_unit_options_win_over_ha_unit_system(hass, make, system, options, expected):
    hass.config.units = system
    setup = await make(options)
    await setup.send(*[row[:3] for row in expected])
    for metric, _, _, value, unit in expected:
        assert setup.unit(metric) == unit, metric
        assert setup.number(metric) == pytest.approx(value, rel=1e-4), metric


async def test_daily_total_resets_at_local_midnight(hass, make):
    await hass.config.async_set_time_zone("America/New_York")
    setup = await make()
    # 03:30 UTC on the 2nd is still the 1st in New York.
    await setup.send(("steps_daily_total", 9000, "count", "2026-12-02T03:30:00Z"))
    first = setup.state("steps_daily_total").attributes["last_reset"]
    assert dt_util.parse_datetime(first) == dt_util.parse_datetime("2026-12-01T00:00:00-05:00")
    await setup.send(("steps_daily_total", 5, "count", "2026-12-02T05:30:00Z"))
    second = setup.state("steps_daily_total").attributes["last_reset"]
    assert dt_util.parse_datetime(second) == dt_util.parse_datetime("2026-12-02T00:00:00-05:00")


@pytest.mark.parametrize(
    "older", ["2026-12-01T11:59:59.999Z", "2026-12-01T11:00:00", "2026-12-01T12:30:00+01:00"]
)
async def test_older_sample_does_not_replace_newer(hass, make, older):
    await hass.config.async_set_time_zone("UTC")
    setup = await make()
    await setup.send(("heart_rate", 70, "bpm", NOON), ("heart_rate", 99, "bpm", older))
    assert setup.number("heart_rate") == 70
    await setup.send(("heart_rate", 71, "bpm", "2026-12-01T12:00:00.123456789Z"))
    assert setup.number("heart_rate") == 71


async def test_future_sample_does_not_freeze_the_sensor(make):
    setup = await make()
    future = (dt_util.utcnow() + timedelta(days=3650)).isoformat()
    await setup.send(("heart_rate", 70, "bpm", future))
    now = (dt_util.utcnow() + timedelta(seconds=1)).isoformat()
    await setup.send(("heart_rate", 71, "bpm", now))
    assert setup.number("heart_rate") == 71


async def test_samples_wrapper_still_works(hass, make):
    await hass.config.async_set_time_zone("UTC")
    setup = await make()
    start, end = "2026-12-01T10:00:00", "2026-12-01T11:00:00.500Z"
    samples = [
        {"metric": "heartRate", "value": 64, "unit": "count/min", "end_date": end},
        {"metric": "steps", "value": 5, "unit": "count", "end_date": end},
        {"metric": "steps", "value": 900, "unit": "count", "end_date": end, "daily_total": True},
        {
            "metric": "distanceWalkingRunning",
            "value": 1500,
            "unit": "m",
            "end_date": end,
            "daily_total": True,
        },
        {"metric": "sleep", "value": 30, "unit": "min", "end_date": end, "sleep_stage": "awake"},
        {"metric": "sleep", "value": 30, "unit": "min", "end_date": end, "sleep_stage": 3},
        {
            "metric": "workouts",
            "value": 10,
            "start_date": start,
            "end_date": end,
            "workout_type": "functionalStrengthTraining",
        },
        {"metric": "workouts", "value": 10, "workout_type": ["x"]},
        "not a sample",
    ]
    assert await setup.post({"samples": samples}) == 200
    assert setup.number("heart_rate") == 64
    assert setup.state("steps") is None
    assert setup.number("steps_daily_total") == 900
    assert setup.number("distance_walking_running_daily_total") == 1.5
    assert setup.number("sleep_awake") == 30
    assert setup.number("workout_energy_functional_strength") == pytest.approx(41.84)
    assert setup.number("workout_duration_functional_strength") == 3600.5


async def test_malformed_requests_are_refused(make):
    setup = await make()
    response = await setup.client.post(f"/api/webhook/{WEBHOOK_ID}", data="{nope")
    assert response.status == 400
    assert await setup.post([sample("heart_rate", 70, "bpm")] * 101) == 413
