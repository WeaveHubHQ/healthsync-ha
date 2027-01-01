# PocketSync (formerly HealthSync HA)

Receives health data from the **PocketSync** app for iPhone (Apple Health) and Android (Health Connect), or from any other client, over a Home Assistant webhook. Each metric becomes a sensor.

## Setup
1. Install through HACS, or copy `custom_components/healthsync_ha/` into your Home Assistant configuration, and restart.
2. Go to Settings → Devices & services → Add integration → **PocketSync** and choose a name.
3. Copy the webhook ID from the last step into the Home Assistant connection in the app, together with your Home Assistant address. No access token is needed.
4. Use the app's connection test. Sensors appear as data arrives.

The webhook ID is shown again under **Configure**. It cannot be changed; to get a new one, add the integration again. Treat it like a password.

## Units
Under **Configure**, choose units for weight (lb/kg), distance (mi/km), temperature (°F/°C), energy (kcal/kJ) and hydration (fl oz/L). New entries start with your Home Assistant unit system.

The choice applies to every sensor of that kind, daily totals and workouts included. Swimming distance and elevation stay in metres, except the distance of a swimming workout, which follows the distance unit. A unit you set on an entity itself takes precedence.

## Sensors and statistics
- A sensor is created the first time a metric arrives, named like `sensor.<name>_heart_rate`.
- `<metric>_daily_total` is the running total for today. Its state class is `total`, and it resets at midnight in Home Assistant's time zone. Use these for long-term totals and dashboards.
- Every other metric the apps send has the state class `measurement` and shows the latest sample.
- Attributes: `last_updated`, `source_device`, and `min`/`max`/`avg` over the last 10 samples.
- A sample older than the one on screen is ignored.

## Payload
Send one object, or an array of up to 100:
```json
{"metric":"heart_rate","value":72,"unit":"bpm","timestamp":"2026-01-01T12:00:00Z","device":"my-phone"}
```
- `value` must be a number. Impossible values are ignored and logged without the value: negative counts, more than 100 %, a body temperature outside 10–50 °C.
- `timestamp` is ISO 8601. Without an offset it is read as Home Assistant's local time; without a timestamp the time of arrival is used.
- The answer is `200` even if a sample was ignored, so that one bad sample does not block the rest.
- Metrics the integration does not know still become sensors, without statistics.

A `{"samples":[...]}` wrapper with Apple Health style names is also accepted.

## Versioning
Semantic Versioning. Changes are listed in `CHANGELOG.md` in the repository.
