# Zone timing: coordinated PWM pulses for zones that share equipment

Supersedes `2026-12-08-pump-groups-design.md`.

## Intent

Zones that share a pump, a heat exchanger or a heat source pulse on independent PWM clocks today.
Depending on the equipment, that costs pump starts, short source runs or load below the source's
minimum. PR #9 (filou01) solves this for one layout (a pump on a hardware OR of the valve outputs)
in about 2,000 lines we cannot maintain. We want the same benefit in a small form that is not tied
to one kind of install.

The installer says how zones should take turns; the integration works out who takes part, in what
order and with what overlap from config that already exists.

## Goals

- `sequential`: zones run their pulses back to back. When the pulses do not fit in one period the
  chain wraps around, so the number of open zones stays close to the average. Serves hardware-OR
  pumps and heat exchangers (fewer starts, level load).
- `simultaneous`: zones start their pulses together, in one wave while demand is low and in two
  back-to-back waves once two waves keep the source running through the whole period. Serves heat
  pumps and boilers that need a minimum load or flow; never less than half the set is planned to
  start together.
- `max_flow` (optional, with `sequential`): the planner keeps the flow open at once under this
  figure where the demand allows. Serves a pump that cannot feed a big zone together with others.
- A zone that gets demand in the middle of a period does not wait for the next plan when the
  equipment is free.
- Works the same in heating and cooling.
- At most one ordinary pulse per zone per period.
- Off by default. Installs without `zone_timing` behave exactly as before.

## Non-goals

- No heat ledger, no journal, no restart memory, no second switch writer.
- No pump switching. A pump per manifold is a separate design (see Later).
- No interaction with `pump_flow_control:`; it keeps following valve state.
- No user-defined groups, weights or handover times.
- No "heavy zones run alone" rule (his planner's behaviour). `max_flow` gives the same result from
  the pump's limit.
- `max_flow` is not a guarantee. When the pulses do not fit under it within a period the planner
  goes over it; it never holds heat back.
- No payback for a pulse that started late. The PID handles it like any missed pulse.

## Anti-goals

- A zone must never start more than one PWM period later than it would have on its own clock.
- A setpoint change or OFF→HEAT/COOL must never wait for a slot.
- Min open/closed times and the low-duty accumulator must keep their current meaning.

## Approaches

Config:

1. **One setting at house and manifold level (picked).** Describes behaviour, not equipment, mode or
   mechanism. Members, weights and handover come from existing config.
2. **Explicit group list** (`pump_groups:` with name, zones, weight, handover; the earlier spec).
   Every install retypes its zones to say what the layout already implies, and the name ties the
   feature to pumps and to heating.
3. **House level only.** Cannot serve a pump per manifold, which is a common floor-heating layout.

Mechanism:

1. **Shared clock with planned slots (picked).** One period start per set, a planner gives each
   zone a start offset, a gate in `PWMController` holds a due zone until its offset.
2. **Simple queue.** Smaller, but overlap falls anywhere once demand exceeds one period.
3. **His manager, trimmed.** About 1,000 lines and keeps the second switch writer.

Planner for `sequential`:

1. **Wrap-around chain (picked).** Each zone starts when the previous one ends minus its handover;
   past the end of the period the chain continues from the start. About 15 lines. Identical to his
   planner while demand fits in a period; beyond that it keeps the open-zone count level (six zones
   at 60 % duty: 3 to 5 open, against 2 to 6).
2. **His `plan()`.** Keeps the heaviest zones alone and stacks the rest, which suits a fixed-speed
   pump without balancing but gives every other source a lumpy load.

Planner for `simultaneous`:

1. **One wave, two when they cover the period (picked).** All zones start together. That is right
   at low demand, but at 60 % duty it means everything open for 27 minutes and everything closed
   for 18, each period: 32 source starts a day. So when the longest pulse of each half together
   span the period, the set splits into two waves that run as a two-link chain and the source does
   not stop. No new config.
2. **Always one wave.** The version above without the split; worse than independent zones on a
   cold day.
3. **As many waves as cover the period.** Removes the stops at lower demand too, but at 20 % duty
   it is five waves of one zone, which is `sequential` and no minimum load at all.
4. **A configured minimum load.** The exact answer for a given heat pump. Wait for someone with
   that equipment before adding a setting.

## Config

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

- **Sets.** A manifold with its own `zone_timing` forms a set of its zones, also when the value is
  `independent` (that opts the manifold out). All other zones form the house set when the house
  level is not `independent`.
- **Members.** A zone takes part while it uses PWM (`pwm > 0`) on the domain default period and is
  in HEAT or COOL. A zone on a modulating valve or with a `pwm` period other than the domain's
  runs independently; for the latter the reason is logged once.
- **Modes.** Zones in HEAT and zones in COOL are planned separately. Mode sync makes a mixed set
  rare; when it happens the two modes do not chain with each other.
- **Weight.** One unit per set, never mixed: manifold `flow` when every member has one, else
  `area_m2` when every member has one, else 1 for all.
- **Handover** (sequential only). Per zone: its own `valve_actuation_time` plus one control
  interval. It is the time between that zone's ON command and the previous zone's OFF command, so
  its valve is fully open before the previous one is told to close, also when the gate runs one
  tick late.
- **Max flow.** Applies to the set at the level it is written on; a manifold set does not inherit
  the house value. Config is rejected when `max_flow` is set on a set that is not `sequential` or
  is below the largest single flow in that set. A house-set zone without a manifold `flow` is only
  known at runtime: the limit is then ignored with one warning.
- A set with fewer than two members is not coordinated.

## Behaviour

- **Planner.** A pure function in `managers/zone_timing_planner.py`, no HA imports: zones with
  on-time, weight and handover in, start offsets out.
  `sequential` orders the zones alternating heavy and light (heaviest, lightest, second heaviest,
  ...) and walks that order as a chain: each offset is the previous offset plus the previous
  on-time minus this zone's handover, modulo the period.
  With `max_flow` the chain is walked heaviest zone first, and each zone tries the end of the chain
  first, then the ends of the other placed pulses (each minus this zone's handover), and takes the
  first where the flow open during its pulse stays within the limit; when none fits, the one with
  the lowest peak. A chain that fits in the period is therefore unchanged by the limit. Handover
  overlaps do not count towards the limit. The log line says when a period goes over.
  `simultaneous` deals the zones, heaviest first, alternately into wave A and wave B, so the two
  halves carry about the same weight. Membership depends on weight only, so a zone does not change wave from one
  period to the next. When the longest on-time in A plus the longest in B, minus the largest
  handover in B, is at least the period, A starts at offset zero and B starts at A's longest
  on-time minus that handover (the same chain, with waves as links; B runs past the period end
  into the next A). Otherwise every zone gets offset zero.
- **Units.** On-times and offsets are commanded switch times: a zone reports the time between the
  ON and OFF commands its PWM controller will issue.
- **Tick granularity.** The gate runs on control ticks and sensor updates only; the set schedules
  no wake-ups of its own. A slot can start up to one control interval late, which the handover
  absorbs.
- **Set.** `ZoneTimingSet` in `managers/zone_timing.py`, pure logic on `time.monotonic()`. Holds the
  period start, each zone's last reported on-time, and whether it has started this period. Built
  from config in `__init__.py` next to thermal groups and reached through the coordinator.
- **Plan per period.** At each period rollover the set snapshots the on-times of zones with demand
  and calls `plan()` once. Offsets stay fixed for that period.
- **Late demand.** A zone that gets demand after the plan was made has no slot. In `sequential` it
  joins the end of the chain: it starts when the last planned pulse ends minus its handover, or
  right away when the chain has already finished. In `simultaneous` it starts right away. Either
  way that is its start for the period.
- **Gate.** In `PWMController.async_pwm_switch`, where a zone that is off decides to switch on. For
  a member the slot replaces the zone's own off-timer (`time_off <= time_passed`): it starts when
  the period position has reached its offset and it has not started in this period.
  `min_closed_time` still applies. Accumulator pulses use the same gate with `min_open_time` as
  their on-time.
- **Wait cap.** Counted from the moment the zone's own off-timer was due, not from an earlier
  refusal. One PWM period after that the zone starts regardless of its slot, and that start counts
  as its start for the period. The cap never gives a zone a second ordinary start in one period.
- **Bypass.** A manual setpoint change towards demand (`force_on` in heating, `force_off` in
  cooling) and OFF→HEAT/COOL skip the gate and count as that period's start. OFF→HEAT does not
  set `force_on` today, so it needs its own bypass. Preset changes, night setback recovery and
  preheat wait for their slot, at most one period past their own off-timer.
- **Period ownership.** A pulse belongs to the period it started in; one still running at rollover
  does not use up the new period's start. 100 % output never reaches the gate and is reported to
  the set as a full-period on-time.
- **Restart.** New period start with no plan, so in the first period every zone is late demand.
  Nothing persisted.
- **Stale zones.** A zone that has not reported for one period (switched off, unavailable) is left
  out of the next plan.
- **Visibility.** One INFO line per set per period with the offsets. No new state attributes.

## Left to the builder

- Exact method names and how the set is injected into `PWMController`.
- How a zone reports "no demand" so its slot is dropped from the next plan.

## Tests

- Planner: both strategies; fits-in-period chain, wrap-around, unequal on-times, single zone; one
  wave below the cover point, two waves at and above it, stable wave membership; `max_flow` keeps
  the big zone alone when it fits, lowest peak when it does not, config rejections.
- Set: slot order by weight, weight fallback, handover from actuation time, wait cap, bypass, one
  start per period, zone dropping out, late demand in both strategies, manifold set versus house
  set.
- One replay comparing shared-equipment starts over 24 h for independent PWM against `sequential`,
  and against `simultaneous` at low and high duty.

## Watch during testing

- A pulse that the plan moves later lets the room sag a little more before heat arrives. Cycle
  learning records that as undershoot and could raise Ki on it. Compare learned gains before and
  after on the test installs.
- `simultaneous` switches between one and two waves around 50 % duty. The switch moves wave B by
  about half a period; the wait cap bounds it, but check it does not flap day after day.

## Testers

- `sequential`: filou01 on his hardware-OR pump.
- `simultaneous` and cooling: our own install. That checks the timing, not the benefit: we have no
  heat pump. The two-wave limit is our call until someone with one reports back.

## Docs and credit

- `docs/subsystems/zone-timing.md`, a README line, the wiki page.
- The docs page and the PR credit filou01 for the idea and the field data (PR #9).
- Built on `feat/pwm-chaining`. Not merged until `sequential` has run on his install.

## Later

A minimum load setting for `simultaneous` (more than two waves, or a floor in flow), once a
heat-pump install can test it.

A pump per manifold: an optional pump switch on a manifold that the integration turns on while any
of that manifold's valves is open. It would replace a hardware OR and pairs with a manifold-level
`zone_timing`, but it is its own design.
