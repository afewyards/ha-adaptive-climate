[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge)](https://github.com/custom-components/hacs)
[![Tests](https://github.com/afewyards/ha-adaptive-climate/workflows/Tests/badge.svg)](https://github.com/afewyards/ha-adaptive-climate/actions/workflows/tests.yml)

<a href="https://www.buymeacoffee.com/afewyards" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/default-orange.png" alt="Buy Me A Coffee" height="41" width="174"></a>

```
 █████╗ ██████╗  █████╗ ██████╗ ████████╗██╗██╗   ██╗███████╗
██╔══██╗██╔══██╗██╔══██╗██╔══██╗╚══██╔══╝██║██║   ██║██╔════╝
███████║██║  ██║███████║██████╔╝   ██║   ██║██║   ██║█████╗
██╔══██║██║  ██║██╔══██║██╔═══╝    ██║   ██║╚██╗ ██╔╝██╔══╝
██║  ██║██████╔╝██║  ██║██║        ██║   ██║ ╚████╔╝ ███████╗
╚═╝  ╚═╝╚═════╝ ╚═╝  ╚═╝╚═╝        ╚═╝   ╚═╝  ╚═══╝  ╚══════╝
 ██████╗██╗     ██╗███╗   ███╗ █████╗ ████████╗███████╗
██╔════╝██║     ██║████╗ ████║██╔══██╗╚══██╔══╝██╔════╝
██║     ██║     ██║██╔████╔██║███████║   ██║   █████╗
██║     ██║     ██║██║╚██╔╝██║██╔══██║   ██║   ██╔══╝
╚██████╗███████╗██║██║ ╚═╝ ██║██║  ██║   ██║   ███████╗
 ╚═════╝╚══════╝╚═╝╚═╝     ╚═╝╚═╝  ╚═╝   ╚═╝   ╚══════╝
```

# Adaptive Climate
## Smart PID Climate Control with Adaptive Learning for Home Assistant

An advanced climate integration featuring PID control with automatic tuning, adaptive learning, multi-zone coordination, and energy optimization. Fork of [HASmartThermostat](https://github.com/ScratMan/HASmartThermostat) with extensive enhancements.

> **Note: This project is currently in active testing and development.**
> While the core functionality is operational, adaptive learning features and multi-zone coordination are being refined based on real-world usage. Please report any issues or unexpected behavior via [GitHub Issues](https://github.com/afewyards/ha-adaptive-climate/issues).

### Key Features

- **5-Term PID Control** - Advanced PID controller (P+I+D+E+F) with proportional-on-measurement, outdoor compensation, and thermal coupling feedforward
- **Adaptive Learning** - Automatically learns thermal characteristics, optimizes PID parameters, weighted cycle learning to prevent premature convergence, and chronic approach detection
- **Physics-Based Initialization** - Initial PID values calculated from zone properties, floor construction, and empirical HVAC data
- **Multi-Zone Coordination** - Central heat source control, mode synchronization, thermal groups, automatic HVAC mode switching, and [zone timing](docs/subsystems/zone-timing.md) for zones that share a pump or heat source
- **Disturbance Handling** - Contact sensors, algorithmic open window detection, humidity-based steam detection (bathrooms)
- **Energy Optimization** - Night setback with predictive pre-heating, outdoor compensation (Ke), setpoint feedforward
- **Actuator Wear Tracking** - Cycle counting with predictive maintenance alerts
- **Comprehensive Monitoring** - Performance sensors, comfort scores, energy tracking, and automated reports

## 📚 Full Documentation

**[Visit the Wiki](https://github.com/afewyards/ha-adaptive-climate/wiki)** for comprehensive documentation including:

- [Installation & Setup](https://github.com/afewyards/ha-adaptive-climate/wiki/Installation-&-Setup) - Detailed installation guide and first-time configuration
- [Configuration Reference](https://github.com/afewyards/ha-adaptive-climate/wiki/Configuration-Reference) - Complete parameter reference
- [PID Control](https://github.com/afewyards/ha-adaptive-climate/wiki/PID-Control) - 5-term PID (P/I/D/E/F), PWM vs valve control
- [Adaptive Learning](https://github.com/afewyards/ha-adaptive-climate/wiki/Adaptive-Learning) - Cycle tracking, learning rules, chronic approach detection
- [Multi-Zone Coordination](https://github.com/afewyards/ha-adaptive-climate/wiki/Multi-Zone-Coordination) - Central controller, thermal groups, auto mode switching
- [Energy Optimization](https://github.com/afewyards/ha-adaptive-climate/wiki/Energy-Optimization) - Night setback, predictive preheat, outdoor compensation
- [Humidity Detection](https://github.com/afewyards/ha-adaptive-climate/wiki/Humidity-Detection) - Bathroom steam detection
- [Troubleshooting](https://github.com/afewyards/ha-adaptive-climate/wiki/Troubleshooting) - Diagnostic checklist and common issues

## Installation

### Install using HACS (Recommended)
1. Go to HACS → Integrations → Three dots menu → Custom repositories
2. Add `https://github.com/afewyards/ha-adaptive-climate` as Integration
3. Click Install on the Adaptive Climate card
4. Restart Home Assistant

### Manual Installation
1. Copy the `custom_components/adaptive_climate` folder to your `<config>/custom_components/` directory
2. Restart Home Assistant

## Companion Lovelace Card

For the best experience, use the [Adaptive Climate Card](https://github.com/afewyards/ha-adaptive-climate-card) — a custom Lovelace card designed specifically for this integration.

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/afewyards/ha-adaptive-climate-card)

## Learning card

The integration ships a small Lovelace card that shows what the system has learned about each zone. A closed room is one sentence (what is off, "Checking a tune from 9 Nov", "Still collecting" or "On track"), a strip of its last 20 cycles (tall is good, short amber is poor) and its confidence. Rooms that miss their targets are listed first and the header counts them.

Click a room to open it: how many of the last cycles were good and why the others failed, how many overshoots came while a room on the floor below was heating (once there is one), undershoot, heating rate, overshoot and settling time against their limits, the current Kp, Ki and Kd (flagged when 1.5× or more away from the physics value), the last gain changes with a "next" line for the tuner, and what is holding back Ki boost or night setback. Only one room is open at a time.

```yaml
type: custom:adaptive-climate-learning-card
title: What the system knows   # optional
entities:                      # optional, defaults to every Adaptive Climate zone
  - climate.kitchen
  - climate.office
```

It is registered automatically when the integration loads; hard-refresh the browser the first time. When `entities` is set, the zones keep that order.

## Control card

A second card changes the heating of every room from one place: per room the target, the preset and on/off, plus a preset for all rooms at once and a vacation switch. Open a room to change its night setback (starts at, lowers by, warm again by) and its own preset temperatures. A change applies at once and survives a restart; "Back to config" drops a room's changes and goes back to the YAML values.

```yaml
type: custom:adaptive-climate-control-card
title: Heating                 # optional
entities:                      # optional, defaults to every Adaptive Climate zone, sorted by name
  - climate.kitchen
  - climate.office
```

Rooms with a fixed night setback `end`, or no night setback in YAML, show it read-only. The services behind the card are described in [zone settings](docs/subsystems/zone-settings.md).

## Heating blocks card

A third card shows on one time axis when each room's valve was open, is open and is expected to open next: three PWM periods back, three ahead, "now" in the middle. Past blocks and the current and next block are solid. Later blocks are hatched: they repeat the current output once per period and only say what happens if demand holds, not what is planned. The row on top counts how many rooms are open at once. Each row ends with the room's current output.

```yaml
type: custom:adaptive-climate-blocks-card
title: Heating blocks          # optional
entities:                      # optional, defaults to every Adaptive Climate zone
  - climate.kitchen
  - climate.office
```

Limit `entities` to one manifold's rooms to see how many valves are open on that pump. A room on a modulating valve (`pwm: 0`) shows its output as a level bar and counts as open from now on while its output is above 0. The time axis uses the longest period among the rooms; a room with a shorter period has no history for the oldest part, which is shaded as no data. History is kept in memory, so after a restart the past starts empty. The card reads the `heating_blocks` attribute described in [state attributes](docs/subsystems/state-attributes.md).

## Quick Start

### Basic Configuration
```yaml
climate:
  - platform: adaptive_climate
    name: Living Room
    heater: switch.heating_living_room
    target_sensor: sensor.temp_living_room
    heating_type: radiator
    area_m2: 20
    min_temp: 7
    max_temp: 28
    target_temp: 20
```

PID values are automatically calculated from `heating_type` and `area_m2`, then refined through adaptive learning. No manual tuning required.

## Configuration Examples

### Multi-Zone with Central Heat Source
```yaml
adaptive_climate:
  house_energy_rating: A+++
  main_heater_switch: switch.boiler
  outdoor_sensor: sensor.outdoor_temp
  weather_entity: weather.home
  sync_modes: true

  # Automatic HVAC mode switching based on outdoor temp
  auto_mode_switching:
    enabled: true
    threshold: 2.0
    forecast_hours: 6

  # Thermal groups define how heat transfers between zones
  thermal_groups:
    - name: "Open Plan Ground Floor"
      zones: [climate.ground_floor, climate.kitchen]
      type: open_plan
      leader: climate.ground_floor

    - name: "Upstairs from Stairwell"
      zones: [climate.upstairs_landing, climate.master_bedroom]
      receives_from: "Open Plan Ground Floor"
      transfer_factor: 0.2
      delay_minutes: 15

climate:
  - platform: adaptive_climate
    name: Ground Floor
    heater: switch.heating_gf
    target_sensor: sensor.temp_gf
    heating_type: floor_hydronic
    area_m2: 28
    window_orientation: south
    floor_construction:
      pipe_spacing_mm: 150
      layers:
        - type: top_floor
          material: ceramic_tile
          thickness_mm: 10
        - type: screed
          material: cement
          thickness_mm: 50

  - platform: adaptive_climate
    name: Kitchen
    heater: switch.heating_kitchen
    target_sensor: sensor.temp_kitchen
    heating_type: radiator
    area_m2: 15
```

### Night Setback with Predictive Pre-Heating
```yaml
climate:
  - platform: adaptive_climate
    name: Bedroom
    heater: switch.heating_bedroom
    target_sensor: sensor.temp_bedroom
    heating_type: radiator
    area_m2: 16
    window_orientation: south

    night_setback:
      start: "22:00"
      delta: 2.0
      recovery_deadline: "07:00"
      preheat_enabled: true  # Learn heating rate and start early
```

With `preheat_enabled`, the system learns your heating rate and starts recovery early to reach target AT the deadline. [Learn more →](https://github.com/afewyards/ha-adaptive-climate/wiki/Energy-Optimization#predictive-pre-heating)

### Graduated Night Setback

Night setback is automatically limited during early learning to protect PID tuning:

| Learning Status | Cycles | Max Setback |
|-----------------|--------|-------------|
| collecting | < 3 | Suppressed |
| collecting | ≥ 3 | 0.5°C |
| stable | - | 1.0°C |
| tuned/optimized | - | Full configured |

This provides valuable calibration data (cooling reveals building envelope, recovery validates heating) while preventing corrupted metrics during initial learning.

**Tip:** Configure night setback early - even with small values, the daily recovery cycles accelerate learning.

### Bathroom with Humidity Detection
```yaml
climate:
  - platform: adaptive_climate
    name: Bathroom
    heater: switch.heating_bathroom
    target_sensor: sensor.temp_bathroom
    humidity_sensor: sensor.humidity_bathroom
    heating_type: radiator
    area_m2: 6
    humidity_spike_threshold: 15  # Pause heating on 15% spike (shower)
```

Detects shower steam and pauses heating to prevent wasted energy. Resumes after humidity stabilizes. [Learn more →](https://github.com/afewyards/ha-adaptive-climate/wiki/Humidity-Detection)

### Cooling/AC Configuration
```yaml
climate:
  - platform: adaptive_climate
    name: Living Room AC
    heater: switch.heating_living
    cooler: switch.ac_living
    target_sensor: sensor.temp_living
    heating_type: forced_air
    area_m2: 25
    hot_tolerance: 0.5
    cold_tolerance: 0.5
```

### Valve Control (0-100%)
```yaml
climate:
  - platform: adaptive_climate
    name: Fan Coil Unit
    demand_switch: switch.fcunit_valve
    target_sensor: sensor.temp_fcunit
    pwm: 0  # Direct valve positioning
    heating_type: forced_air
    area_m2: 20
```

### Floor Construction (Underfloor Heating)
```yaml
climate:
  - platform: adaptive_climate
    name: Living Room UFH
    heater: switch.ufh_living
    target_sensor: sensor.temp_living
    heating_type: floor_hydronic
    area_m2: 32
    floor_construction:
      pipe_spacing_mm: 100
      layers:
        - type: top_floor
          material: hardwood
          thickness_mm: 16
        - type: screed
          material: anhydrite
          thickness_mm: 70
```

Specifying floor construction improves PID initialization by calculating thermal mass from actual materials. Heavier floors get more conservative tuning. [Learn more →](https://github.com/afewyards/ha-adaptive-climate/wiki/Configuration-Reference#floor_construction)

### Actuator Wear Tracking
```yaml
climate:
  - platform: adaptive_climate
    name: Living Room
    heater: switch.heating_living
    target_sensor: sensor.temp_living
    heating_type: radiator
    area_m2: 20
    heater_rated_cycles: 100000  # Typical contactor lifetime
```

Tracks on→off cycles and fires maintenance alerts at 80% and 90% wear. [Learn more →](https://github.com/afewyards/ha-adaptive-climate/wiki/Actuator-Wear-Tracking)

## Created Entities

### Per Zone
- `sensor.{zone}_duty_cycle` - Current heating duty cycle (%)
- `sensor.{zone}_power_m2` - Power consumption per m² (W/m²)
- `sensor.{zone}_cycle_time` - Average heating cycle time (min)
- `sensor.{zone}_overshoot` - Temperature overshoot (°C)
- `sensor.{zone}_settling_time` - Time to reach setpoint (min)
- `sensor.{zone}_oscillations` - Number of temperature oscillations
- `sensor.{zone}_heat_output` - Heat output (W) - requires supply/return temp sensors
- `sensor.{zone}_time_at_target` - Time at target temperature (%)
- `sensor.{zone}_comfort_score` - Composite comfort score (0-100)
- `sensor.{zone}_heater_wear` - Heater wear % (hidden, optional)
- `sensor.{zone}_cooler_wear` - Cooler wear % (hidden, optional)

### System
- `number.adaptive_climate_learning_window` - Learning window in days (adjustable)
- `sensor.adaptive_climate_total_power` - Total power across all zones
- `sensor.adaptive_climate_weekly_cost` - Weekly energy cost

## Services

### Entity Services (require `debug: true`)
- `adaptive_climate.reset_pid_to_physics` - Reset PID to physics-based defaults
- `adaptive_climate.apply_adaptive_pid` - Apply learned PID adjustments manually
- `adaptive_climate.apply_adaptive_ke` - Apply outdoor compensation tuning
- `adaptive_climate.rollback_pid` - Revert to previous PID configuration
- `adaptive_climate.clear_learning` - Clear all learning data and reset

### Entity Services (always available)
- `adaptive_climate.delete_pid_history` - Clear PID adjustment history
- `adaptive_climate.restore_pid_history` - Restore from saved history

### Domain Services
- `adaptive_climate.weekly_report` - Generate performance report
- `adaptive_climate.set_vacation_mode` - Enable frost protection mode
- `adaptive_climate.run_learning` - Trigger learning analysis
- `adaptive_climate.pid_recommendations` - Preview recommended PID values
- `adaptive_climate.health_check` - Run a zone health check

`run_learning`, `pid_recommendations` and `health_check` return data; capture it with `response_variable`.

Zones without a recommendation report one of these `status` values:

| status | meaning |
|---|---|
| `insufficient_data` | fewer cycles than the minimum |
| `insufficient_usable_data` | enough cycles, too few undisturbed ones |
| `rate_limited` | `reason` is `time_gate` or `cycle_gate`; see `cycles_until_next_adjustment` |
| `converged` | tuning is good, no change needed |
| `no_rules_triggered` | metrics within range, nothing to adjust |
| `gates_not_passed` | auto-apply safety gates blocked it |
| `no_change` | auto-apply would leave the gains as they are (already at the drift limit) |
| `pid_unavailable` | live PID gains could not be read |

[Full service documentation →](https://github.com/afewyards/ha-adaptive-climate/wiki/Services)

## Automatic PID Tuning

By default, PID parameters are automatically applied when the system reaches sufficient confidence. This happens transparently with built-in safety measures.

### How It Works
1. **Learning** - System collects heating cycle metrics (overshoot, settling time, oscillations)
2. **Weighted Confidence** - Recovery cycles (large temperature delta) contribute more than maintenance cycles
3. **Tier Gating** - Requires minimum recovery cycles to advance, not just confidence percentage
4. **Auto-Apply** - When confidence reaches threshold, new PID values are applied automatically
5. **Validation** - 5-cycle validation window monitors performance
6. **Rollback** - If performance degrades >30%, automatically reverts to previous values

### Safety Limits
- **5 auto-applies per season** (90 days) - prevents runaway tuning
- **20 lifetime limit** - requires manual review after extensive tuning
- **50% max drift** - PID values can't drift too far from physics baseline
- **Seasonal blocking** - 7-day pause after large outdoor temperature shifts

### Confidence Tier System

The system uses a unified tier structure that governs learning status, night setback gates, and auto-apply thresholds:

| Type | Tier 1 (stable) | Tier 2 (tuned) | Tier 3 (optimized) |
|------|-----------------|----------------|-------------------|
| `floor_hydronic` | 32% | 56% | 95% |
| `radiator` | 36% | 63% | 95% |
| `convector` | 40% | 70% | 95% |
| `forced_air` | 44% | 77% | 95% |

**Tier 2 (tuned)** - First auto-apply allowed, night setback enabled at full configured delta
**Tier 3 (optimized)** - Subsequent auto-applies allowed, very high confidence

Slower systems (high thermal mass) have lower tier thresholds because they require more cycles to gather the same amount of data. For example, floor hydronic reaches "tuned" status at 56% confidence, while forced air requires 77%.

**Additional Auto-Apply Requirements:**
- **Min cycles:** 6-8 complete cycles (varies by heating type)
- **Cooldown:** 36-96 hours between applications (longer for slower systems)
- **Seasonal limit:** 5 auto-applies per 90-day season
- **Lifetime limit:** 20 total auto-applies (requires manual review after)

### Disabling Auto-Apply
```yaml
climate:
  - platform: adaptive_climate
    name: Living Room
    heater: switch.heating_living
    target_sensor: sensor.temp_living
    heating_type: radiator
    area_m2: 20
    auto_apply_pid: false  # Disable automatic application
```

With `auto_apply_pid: false`, use `adaptive_climate.apply_adaptive_pid` service to manually apply learned values.

### Entity Attributes
Monitor status via entity attributes:
- `learning_status` - Current state: `collecting`, `stable`, or `optimized`
- `pid_history` - Last 10 PID changes with timestamp, reason, and actor
- `status` - Operational status with `state` and `conditions` (contact_open, humidity_spike, etc.)

Additional attributes available with `debug: true` in domain config:
- `convergence_confidence_pct` - Learning confidence (0-100%)
- `cycles_collected` - Number of complete heating cycles analyzed
- `duty_accumulator_pct` - PWM accumulation as % of threshold

## Troubleshooting

### Let Adaptive Learning Work
The thermostat automatically learns and adjusts. Give it time:
- Initial values come from physics-based calculations
- PID adjustments are auto-applied when confidence reaches heating-type threshold
- Manual application available via `adaptive_climate.apply_adaptive_pid` service

### Common Issues

**Slow response to setpoint changes**
- Setpoint feedforward (`setpoint_boost: true`) accelerates response
- Verify `heating_type` matches your actual system
- Wait for adaptive learning (3-7 days)

**Oscillations**
- Usually resolves after adaptive learning detects the pattern
- May indicate `heating_type` mismatch or very short PWM period

**Never reaches setpoint**
- Chronic approach detector automatically boosts Ki after repeated failures
- Ensure `area_m2` is correct
- Check for high heat loss (poor insulation, open windows)
- Verify heater has sufficient capacity

**Temperature overshoots then settles**
- Normal behavior initially
- Adaptive learning will detect overshoot and reduce Kp automatically

**Heating pauses unexpectedly**
- Check `status.conditions` attribute for: `contact_open`, `humidity_spike`, `open_window`
- Check `status.resume_at` for when heating will resume

### Learning Status

Monitor `learning_status` attribute:
- `collecting` - Gathering data (< 6 cycles or low confidence)
- `stable` - System converged, PID optimized
- `optimized` - Very high confidence (95%+)

[Full troubleshooting guide →](https://github.com/afewyards/ha-adaptive-climate/wiki/Troubleshooting)

## Credits

This integration is a fork of [HASmartThermostat](https://github.com/ScratMan/HASmartThermostat) by ScratMan, with extensive enhancements for adaptive learning and multi-zone coordination.

The PID controller is based on the work from:
- [Smart Thermostat PID](https://github.com/aendle/custom_components)
- [pid-autotune](https://github.com/hirschmann/pid-autotune)
