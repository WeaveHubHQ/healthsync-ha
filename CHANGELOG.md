# Changelog
All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Added
- Pending

### Changed
- Pending

### Fixed
- Pending

## [0.2.0] - 2027-01-01
HealthSync HA is now **PocketSync**, for iPhone (Apple Health) and Android (Health Connect). The domain, entity IDs, unique IDs and webhooks are unchanged.

### Check after updating
- **Some sensors change unit**, because the unit options now apply to all of them. They follow the options of the entry, which were filled in from your Home Assistant unit system: kg, km, °C and kJ on a metric system. If you want kcal, set it under **Configure**.
  - Distance option: `distance`, `distance_daily_total`, `distance_walking_running_daily_total`, `distance_cycling_daily_total`, `workout_distance_*`.
  - Energy option: `total_energy_burned`, `active_energy_burned_daily_total`, `basal_energy_burned_daily_total`, `workout_energy_*`.
  - Temperature option: `body_temperature` (was `C`), `basal_body_temperature` (was `degC` or `degF`, now `°C` or `°F`).
  - If the distance option differs from your Home Assistant unit system, `distance_walking_running` and `distance_cycling` now show the option's unit too.
- Automations that compare one of these sensors with a fixed number need the new unit.
- **Statistics repair:** two sensors can raise Home Assistant's "unit has changed" repair, and only if something other than the app sends them. Choose to update the unit of the old statistics.
  - `basal_body_temperature`, if it was sent in °C before (the app's own readings were always dropped).
  - `hydration`, if it is sent in litres while the option is fl oz: the unit is now `fl oz US`, as the app sends it, instead of `fl oz`.
- As before, switching the hydration option between L and fl oz raises that repair as well, because Home Assistant cannot convert this spelling of fluid ounces.
- `workout_distance_*`, `workout_energy_*`, `distance_walking_running` and `distance_cycling` already had statistics too, and Home Assistant converts those itself. The other sensors above had none.
- Home Assistant 2024.12 or newer is required.

### Added
- Long-term statistics for every metric the apps send: daily totals (state class `total`, reset at local midnight), sleep, body temperature, total energy, basal metabolic rate, distance, elevation, exercise time, swimming, RMSSD heart rate variability and all workouts.
- The webhook ID and URL are shown after setup and under **Configure**.
- English texts for the setup and options forms.
- Support for the `{"samples":[...]}` payload format.
- Brand icons.
- Tests, run on the oldest supported and a current Home Assistant version, plus hassfest and HACS validation.

### Changed
- The webhook ID can no longer be edited in the options. Editing it never had an effect; the original ID keeps working.
- The log never contains health values or the webhook ID, and repeated problems with a metric are logged once. Diagnostics no longer contain readings or the entry's name.
- The unit options take precedence over Home Assistant's unit system. A unit set on an entity itself still wins.

### Fixed
- `basal_body_temperature` from the app was always dropped.
- Real but unusual readings were dropped, such as a heart rate of 28, 101,000 steps in a day or a six hour workout. Only impossible values are ignored now.
- An older sample could replace a newer one, after a restart or when a timestamp had no time zone. A sample dated in the future no longer blocks later ones.
- The webhook notification no longer comes back on every restart.

## [0.1.3] - 2025-12-01
### Added
- None

### Changed
- None

### Fixed
- CI/CD workflow paths updated from old `apple_healthkit` to `healthsync_ha` directory name
- NameError in config_flow.py where `opts` variable was used before definition
- GitHub Actions release workflow now correctly references the healthsync_ha manifest path
## [0.1.2] - 2024-12-01
### Added
- HACS metadata and root README.

### Changed
- Align integration folder with domain for HACS compatibility (healthsync_ha).

### Fixed
- None.
## [0.1.1] - 2024-12-01
### Added
- Initial Apple HealthKit Bridge integration skeleton, webhook handler, sensors, and CI syntax check.

### Changed
- Nothing yet.

### Fixed
- Nothing yet.
