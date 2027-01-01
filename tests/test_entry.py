"""Setup, options, upgrade from 0.1.5, restart and diagnostics."""

import json
from pathlib import Path

import pytest
from homeassistant.core import State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from custom_components.healthsync_ha.diagnostics import async_get_config_entry_diagnostics

from .conftest import DOMAIN, METRIC_UNITS, US_UNITS, WEBHOOK_ID

TRANSLATIONS = json.loads(
    (Path(__file__).parents[1] / "custom_components/healthsync_ha/translations/en.json").read_text()
)


async def test_setup_shows_the_webhook(hass):
    await async_setup_component(hass, "webhook", {})
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    text = TRANSLATIONS["config"]["step"]["user"]["data"]
    assert {str(key) for key in flow["data_schema"].schema} == set(text)

    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"name": " Health "})
    await hass.async_block_till_done()
    entry = result["result"]
    webhook_id = entry.data["webhook_id"]
    assert entry.title == "Health"
    assert entry.data == {"name": "Health", "device_id": "", "webhook_id": webhook_id}
    shown = TRANSLATIONS["config"]["create_entry"]["default"].format(
        **result["description_placeholders"]
    )
    assert webhook_id in shown
    assert f"/api/webhook/{webhook_id}" in shown


async def test_options_show_the_webhook_and_cannot_edit_it(hass, make):
    setup = await make({**US_UNITS, "webhook_id": "typed-over-in-0.1.5"})
    await setup.send(("weight", 100, "lb"), ("distance_daily_total", 1, "mi"))
    flow = await hass.config_entries.options.async_init(setup.entry.entry_id)
    step = TRANSLATIONS["options"]["step"]["init"]
    assert "webhook_id" not in flow["data_schema"].schema
    assert {str(key) for key in flow["data_schema"].schema} == set(step["data"])
    assert WEBHOOK_ID in step["description"].format(**flow["description_placeholders"])

    await hass.config_entries.options.async_configure(flow["flow_id"], METRIC_UNITS)
    await hass.async_block_till_done()
    assert dict(setup.entry.options) == METRIC_UNITS

    # The saved unit applies at once, to the value already on screen.
    assert setup.unit("weight") == "kg"
    assert setup.number("weight") == pytest.approx(45.36, abs=0.01)
    assert setup.unit("distance_daily_total") == "km"
    # The original webhook still delivers; the typed-over one never did.
    await setup.send(("weight", 200, "lb", "2026-12-01T13:00:00Z"))
    assert setup.number("weight") == pytest.approx(90.72, abs=0.01)
    await setup.post({"metric": "weight", "value": 1, "unit": "kg"}, "typed-over-in-0.1.5")
    assert setup.number("weight") == pytest.approx(90.72, abs=0.01)


async def test_hydration_has_one_spelling_of_fluid_ounces(hass, make):
    """Home Assistant treats another spelling as a changed unit and stops statistics."""
    setup = await make(METRIC_UNITS)
    await setup.send(("hydration", 16, "fl oz US"))
    assert setup.unit("hydration") == "L"
    hass.config_entries.async_update_entry(setup.entry, options=US_UNITS)
    await hass.async_block_till_done()
    assert setup.number("hydration") == pytest.approx(16, abs=0.01)
    restored = setup.unit("hydration")
    await setup.send(("hydration", 8, "fl oz US", "2026-12-01T13:00:00Z"))
    assert restored == setup.unit("hydration") == "fl oz US"


async def test_unit_option_beats_the_unit_ha_picked_at_registration(hass, make):
    """HA stores a suggested unit when an entity is first seen and never revisits it."""
    from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

    hass.config.units = US_CUSTOMARY_SYSTEM
    setup = await make(METRIC_UNITS)
    await setup.send(("distance_cycling", 1, "mi"), ("body_temperature", 37, "C"))
    for options, distance, temperature in ((US_UNITS, "mi", "°F"), (METRIC_UNITS, "km", "°C")):
        hass.config_entries.async_update_entry(setup.entry, options=options)
        await hass.async_block_till_done()
        assert setup.unit("distance_cycling") == distance
        assert setup.unit("body_temperature") == temperature

    # A unit the user picks on the entity itself still wins.
    er.async_get(hass).async_update_entity_options(
        setup.entity_id("distance_cycling"), "sensor", {"unit_of_measurement": "m"}
    )
    await hass.config_entries.async_reload(setup.entry.entry_id)
    await hass.async_block_till_done()
    assert setup.unit("distance_cycling") == "m"
    assert setup.number("distance_cycling") == pytest.approx(1609.344)


@pytest.mark.parametrize("options", [{}, {**METRIC_UNITS, "webhook_id": "typed-over"}])
async def test_entry_from_0_1_5_keeps_entities_and_webhook(
    hass, hass_client_no_auth, caplog, options
):
    await async_setup_component(hass, "http", {})
    await async_setup_component(hass, "webhook", {})
    data = {"name": "Health", "device_id": "", "webhook_id": WEBHOOK_ID}
    entry = MockConfigEntry(
        domain=DOMAIN, title="Health", unique_id=WEBHOOK_ID, data=data, options=options
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = {  # metric: (entity ID, state, unit) as 0.1.5 left them
        "weight": ("sensor.health_weight", "80.0", "kg"),
        "steps_daily_total": ("sensor.renamed_by_user", "4000", "count"),
        "body_temperature": ("sensor.health_body_temperature", "36.8", "C"),
        "basal_body_temperature": ("sensor.health_basal_body_temperature", "36.5", "degC"),
        "active_energy_burned_daily_total": ("sensor.health_energy", "450", "kcal"),
        "heart_rate": ("sensor.health_heart_rate", "not a number", "bpm"),
    }
    for metric, (entity_id, _, _) in old.items():
        registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_{metric}",
            suggested_object_id=entity_id.split(".")[1],
            config_entry=entry,
        )
    mock_restore_cache(
        hass,
        [
            State(
                entity_id,
                state,
                {"unit_of_measurement": unit, "last_updated": "2026-11-30T12:00:00+00:00"},
            )
            for entity_id, state, unit in old.values()
        ],
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data == data
    for metric, (entity_id, _, _) in old.items():
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{metric}") == (
            entity_id
        )
    assert float(hass.states.get("sensor.renamed_by_user").state) == 4000
    assert hass.states.get("sensor.renamed_by_user").attributes["state_class"] == "total"
    assert hass.states.get("sensor.health_heart_rate").state == "unknown"
    assert hass.states.get("sensor.health_body_temperature").attributes["unit_of_measurement"] in (
        "°C",
        "°F",
    )
    assert "is not a valid unit" not in caplog.text
    assert "Error" not in caplog.text

    client = await hass_client_no_auth()
    await client.post(
        f"/api/webhook/{WEBHOOK_ID}",
        json=[{"metric": "steps_daily_total", "value": 4100, "timestamp": "2026-11-30T13:00:00Z"}],
    )
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.renamed_by_user").state) == 4100
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == len(old)


async def test_restored_state_beats_an_older_batch(hass, make):
    setup = await make()
    await setup.send(("heart_rate", 70, "bpm", "2026-12-01T12:00:00Z"))
    assert await hass.config_entries.async_reload(setup.entry.entry_id)
    await hass.async_block_till_done()
    assert setup.number("heart_rate") == 70
    await setup.send(("heart_rate", 50, "bpm", "2026-12-01T11:00:00Z"))
    assert setup.number("heart_rate") == 70


async def test_unload_removes_the_webhook(hass, make):
    setup = await make()
    await setup.send(("heart_rate", 70, "bpm"))
    assert await hass.config_entries.async_unload(setup.entry.entry_id)
    await setup.send(("heart_rate", 80, "bpm", "2026-12-01T13:00:00Z"))
    assert setup.state("heart_rate").state == "unavailable"
    assert await hass.config_entries.async_setup(setup.entry.entry_id)
    await hass.async_block_till_done()
    assert setup.number("heart_rate") == 70


async def test_device_covers_both_platforms(hass, make):
    setup = await make()
    await setup.send(("heart_rate", 70, "bpm"))
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), setup.entry.entry_id)
    assert device.identifiers == {(DOMAIN, setup.entry.entry_id)}
    assert device.model == "PocketSync"
    assert "iOS" not in f"{device.model}{device.manufacturer}{device.sw_version}"


async def test_diagnostics_hold_no_secrets_or_readings(hass, make):
    setup = await make({**METRIC_UNITS, "webhook_id": WEBHOOK_ID})
    await setup.send(("heart_rate", 7654, "bpm"))
    text = json.dumps(await async_get_config_entry_diagnostics(hass, setup.entry))
    assert "heart_rate" in text
    assert WEBHOOK_ID not in text
    assert "7654" not in text
    assert "phone" not in text
    assert setup.entry.title not in text
