# PocketSync for Home Assistant

Formerly **HealthSync HA**.

Home Assistant custom integration that receives health data from the PocketSync app over a webhook and shows each metric as a sensor. The app runs on iPhone (Apple Health) and Android (Health Connect). The integration's domain is still `healthsync_ha`, so existing entities and automations keep working.

Requires Home Assistant 2024.12 or newer.

## Setup

### HACS (recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=WeaveHubHQ&repository=healthsync-ha)

1. In HACS → Integrations → Custom repositories, add `https://github.com/WeaveHubHQ/healthsync-ha` as type **Integration**.
2. Install the integration and restart Home Assistant.
3. Go to Settings → Devices & services → Add integration → **PocketSync**.
4. Enter your Home Assistant address and the webhook ID it shows in the PocketSync app. You can see the ID again under **Configure**.

Treat the webhook ID like a password: anyone who has it can send data to these sensors.

### Manual
Copy `custom_components/healthsync_ha/` into the `custom_components` folder of your Home Assistant configuration, then continue from the restart in step 2.

Payload format, units and statistics are described in the [integration README](custom_components/healthsync_ha/README.md).

## Lovelace fitness cards (optional)
- Pair this integration with the Fitness Cards bundle for Apple Health-style dashboards: https://github.com/WeaveHubHQ/healthsync-ha-cards
- Cards cover activity, vitals, sleep, body metrics, workouts, and overview with presets and auto-detect.
- Example YAML (replace with your entities):
  ```yaml
  - type: custom:fitness-overview-card
    period: 7d
    history: true
    primary_metrics:
      - preset: active_energy
        entity: sensor.health_active_energy_burned_daily_total
      - preset: steps
        entity: sensor.health_steps_daily_total
      - preset: distance_walk_run
        entity: sensor.health_distance_walking_running_daily_total
      - preset: weight
        entity: sensor.health_weight
    secondary_metrics:
      - preset: heart_rate
        entity: sensor.health_heart_rate
      - preset: spo2
        entity: sensor.health_oxygen_saturation
      - preset: body_fat_percentage
        entity: sensor.health_body_fat_percentage
  ```

## Contributions

We welcome all contributions. Please fork the repository if you would like to contribute.

Come see our other apps and integrations at [WeaveHub](https://weavehub.app).
