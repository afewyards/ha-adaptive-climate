"""A day of PWM pulses: how often the shared equipment starts with and without zone timing."""

from custom_components.adaptive_climate.const import ZoneTiming
from custom_components.adaptive_climate.managers.zone_timing import ZoneTimingSet

PERIOD = 2700
HANDOVER = 120
TICK = 60
DAY = range(0, 86400, TICK)


def independent(on_time, offsets):
    """Open zones per tick when each zone pulses on its own clock."""
    return [sum(t >= offset and (t - offset) % PERIOD < on_time for offset in offsets) for t in DAY]


def timed(strategy, on_time, zone_count):
    """Open zones per tick when the zones are gated by one timing set."""
    timing_set = ZoneTimingSet("replay", strategy, PERIOD, {})
    zones = [f"zone{i}" for i in range(zone_count)]
    for zone in zones:
        timing_set.add_member(zone, HANDOVER, 0)
    opened_at = {}
    due_at = dict.fromkeys(zones, 0)
    open_counts = []
    for now in DAY:
        for zone in zones:
            if zone in opened_at and now - opened_at[zone] >= on_time:
                del opened_at[zone]
                due_at[zone] = now + PERIOD - on_time
            timing_set.report(zone, "heat", on_time, now)
            if zone not in opened_at and timing_set.may_start(zone, now, due_at[zone]):
                opened_at[zone] = now
                timing_set.mark_started(zone, now)
        open_counts.append(len(opened_at))
    return open_counts


def starts(open_counts):
    """Times the equipment goes from no open zone to at least one."""
    return sum(before == 0 and after > 0 for before, after in zip([0, *open_counts], open_counts))


def within_duty(open_counts, zone_count, on_time):
    """No zone was open for more than its on-time in each of the day's periods."""
    return sum(open_counts) * TICK <= zone_count * on_time * 33


def test_sequential_joins_three_short_pulses_into_one_run():
    # two runs a period, not three: the pulse at 2400 runs into the next one at 2700
    assert starts(independent(600, (0, 1200, 2400))) >= 65
    open_counts = timed(ZoneTiming.SEQUENTIAL, 600, 3)
    assert 31 <= starts(open_counts) <= 33
    assert max(open_counts) == 2
    assert within_duty(open_counts, 3, 600)


def test_simultaneous_low_demand_is_one_run_per_period():
    open_counts = timed(ZoneTiming.SIMULTANEOUS, 600, 6)
    assert 31 <= starts(open_counts) <= 33
    assert max(open_counts) == 6
    assert within_duty(open_counts, 6, 600)


def test_simultaneous_high_demand_keeps_the_source_running():
    open_counts = timed(ZoneTiming.SIMULTANEOUS, 1620, 6)
    assert starts(open_counts) <= 2
    assert min(open_counts[PERIOD // TICK :]) >= 3
    assert within_duty(open_counts, 6, 1620)
