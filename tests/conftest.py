"""Shared helpers."""

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

# Imported before the harness adds its own folder of the same name.
import custom_components  # noqa: F401

DOMAIN = "healthsync_ha"
WEBHOOK_ID = "secret-webhook-id"
NOON = "2026-12-01T12:00:00Z"
METRIC_UNITS = {
    "weight_unit": "kg",
    "distance_unit": "km",
    "temperature_unit": "degC",
    "energy_unit": "kJ",
    "hydration_unit": "L",
}
US_UNITS = {
    "weight_unit": "lb",
    "distance_unit": "mi",
    "temperature_unit": "degF",
    "energy_unit": "kcal",
    "hydration_unit": "fl_oz",
}


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def mock_bluetooth_adapters():
    """Avoid the harness's bluetooth dependency."""
    yield


def sample(metric, value, unit, timestamp=NOON, device="phone"):
    return {
        "metric": metric,
        "value": value,
        "unit": unit,
        "timestamp": timestamp,
        "device": device,
    }


class Setup:
    """A loaded config entry and a client for its webhook."""

    def __init__(self, hass, entry, client):
        self.hass, self.entry, self.client = hass, entry, client

    async def post(self, body, webhook_id=WEBHOOK_ID):
        response = await self.client.post(f"/api/webhook/{webhook_id}", json=body)
        await self.hass.async_block_till_done()
        return response.status

    async def send(self, *samples):
        """Post (metric, value, unit[, timestamp]) tuples as one batch."""
        return await self.post([sample(*item) for item in samples])

    def entity_id(self, metric):
        return er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{self.entry.entry_id}_{metric}"
        )

    def state(self, metric):
        entity_id = self.entity_id(metric)
        return self.hass.states.get(entity_id) if entity_id else None

    def number(self, metric):
        return float(self.state(metric).state)

    def unit(self, metric):
        return self.state(metric).attributes["unit_of_measurement"]


@pytest.fixture
def make(hass, hass_client_no_auth):
    """Load an entry as 0.1.5 stored it, with the given options."""

    async def _make(options=METRIC_UNITS):
        await async_setup_component(hass, "http", {})
        await async_setup_component(hass, "webhook", {})
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Health",
            unique_id=WEBHOOK_ID,
            data={"name": "Health", "device_id": "", "webhook_id": WEBHOOK_ID},
            options=options,
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return Setup(hass, entry, await hass_client_no_auth())

    return _make
