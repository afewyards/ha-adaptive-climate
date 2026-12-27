# Zone Timing

Zones that share a pump, heat exchanger or heat source pulse on their own PWM clocks, which can cost pump starts, short source runs or a load below the source's minimum. Zone timing times those pulses against one another:

- `sequential`: pulses run back to back, wrapping around the period when they do not fit, so the number of open zones stays close to the average. For a pump on a hardware OR of the valve outputs, or a heat exchanger.
- `simultaneous`: pulses start together. At high demand the set splits into two waves that run back to back, so the source does not stop. For heat pumps and boilers that need a minimum load or flow.

**Configuration (domain-level):**
```yaml
adaptive_climate:
  zone_timing: sequential        # independent (default) | sequential | simultaneous
  max_flow: 16.0                 # optional, L/min open at once in the house set

  manifolds:
    - name: "1st Floor"
      zone_timing: sequential    # optional; this manifold's zones form their own set
      max_flow: 8.0              # optional, for this manifold's set
      zones:
        - entity: climate.living_room
          flow: 5.0
```

**Sets:** a manifold with its own `zone_timing` forms a set of its zones; `independent` there opts the manifold out. A manifold without one follows the house. All other zones form the house set when the house level is not `independent`. A set with fewer than two members is not coordinated.

**Members:** a zone takes part while it uses PWM (`pwm > 0`) on the domain `pwm` period (15 minutes if unset) and is in HEAT, COOL or HEAT_COOL. A zone on a modulating valve or with a `pwm` period other than the domain's runs independently. Zones in HEAT and COOL are planned separately; HEAT_COOL zones are planned with the heating zones.

**Weight:** one unit per set, never mixed: manifold `flow` when every member has one, else `area_m2` when every member has one, else 1.

**Handover** (`sequential`): the zone's `valve_actuation_time` plus one control interval. Its ON command comes that long before the previous zone's OFF command, so its valve is open before the previous one is told to close.

**Planning:**
- Once per period, from the on-times of the zones with demand. Offsets then stay fixed for that period.
- `sequential`: zones alternate heavy and light, each starting when the previous one ends minus its handover.
- `simultaneous`: zones are split by weight into two halves. Both start at once, unless the longest pulse of the first half plus the longest of the second, less the second half's largest handover, is at least the period; then the second half starts as the first half's longest pulse ends, less the handover.
- A zone that gets demand after the plan was made joins the end of the chain (`sequential`), or starts right away when the chain has finished or already runs past the period. In `simultaneous` it starts right away. Late demand is not checked against `max_flow`.
- At most one ordinary pulse per zone per period. The slot replaces the zone's own off-timer; `min_closed_time` still applies.
- A slot is taken on a control tick or sensor update, so it can start up to one control interval late.

**Skipping the slot:**
- A setpoint change towards demand: raised above the room temperature in heating, lowered below it in cooling. This covers every `climate.set_temperature` call, from automations and thermal-group followers too.
- A zone going from OFF to HEAT, COOL or HEAT_COOL. Mode sync and auto mode switching leave OFF zones alone, so zones only start together this way when an automation, scene or user switches several on at once.

Preset changes, night setback recovery and preheat wait for their slot.

**Starting early** (`sequential`): the pump stops when the last open valve closes before the next slot is due. Two rules keep it running, both only when every open valve of the set is within the zone's handover of closing:
- A zone waiting for its slot starts now when the slot is at most a quarter period away.
- When every planned pulse of the period has started and the period ends within a quarter period, a zone that already had its pulse starts the next period's pulse now. It counts as that period's pulse, so the zone gets no extra one.

No pulse starts more than a quarter period early, and its length still follows the PID output. A valve that closes at once because demand dropped is only noticed on the next zone's control tick, so the pump can still stop for up to one control interval. A single zone at high output still closes for its `min_closed_time` once a period.

The early pulse of the next period is not planned around: the zone in that period's first slot still starts at the rollover, so the two can be open together for a while.

**Max flow** (`sequential` only, unset by default): the planner keeps the flow open at once under this figure where the pulses fit, placing the heaviest zones first. Handover overlaps do not count. It applies to the level it is written on; a manifold set does not take the house value. Config is rejected when the level is not `sequential` or the value is below a single zone's flow. A house-set zone without a manifold `flow` makes the limit unusable: it is ignored with one warning.

**Limits:**
- A zone waits at most one PWM period past its own off-timer, then starts regardless of its slot.
- `max_flow` is not a guarantee: heat is never held back for it. It can be exceeded when the pulses do not fit under it within a period, by late demand, and by a zone skipping its slot.
- Nothing is persisted. After a restart a new period starts without a plan.

**Log:** one INFO line per set and mode at each period start with the offsets; `over_limit True` means `max_flow` did not fit.

**Code:** `managers/zone_timing.py` (sets, clock), `managers/zone_timing_planner.py` (pure planner), `managers/pwm_controller.py` (the gate), `manifold_config.py` (validators, building the sets).

Idea and field data by filou01 ([PR #9](https://github.com/afewyards/ha-adaptive-climate/pull/9)).
