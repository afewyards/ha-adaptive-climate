"""Tests for the shared period clock of zones that share equipment."""

import logging

import pytest

from custom_components.adaptive_climate.const import ZoneTiming
from custom_components.adaptive_climate.managers.zone_timing import ZoneTimingManager, ZoneTimingSet


def seq():
    """Sequential set, period 2700 s, members a, b, c with handover 120 and no flows or area."""
    s = ZoneTimingSet("seq", ZoneTiming.SEQUENTIAL, 2700, {})
    for zid in "abc":
        s.add_member(zid, 120, 0)
    return s


def test_first_period_has_no_plan_and_zones_chain_as_late_demand():
    s = seq()
    s.report("a", "heat", 900, 0)
    s.report("b", "heat", 900, 0)
    assert s.may_start("a", 0, due_at=0)
    s.mark_started("a", 0)
    assert not s.may_start("b", 60, due_at=0)
    assert s.may_start("b", 780, due_at=0)


def test_plan_at_rollover_gives_chain_slots():
    s = seq()
    for zid in "abc":
        s.report(zid, "heat", 900, 0)
    assert s.may_start("a", 2700, due_at=2700)
    assert not s.may_start("c", 2700 + 779, due_at=2700)
    assert s.may_start("c", 2700 + 780, due_at=2700)  # equal weights: order a, c, b
    assert s.may_start("b", 2700 + 1560, due_at=2700)


def test_one_start_per_period():
    s = seq()
    s.report("a", "heat", 900, 0)
    s.mark_started("a", 0)
    assert not s.may_start("a", 1500, due_at=1500)
    assert s.may_start("a", 2700, due_at=1500)


def test_start_decided_before_a_rollover_does_not_use_up_the_new_period():
    s = seq()
    s.report("a", "heat", 900, 0)
    s.mark_started("a", 0)
    s.report("b", "heat", 900, 2699.5)
    assert s.may_start("b", 2699.5, due_at=2699.5)
    s.report("a", "heat", 900, 2700.5)  # another zone rolls the clock over while b turns on
    s.mark_started("b", 2699.5)
    assert s.may_start("b", 2700 + 780, due_at=2700 + 780)


def test_wait_cap_starts_a_zone_one_period_after_its_own_timer():
    s = seq()
    s.report("a", "heat", 900, 0)
    s.report("b", "heat", 900, 0)
    assert s.may_start("a", 0, due_at=0)
    s.mark_started("a", 0)
    assert not s.may_start("b", 100, due_at=-2500)
    assert s.may_start("b", 100, due_at=-2600)


def test_zone_that_stops_reporting_drops_out_of_the_plan():
    s = seq()
    for zid in "abc":
        s.report(zid, "heat", 900, 0)
    s.report("a", "heat", 900, 2700)
    s.report("b", "heat", 900, 2700)  # c silent
    assert s.may_start("b", 5400 + 780, due_at=5400)  # b follows a directly


def test_stall_of_several_periods_rolls_over_once():
    s = seq()
    s.report("a", "heat", 900, 0)
    s.mark_started("a", 0)
    assert s.may_start("a", 2700 * 5 + 10, due_at=2700 * 5)
    s.mark_started("a", 2700 * 5 + 10)
    assert not s.may_start("a", 2700 * 5 + 1000, due_at=2700 * 5 + 1000)


def test_heat_and_cool_are_planned_separately():
    s = seq()
    s.report("a", "heat", 900, 0)
    s.report("b", "cool", 900, 0)
    assert s.may_start("a", 2700, due_at=2700) and s.may_start("b", 2700, due_at=2700)


def test_simultaneous_late_demand_starts_right_away():
    s = ZoneTimingSet("x", ZoneTiming.SIMULTANEOUS, 2700, {})
    s.add_member("a", 120, 0)
    s.add_member("b", 120, 0)
    s.report("a", "heat", 900, 0)
    assert s.may_start("a", 0, due_at=0)
    s.mark_started("a", 0)
    s.report("b", "heat", 900, 400)
    assert s.may_start("b", 400, due_at=400)


def test_asking_without_demand_does_not_take_a_slot_outside_the_chain():
    s = seq()
    assert s.may_start("a", 0, due_at=0)
    s.report("a", "heat", 900, 0)
    assert s.may_start("a", 0, due_at=0)
    s.report("b", "heat", 900, 0)
    assert not s.may_start("b", 20, due_at=0)


def test_late_joiner_on_a_wrapped_chain_starts_now_and_keeps_the_chain_end():
    s = seq()
    s.add_member("d", 120, 0)
    for zid, on_time in (("a", 2000), ("b", 2000), ("c", 900), ("d", 900)):
        s.report(zid, "heat", on_time, 0)
    assert s.may_start("a", 0, due_at=0)
    assert not s.may_start("b", 0, due_at=0)  # chain now ends past the period
    assert s.may_start("c", 100, due_at=100)
    assert s.may_start("d", 200, due_at=200)  # a shortened chain would hold d back


def test_clock_advances_by_whole_periods_after_a_stall():
    s = seq()
    s.report("a", "heat", 900, 0)
    for zid in "ab":
        s.report(zid, "heat", 900, 2700 * 5 + 10)
    assert s.may_start("a", 2700 * 6, due_at=2700 * 6)
    assert not s.may_start("b", 2700 * 6 + 779, due_at=2700 * 6)
    assert s.may_start("b", 2700 * 6 + 780, due_at=2700 * 6)  # measured from 2700 * 6, not 10 s later


def test_independent_strategy_is_rejected():
    with pytest.raises(ValueError):
        ZoneTimingSet("x", ZoneTiming.INDEPENDENT, 2700, {})


def test_set_with_one_member_follows_the_zone_own_timer():
    s = ZoneTimingSet("x", ZoneTiming.SEQUENTIAL, 2700, {})
    s.add_member("a", 120, 0)
    assert not s.may_start("a", 100, due_at=200) and s.may_start("a", 200, due_at=200)


def test_weight_falls_back_from_flow_to_area_to_one(caplog):
    caplog.set_level(logging.INFO)
    s = ZoneTimingSet("x", ZoneTiming.SEQUENTIAL, 2700, {"a": 6.0}, max_flow=7.0)
    s.add_member("a", 120, 30)
    s.add_member("b", 120, 10)
    s.add_member("c", 120, 20)
    for zid in "abc":
        s.report(zid, "heat", 900, 0)
    assert s.may_start("a", 2700, due_at=2700)  # area order: a(30), b(10), c(20)
    assert s.may_start("b", 2700 + 780, due_at=2700)
    assert not s.may_start("c", 2700 + 780, due_at=2700)
    assert caplog.text.count("max_flow") == 1  # ignored once, zones keep running


def test_join_picks_manifold_set_house_set_or_none():
    house = ZoneTimingSet("house", ZoneTiming.SEQUENTIAL, 2700, {})
    floor = ZoneTimingSet("floor", ZoneTiming.SEQUENTIAL, 2700, {})
    m = ZoneTimingManager(house, {"climate.a": floor, "climate.b": None})
    assert m.join("climate.a", 2700, 120, 0) is floor
    assert m.join("climate.b", 2700, 120, 0) is None
    assert m.join("climate.c", 2700, 120, 0) is house
    assert m.join("climate.d", 3300, 120, 0) is None  # own PWM period


def planned():
    """seq() in its second period: slots a 0, c 780, b 1560, each 900 s; a has started."""
    s = seq()
    for zid in "abc":
        s.report(zid, "heat", 900, 0)
    assert s.may_start("a", 2700, due_at=2700)
    s.mark_started("a", 2700)
    return s


def test_next_pulse_is_brought_forward_when_the_last_open_valve_closes_early():
    s = planned()
    s.report("a", "heat", 500, 2700 + 300, closes_at=2700 + 500)
    assert not s.may_start("c", 2700 + 379, due_at=2700)  # a still open for more than the handover
    assert s.may_start("c", 2700 + 380, due_at=2700)


def test_pulse_is_not_brought_forward_while_another_valve_stays_open():
    s = planned()
    s.report("a", "heat", 500, 2700 + 300, closes_at=2700 + 500)
    s.report("b", "heat", 900, 2700 + 300, closes_at=2700 + 1200)
    assert not s.may_start("c", 2700 + 400, due_at=2700)


def test_pulse_is_brought_forward_a_quarter_period_at_most():
    s = planned()
    s.report("a", "heat", 100, 2700 + 60, closes_at=2700 + 100)
    assert not s.may_start("c", 2700 + 104, due_at=2700)  # slot 676 s away
    assert s.may_start("c", 2700 + 105, due_at=2700)


def test_only_one_zone_is_brought_forward_on_a_closing_valve():
    s = planned()
    s.report("a", "heat", 500, 2700 + 300, closes_at=2700 + 500)
    s.report("b", "heat", 900, 2700 + 300)
    s._offsets["heat"]["b"] = 900  # both within reach
    assert s.may_start("c", 2700 + 400, due_at=2700)
    s.mark_started("c", 2700 + 400)
    assert not s.may_start("b", 2700 + 401, due_at=2700)


def test_valve_that_closed_without_reporting_brings_nothing_forward():
    s = planned()
    s.report("a", "heat", 500, 2700 + 60, closes_at=2700 + 100)
    assert not s.may_start("c", 2700 + 300, due_at=2700)


def test_zone_without_demand_is_not_brought_forward():
    s = planned()
    s.report("a", "heat", 500, 2700 + 300, closes_at=2700 + 500)
    s.report("c", "heat", 0, 2700 + 300)
    assert not s.may_start("c", 2700 + 400, due_at=2700)


def all_started():
    s = planned()
    for zid in "cb":
        s.mark_started(zid, 2700 + 1)
    s.report("a", "heat", 900, 2700 + 900)
    s.report("c", "heat", 900, 2700 + 1680)
    s.report("b", "heat", 900, 5000, closes_at=5160)
    return s


def test_next_period_pulse_starts_early_when_the_last_valve_closes_before_the_rollover():
    s = all_started()
    assert not s.may_start("a", 5039, due_at=5400)
    assert s.may_start("a", 5040, due_at=5400)
    s.mark_started("a", 5040)
    assert not s.may_start("c", 5100, due_at=5400)  # a is open now
    s.report("a", "heat", 900, 5400, closes_at=5940)
    assert not s.may_start("a", 5400, due_at=5400)  # it was this period's pulse
    assert s.may_start("c", 5400 + 780, due_at=5400)


def test_next_period_pulse_does_not_start_more_than_a_quarter_period_early():
    s = all_started()
    s.report("b", "heat", 900, 4000, closes_at=4100)
    assert not s.may_start("a", 4050, due_at=5400)


def test_next_period_pulse_waits_while_a_planned_pulse_is_pending():
    s = planned()
    s.mark_started("c", 2700 + 1)
    s.report("c", "heat", 900, 5000, closes_at=5160)
    assert not s.may_start("a", 5100, due_at=5400)  # b has not had its pulse


def test_simultaneous_set_starts_nothing_early():
    s = ZoneTimingSet("sim", ZoneTiming.SIMULTANEOUS, 2700, {})
    for zid in "ab":
        s.add_member(zid, 120, 0)
        s.report(zid, "heat", 900, 0)
    s.mark_started("a", 0)
    s.mark_started("b", 0)
    s.report("b", "heat", 900, 2500, closes_at=2600)
    assert not s.may_start("a", 2550, due_at=2700)


def test_planned_start_is_the_period_start_plus_the_offset():
    s = seq()
    for zid in "abc":
        s.report(zid, "heat", 900, 0)
    s.may_start("a", 2700, due_at=2700)
    assert s.planned_start("c", "heat") == 2700 + 780


def test_planned_start_is_none_without_a_plan():
    s = seq()
    s.report("a", "heat", 900, 0)
    assert s.planned_start("a", "heat") is None
    assert s.planned_start("a", "cool") is None


def test_planned_start_is_none_once_the_zone_has_started():
    s = seq()
    for zid in "abc":
        s.report(zid, "heat", 900, 0)
    s.may_start("a", 2700, due_at=2700)
    s.mark_started("c", 2700 + 780)
    assert s.planned_start("c", "heat") is None
