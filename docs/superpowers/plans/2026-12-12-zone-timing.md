# Zone Timing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let zones that share equipment take turns (`sequential`) or start together (`simultaneous`) instead of pulsing on independent PWM clocks.

**Architecture:** A pure planner turns on-times, weights and handovers into start offsets. A pure `ZoneTimingSet` keeps one period clock per set, replans at each rollover and answers "may this zone start now". `PWMController` asks the set at the two places it switches a closed zone on; nothing else writes switches.

**Tech Stack:** Python 3.12, Home Assistant custom component, voluptuous, pytest, ruff, pyright strict.

**Spec:** `docs/superpowers/specs/2026-12-12-zone-timing-design.md`

## Global Constraints

- Off by default: without `zone_timing` no code path changes behaviour.
- No file over 800 lines. `heater_controller.py` is at 784: add at most 12 lines there.
- `time.monotonic()` for all durations; `now` is passed into the set, never read inside it.
- `X | None`, no `assert` in production code, pyright strict passes, ruff line length 120.
- `managers/zone_timing_planner.py` and `managers/zone_timing.py` import nothing from Home Assistant.
- Validators in `manifold_config.py` use plain voluptuous, no `cv.*`.
- Times are seconds, commanded switch times (ON command to OFF command).
- Commits: Angular convention, scope `timing`, stage file by file, no push.
- Branch: `git switch feat/pwm-chaining && git merge --ff-only main` before Task 1.

## Review Focus

1. Zone stops reporting (HVAC off, unavailable) while it has a slot: it must drop out of the next plan, not leave a hole in the chain forever. Test in Task 2.
2. Restart or first period with no plan: zones with demand must start, not wait a period. Test in Task 2.
3. Handover longer than the previous pulse (slow actuator, minimum pulse): offsets must not run backwards or go negative. Test in Task 1.
4. Event loop stalls for several periods: one rollover, one replan, no start storm. Test in Task 2.
5. `max_flow` on a house set where one zone has no manifold flow: limit ignored with one warning, zones keep heating. Test in Task 2.

---

### Task 1: Planner

**Files:**
- Create: `custom_components/adaptive_climate/managers/zone_timing_planner.py`
- Test: `tests/managers/test_zone_timing_planner.py`
- Commit also: the spec and this plan.

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class PlanZone:
    zone_id: str
    on_time: float
    weight: float
    handover: float

@dataclass(frozen=True)
class Plan:
    offsets: dict[str, float]   # seconds into the period, 0 <= offset < period
    chain_end: float            # unwrapped end of the last pulse; may exceed period
    over_limit: bool = False

def plan(zones: list[PlanZone], period: float, strategy: str, max_load: float | None = None) -> Plan
```

`strategy` is `"sequential"` or `"simultaneous"`; anything else raises `ValueError`.

Algorithm (not determined by the signature):

- `by_weight` = zones sorted by `(-weight, zone_id)`.
- **sequential, no `max_load`:** order = take alternately from the front and the back of `by_weight`. First offset 0; each next unwrapped offset = `max(prev, prev + prev.on_time - zone.handover)`. Stored offset = unwrapped `% period`. `chain_end` = last unwrapped offset + its on-time.
- **sequential with `max_load`:** order = `by_weight`. First zone at 0. Each next zone tries candidates in this order: `chain_end - handover`, then `end - handover` of every placed pulse in placement order, then 0 (negative candidates clamp to 0). Its counted interval is `[candidate + handover, candidate + on_time)` on the circle of length `period`. Peak = own weight + the largest sum of placed weights open at the interval start or at any placed start inside the interval. Take the first candidate with peak <= `max_load`; if none, the first with the lowest peak and set `over_limit`. A pulse with `on_time >= period` is open everywhere.
- **simultaneous:** wave A = `by_weight[0::2]`, wave B = `by_weight[1::2]`. `h` = largest handover in B. If B is non-empty and `max_on(A) + max_on(B) - h >= period`: A at 0, B at `max_on(A) - h`. Otherwise all at 0. `chain_end` = latest unwrapped end.

- [ ] **Step 1: Write the failing tests**

```python
P = 2700.0
def z(i, on, w=1.0, h=120.0): return PlanZone(i, on, w, h)

def test_sequential_chain_alternates_heavy_and_light():
    r = plan([z("bed", 900, 6), z("bath", 900, 2), z("study", 900, 2.5)], P, "sequential")
    assert r.offsets == {"bed": 0, "bath": 780, "study": 1560}
    assert r.chain_end == 2460

def test_sequential_wraps_around_the_period():
    r = plan([z(i, 1620) for i in "abcdef"], P, "sequential")
    assert r.offsets == {"a": 0, "f": 1500, "b": 300, "e": 1800, "c": 600, "d": 2100}
    assert r.chain_end == 9120

def test_handover_longer_than_previous_pulse_does_not_step_back():
    r = plan([z("a", 60, 2), z("b", 600, 1, h=240)], P, "sequential")
    assert r.offsets == {"a": 0, "b": 0}

def test_single_zone_starts_at_zero():
    assert plan([z("a", 900)], P, "simultaneous").offsets == {"a": 0}

def test_simultaneous_one_wave_below_cover_point():
    r = plan([z(i, 1350) for i in "abcdef"], P, "simultaneous")
    assert set(r.offsets.values()) == {0}

def test_simultaneous_two_waves_when_they_cover_the_period():
    flows = {"bed": 6, "gf": 6, "kit": 5, "liv": 5, "study": 2.5, "bath": 2}
    r = plan([z(i, 1620, w) for i, w in flows.items()], P, "simultaneous")
    assert r.offsets == {"bed": 0, "kit": 0, "study": 0, "gf": 1500, "liv": 1500, "bath": 1500}

def test_wave_membership_ignores_on_time():
    a = plan([z("a", 1620, 3), z("b", 1700, 2), z("c", 1620, 1)], P, "simultaneous")
    b = plan([z("a", 1700, 3), z("b", 1620, 2), z("c", 1650, 1)], P, "simultaneous")
    assert {k for k, v in a.offsets.items() if v == 0} == {k for k, v in b.offsets.items() if v == 0} == {"a", "c"}

def test_max_load_leaves_a_fitting_chain_alone():
    r = plan([z("bed", 600, 6), z("study", 600, 2.5), z("bath", 600, 2)], P, "sequential", max_load=7)
    assert r.offsets == {"bed": 0, "study": 480, "bath": 960} and not r.over_limit

def test_max_load_keeps_the_big_zone_alone_when_wrapping():
    r = plan([z("bed", 1200, 6), z("study", 1200, 2.5), z("bath", 1200, 2)], P, "sequential", max_load=7)
    assert r.offsets == {"bed": 0, "study": 1080, "bath": 1080} and not r.over_limit

def test_max_load_goes_over_when_nothing_fits():
    r = plan([z("bed", 2400, 6), z("study", 2400, 2.5), z("bath", 2400, 2)], P, "sequential", max_load=7)
    assert r.over_limit and set(r.offsets) == {"bed", "study", "bath"}

def test_unknown_strategy_raises():
    with pytest.raises(ValueError):
        plan([z("a", 900)], P, "independent")
```

- [ ] **Step 2:** Run `pytest tests/managers/test_zone_timing_planner.py -v`. Expected: FAIL, module not found.
- [ ] **Step 3:** Implement the three items in Interfaces with the algorithm above.
- [ ] **Step 4:** Run the same command. Expected: 11 passed. Run `ruff check` and `pyright` on the new file.
- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-12-12-zone-timing-design.md docs/superpowers/plans/2026-12-12-zone-timing.md
git add custom_components/adaptive_climate/managers/zone_timing_planner.py tests/managers/test_zone_timing_planner.py
git commit -m "feat(timing): plan start offsets for zones that share equipment"
```

---

### Task 2: Set and manager

**Files:**
- Create: `custom_components/adaptive_climate/managers/zone_timing.py`
- Modify: `custom_components/adaptive_climate/const.py` (add `ZoneTiming(StrEnum)`: `INDEPENDENT`, `SEQUENTIAL`, `SIMULTANEOUS`; `CONF_ZONE_TIMING = "zone_timing"`; `CONF_MAX_FLOW = "max_flow"`)
- Test: `tests/managers/test_zone_timing.py`

**Interfaces:**
- Consumes: `plan`, `PlanZone`, `Plan` from Task 1.
- Produces:

```python
class ZoneTimingSet:
    def __init__(self, name: str, strategy: ZoneTiming, period: float,
                 flows: dict[str, float], max_flow: float | None = None) -> None
    def add_member(self, zone_id: str, handover: float, area_m2: float) -> None
    def report(self, zone_id: str, mode: str, on_time: float, now: float) -> None  # on_time 0 = no demand
    def may_start(self, zone_id: str, now: float, due_at: float) -> bool
    def mark_started(self, zone_id: str, now: float) -> None

class ZoneTimingManager:
    def __init__(self, house: ZoneTimingSet | None, by_zone: dict[str, ZoneTimingSet | None]) -> None
    def join(self, zone_id: str, pwm_seconds: float, handover: float, area_m2: float) -> ZoneTimingSet | None
```

`zone_id` is the climate entity id. `due_at` is the monotonic time the zone's own off-timer is or was due.

Behaviour:

- **Clock.** First call sets `period_start = now`, no plan. Every public method first rolls over: when `now - period_start >= period`, advance `period_start` by whole periods, clear all started flags, drop reports strictly older than one period (a report exactly one period old stays), then build one plan per mode from reports with `on_time > 0`. One INFO line per rollover with name, mode, offsets and `over_limit`.
- **Weights at plan time**, over all members: flow when every member is in `flows`, else `area_m2` when every member's is > 0, else 1. `max_flow` is passed to the planner only when weights are flows; otherwise it is ignored with one WARNING per set.
- **`may_start`**, in this order: fewer than two members → `now >= due_at`. Started this period → `False`. `now - due_at >= period` → `True`. Zone has an offset in its mode's plan → `position >= offset`. No offset (late demand): `simultaneous` → `True`; `sequential` → give it offset `max(position, chain_end - handover)` when `chain_end <= period`, else `position`, extend that plan's `chain_end` to `offset + on_time`, return `position >= offset`. A zone with no report yet is late demand with on-time 0.
- **`mark_started`** sets the zone's started flag for the current period.
- **`join`**: `by_zone[zone_id]` when the key exists (a `None` value means the manifold opted out), else `house`. Returns `None` when that set is `None` or `pwm_seconds != set.period`, logging the reason once at INFO. Otherwise calls `add_member` and returns the set.

- [ ] **Step 1: Write the failing tests** (helper `seq()` builds a `sequential` set, period 2700, with members `a`, `b`, `c`, handover 120, no flows, area 0; reports are in mode `"heat"`)

```python
def test_first_period_has_no_plan_and_zones_chain_as_late_demand():
    s = seq(); s.report("a", "heat", 900, 0); s.report("b", "heat", 900, 0)
    assert s.may_start("a", 0, due_at=0); s.mark_started("a", 0)
    assert not s.may_start("b", 60, due_at=0)
    assert s.may_start("b", 780, due_at=0)

def test_plan_at_rollover_gives_chain_slots():
    s = seq()
    for zid in "abc": s.report(zid, "heat", 900, 0)
    assert s.may_start("a", 2700, due_at=2700)
    assert not s.may_start("c", 2700 + 779, due_at=2700)
    assert s.may_start("c", 2700 + 780, due_at=2700)      # equal weights: order a, c, b
    assert s.may_start("b", 2700 + 1560, due_at=2700)

def test_one_start_per_period():
    s = seq(); s.report("a", "heat", 900, 0); s.mark_started("a", 0)
    assert not s.may_start("a", 1500, due_at=1500)
    assert s.may_start("a", 2700, due_at=1500)

def test_wait_cap_starts_a_zone_one_period_after_its_own_timer():
    s = seq(); s.report("a", "heat", 900, 0); s.report("b", "heat", 900, 0)
    assert s.may_start("a", 0, due_at=0); s.mark_started("a", 0)
    assert not s.may_start("b", 100, due_at=-2500)
    assert s.may_start("b", 100, due_at=-2600)

def test_zone_that_stops_reporting_drops_out_of_the_plan():
    s = seq()
    for zid in "abc": s.report(zid, "heat", 900, 0)
    s.report("a", "heat", 900, 2700); s.report("b", "heat", 900, 2700)   # c silent
    assert s.may_start("b", 5400 + 780, due_at=5400)                      # b follows a directly

def test_stall_of_several_periods_rolls_over_once():
    s = seq(); s.report("a", "heat", 900, 0); s.mark_started("a", 0)
    assert s.may_start("a", 2700 * 5 + 10, due_at=2700 * 5)
    s.mark_started("a", 2700 * 5 + 10)
    assert not s.may_start("a", 2700 * 5 + 1000, due_at=2700 * 5 + 1000)

def test_heat_and_cool_are_planned_separately():
    s = seq(); s.report("a", "heat", 900, 0); s.report("b", "cool", 900, 0)
    assert s.may_start("a", 2700, due_at=2700) and s.may_start("b", 2700, due_at=2700)

def test_simultaneous_late_demand_starts_right_away():
    s = ZoneTimingSet("x", ZoneTiming.SIMULTANEOUS, 2700, {})
    s.add_member("a", 120, 0); s.add_member("b", 120, 0)
    s.report("a", "heat", 900, 0); s.mark_started("a", 0); s.report("b", "heat", 900, 400)
    assert s.may_start("b", 400, due_at=400)

def test_set_with_one_member_follows_the_zone_own_timer():
    s = ZoneTimingSet("x", ZoneTiming.SEQUENTIAL, 2700, {}); s.add_member("a", 120, 0)
    assert not s.may_start("a", 100, due_at=200) and s.may_start("a", 200, due_at=200)

def test_weight_falls_back_from_flow_to_area_to_one(caplog):
    s = ZoneTimingSet("x", ZoneTiming.SEQUENTIAL, 2700, {"a": 6.0}, max_flow=7.0)
    s.add_member("a", 120, 30); s.add_member("b", 120, 10); s.add_member("c", 120, 20)
    for zid in "abc": s.report(zid, "heat", 900, 0)
    assert s.may_start("a", 2700, due_at=2700)            # area order: a(30), b(10), c(20)
    assert s.may_start("b", 2700 + 780, due_at=2700)
    assert not s.may_start("c", 2700 + 780, due_at=2700)
    assert caplog.text.count("max_flow") == 1             # ignored once, zones keep running

def test_join_picks_manifold_set_house_set_or_none():
    house = ZoneTimingSet("house", ZoneTiming.SEQUENTIAL, 2700, {})
    floor = ZoneTimingSet("floor", ZoneTiming.SEQUENTIAL, 2700, {})
    m = ZoneTimingManager(house, {"climate.a": floor, "climate.b": None})
    assert m.join("climate.a", 2700, 120, 0) is floor
    assert m.join("climate.b", 2700, 120, 0) is None
    assert m.join("climate.c", 2700, 120, 0) is house
    assert m.join("climate.d", 3300, 120, 0) is None      # own PWM period
```

- [ ] **Step 2:** Run `pytest tests/managers/test_zone_timing.py -v`. Expected: FAIL, module not found.
- [ ] **Step 3:** Implement the constants, `ZoneTimingSet` and `ZoneTimingManager` as specified.
- [ ] **Step 4:** Run the same command. Expected: 11 passed. `ruff check`, `pyright`.
- [ ] **Step 5: Commit**

```bash
git add custom_components/adaptive_climate/const.py custom_components/adaptive_climate/managers/zone_timing.py tests/managers/test_zone_timing.py
git commit -m "feat(timing): keep a shared period clock per set of zones"
```

---

### Task 3: Config and wiring

**Files:**
- Modify: `custom_components/adaptive_climate/manifold_config.py` (schema keys, validator, builder)
- Modify: `custom_components/adaptive_climate/__init__.py:510-531` (domain keys, validator in the `vol.All`), `:880` (build next to the manifold registry)
- Modify: `custom_components/adaptive_climate/coordinator.py:142-166` (setter and property, mirroring `thermal_group_manager`)
- Test: `tests/test_manifold_config.py`

**Interfaces:**
- Consumes: `ZoneTimingSet`, `ZoneTimingManager`, `ZoneTiming`, `CONF_ZONE_TIMING`, `CONF_MAX_FLOW`.
- Produces:

```python
def validate_zone_timing(config: dict[str, Any]) -> dict[str, Any]            # manifold_config.py
def zone_timing_from_config(config: dict[str, Any], period: float) -> ZoneTimingManager | None
# coordinator
def set_zone_timing_manager(self, manager: ZoneTimingManager) -> None
@property
def zone_timing_manager(self) -> ZoneTimingManager | None
```

- `MANIFOLD_SCHEMA` and the domain schema each gain `vol.Optional(CONF_ZONE_TIMING): vol.In([e.value for e in ZoneTiming])` and `vol.Optional(CONF_MAX_FLOW): _POSITIVE_FLOAT` (the domain schema uses its own equivalent validators).
- `validate_zone_timing` raises `vol.Invalid` when `max_flow` is set at a level whose `zone_timing` is not `sequential` (message names the level), or is below the largest flow in that set (manifold: its own zones; house: zones of manifolds without their own `zone_timing`).
- `zone_timing_from_config` returns `None` when no level has a value other than `independent`. `flows` for every set = all manifold zone flows. A manifold with its own `zone_timing` maps each of its zones to its set, or to `None` for `independent`. `house` is `None` when the house level is absent or `independent`.
- In `__init__.py`, `period` = domain `pwm` in seconds, else `DEFAULT_PWM` (15 minutes). Call `coordinator.set_zone_timing_manager(...)` only when the builder returns a manager.

- [ ] **Step 1: Write the failing tests** (`M(name, zones, **extra)` builds a manifold dict with `pipe_volume: 1.0`)

```python
def test_max_flow_needs_sequential():
    with pytest.raises(vol.Invalid, match="sequential"):
        validate_zone_timing({"zone_timing": "simultaneous", "max_flow": 8.0})

def test_manifold_max_flow_below_largest_zone_is_rejected():
    cfg = {"manifolds": [M("up", {"climate.bed": 6.0}, zone_timing="sequential", max_flow=5.0)]}
    with pytest.raises(vol.Invalid, match="climate.bed"):
        validate_zone_timing(cfg)

def test_no_zone_timing_builds_nothing():
    assert zone_timing_from_config({"manifolds": [M("up", {"climate.bed": 6.0})]}, 2700) is None

def test_manifold_set_house_set_and_opt_out():
    cfg = {"zone_timing": "sequential", "manifolds": [
        M("up", {"climate.bed": 6.0}, zone_timing="simultaneous"),
        M("down", {"climate.gf": 6.0}, zone_timing="independent"),
        M("mid", {"climate.liv": 5.0})]}
    m = zone_timing_from_config(cfg, 2700)
    up, house = m.join("climate.bed", 2700, 120, 0), m.join("climate.liv", 2700, 120, 0)
    assert up is not house and up is not None and house is not None
    assert m.join("climate.gf", 2700, 120, 0) is None
    assert m.join("climate.unlisted", 2700, 120, 0) is house
```

- [ ] **Step 2:** Run `pytest tests/test_manifold_config.py -v`. Expected: the four new tests FAIL on import.
- [ ] **Step 3:** Implement schema keys, `validate_zone_timing`, `zone_timing_from_config`, the coordinator accessor pair and the `__init__.py` wiring.
- [ ] **Step 4:** Run `pytest tests/test_manifold_config.py -v` and `pytest -k coordinator`. Expected: all pass. `ruff check`, `pyright`.
- [ ] **Step 5: Commit**

```bash
git add custom_components/adaptive_climate/manifold_config.py custom_components/adaptive_climate/__init__.py custom_components/adaptive_climate/coordinator.py tests/test_manifold_config.py
git commit -m "feat(timing): read zone_timing and max_flow from config"
```

---

### Task 4: Gate in the PWM controller

**Files:**
- Modify: `custom_components/adaptive_climate/managers/pwm_controller.py` (`async_pwm_switch`: no-demand branch `:263`, accumulator fire `:313-384`, normal start `:460`)
- Modify: `custom_components/adaptive_climate/managers/heater_controller.py:709-744` (full output and zero output), plus one property
- Modify: `custom_components/adaptive_climate/climate.py:799-806` (join), `:1153` (`async_set_hvac_mode`)
- Test: `tests/managers/test_pwm_controller.py`

**Interfaces:**
- Consumes: `ZoneTimingSet.report / may_start / mark_started`, `coordinator.zone_timing_manager`, `ZoneTimingManager.join`.
- Produces on `PWMController`:

```python
def set_zone_timing(self, zone_set: ZoneTimingSet | None) -> None
def skip_slot_once(self) -> None
def report_output(self, hvac_mode: HVACMode, on_time: float, started: bool = False) -> None
```

and on `HeaterController`: `pwm_controller` read-only property returning `PWMController | None`.

Rules:

- With no set, every changed line behaves exactly as before. Guard each new call on `self._zone_set is not None`.
- **Reporting** (zone id `self._thermostat.entity_id`, mode `hvac_mode.value`, `now = time.monotonic()`): no-demand branch → on-time 0. Sub-threshold below the accumulator threshold → 0. Accumulator at threshold → `min_open_time`. Normal → `time_on - get_close_command_offset()`, after the `min_closed_time` stretch.
- **Normal start** replaces `time_off <= time_passed or force_on` with: `force_on`, or the skip flag, or (set present) `may_start(zone_id, now, due_at=time_changed + time_off)`, or (no set) `time_off <= time_passed`. After `async_turn_on` in this branch call `mark_started` and clear the skip flag.
- **Accumulator start**: remember the monotonic time the threshold was first reached; with a set, fire only when `may_start(zone_id, now, due_at=that time)` or the skip flag; when held, fall through to the existing accumulate-and-turn-off path. On firing: `mark_started`, clear the remembered time. `reset_duty_accumulator` clears it too.
- **`report_output`** forwards to the set and, when `started`, calls `mark_started`. `HeaterController.async_set_control_value` calls it with `on_time=self._pwm, started=not device_is_active` in the full-output branch and `on_time=0` in the zero-output branch.
- **Join** in `climate.py` after the control interval is derived: when the zone has `pwm > 0` and the coordinator has a manager, `join(self.entity_id, pwm_seconds, self._valve_actuation_time + control_interval.total_seconds(), area_m2)` and pass the result to `pwm_controller.set_zone_timing`.
- **OFF→HEAT/COOL** in `async_set_hvac_mode`: when `old_mode == HVACMode.OFF` and the new mode is HEAT or COOL, call `pwm_controller.skip_slot_once()`.

- [ ] **Step 1: Write the failing tests** (reuse this file's existing fixtures for thermostat and heater controller mocks; `zone_set = MagicMock()`; controller with `pwm_duration=2700`, `min_open_time=900`, `min_closed_time=0`, `valve_actuation_time=0`, inactive heater, 50 % output unless stated)

```python
async def test_without_a_set_the_own_timer_decides(...)      # time_passed >= time_off → async_turn_on awaited
async def test_slot_not_reached_keeps_the_zone_off(...)      # may_start False, time_passed >= time_off → async_turn_off awaited, mark_started not called
async def test_slot_reached_starts_before_the_own_timer(...) # may_start True, time_passed 0 → async_turn_on awaited, mark_started called once
async def test_gate_gets_the_own_timer_due_time(...)         # may_start called with due_at == time_changed + 1350
async def test_force_on_skips_the_gate(...)                  # may_start False, force_on True → turn_on, mark_started called
async def test_skip_slot_once_is_used_up_by_one_start(...)   # first call turns on with may_start False; after heater off again second call stays off
async def test_reports_commanded_on_time_and_zero_without_demand(...)
    # 50 % → report(entity_id, "heat", 1350, ANY); output 0 → report(entity_id, "heat", 0, ANY)
async def test_accumulator_pulse_waits_for_its_slot(...)
    # 10 % output, accumulator preset to 900: may_start False → turn_off, accumulator still >= 900;
    # may_start True → turn_on, accumulator reduced by 900, mark_started called
async def test_full_output_reports_a_full_period(...)        # via HeaterController: report(..., 2700, ANY) and mark_started
```

Each test asserts exactly what its comment states.

- [ ] **Step 2:** Run `pytest tests/managers/test_pwm_controller.py -v`. Expected: new tests FAIL (`set_zone_timing` missing).
- [ ] **Step 3:** Implement the rules above.
- [ ] **Step 4:** Run `pytest tests/managers/test_pwm_controller.py tests/test_heater_controller.py tests/test_integration_duty_accumulator.py tests/test_integration_valve_timing.py -v`. Expected: all pass. Then `wc -l custom_components/adaptive_climate/managers/heater_controller.py`: at most 800. `ruff check`, `pyright`.
- [ ] **Step 5: Commit**

```bash
git add custom_components/adaptive_climate/managers/pwm_controller.py custom_components/adaptive_climate/managers/heater_controller.py custom_components/adaptive_climate/climate.py tests/managers/test_pwm_controller.py
git commit -m "feat(timing): hold a zone's pulse until its slot"
```

---

### Task 5: Replay and docs

**Files:**
- Create: `tests/test_zone_timing_replay.py`
- Create: `docs/subsystems/zone-timing.md`
- Modify: `README.md` (one line under multi-zone features), `docs/architecture/modules.md` (two new modules)

**Interfaces:**
- Consumes: `ZoneTimingSet` only (no HA).

The replay steps 24 h in 60 s ticks. Each zone is a small state machine: on each tick `report`, then when closed and `may_start(zone, now, due_at)` open and `mark_started`, and close after its on-time; `due_at` = last close + (period − on-time). The count is rising edges of "any zone open". The independent baseline uses no set and fixed start offsets per zone.

- [ ] **Step 1: Write the failing tests** (period 2700, handover 120)

```python
def test_sequential_joins_three_short_pulses_into_one_run():
    # three zones, on-time 600; independent offsets 0, 1200, 2400
    assert starts_independent >= 90
    assert starts_sequential <= 33

def test_simultaneous_low_demand_is_one_run_per_period():
    # six zones, on-time 600
    assert starts <= 33 and max_open == 6

def test_simultaneous_high_demand_keeps_the_source_running():
    # six zones, on-time 1620
    assert starts <= 2 and min_open_after_first_period >= 3
```

- [ ] **Step 2:** Run `pytest tests/test_zone_timing_replay.py -v`. Expected: FAIL until the harness exists; then all three pass with no production change. A failure here is a defect in Task 1 or 2: fix it there.
- [ ] **Step 3:** Write `docs/subsystems/zone-timing.md`: what it is for, the config block from the spec, how sets, weights and handover are derived, the defaults (off; `max_flow` none), the limits (wait cap of one period, `max_flow` is best effort, restart starts a fresh period), and a credit line to filou01 for the idea and field data (PR #9). Add the README line and the two `modules.md` rows.
- [ ] **Step 4:** Run `pytest` (full suite) and `pre-commit run --all-files`. Expected: all pass.
- [ ] **Step 5: Commit**

```bash
git add tests/test_zone_timing_replay.py docs/subsystems/zone-timing.md README.md docs/architecture/modules.md
git commit -m "docs(timing): describe zone timing and replay a day of pulses"
```

The wiki page is the same text as the subsystem page. Prepare it, but pushing the wiki waits for Thierry's go.
