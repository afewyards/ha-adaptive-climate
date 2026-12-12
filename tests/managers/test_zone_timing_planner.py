"""Tests for the zone timing planner."""

import pytest

from custom_components.adaptive_climate.managers.zone_timing_planner import PlanZone, plan

P = 2700.0


def z(i: str, on: float, w: float = 1.0, h: float = 120.0) -> PlanZone:
    return PlanZone(i, on, w, h)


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
    first_a = {k for k, v in a.offsets.items() if v == 0}
    first_b = {k for k, v in b.offsets.items() if v == 0}
    assert first_a == first_b == {"a", "c"}


def test_max_load_leaves_a_fitting_chain_alone():
    r = plan([z("bed", 600, 6), z("study", 600, 2.5), z("bath", 600, 2)], P, "sequential", max_load=7)
    assert r.offsets == {"bed": 0, "study": 480, "bath": 960}
    assert not r.over_limit


def test_max_load_keeps_the_big_zone_alone_when_wrapping():
    r = plan([z("bed", 1200, 6), z("study", 1200, 2.5), z("bath", 1200, 2)], P, "sequential", max_load=7)
    assert r.offsets == {"bed": 0, "study": 1080, "bath": 1080}
    assert not r.over_limit


def test_max_load_goes_over_when_nothing_fits():
    r = plan([z("bed", 2400, 6), z("study", 2400, 2.5), z("bath", 2400, 2)], P, "sequential", max_load=7)
    assert r.over_limit
    assert set(r.offsets) == {"bed", "study", "bath"}


def test_unknown_strategy_raises():
    with pytest.raises(ValueError):
        plan([z("a", 900)], P, "independent")


def test_max_load_ignores_float_noise_between_chained_pulses():
    # (959.6 - 169.8) + 169.8 lands just below 959.6, which must not count as overlap
    r = plan([z("a", 959.6, 6, h=241.0), z("b", 959.6, 6, h=169.8)], P, "sequential", max_load=7)
    assert r.offsets == {"a": 0, "b": pytest.approx(789.8)}
    assert not r.over_limit


def test_max_load_equal_to_the_sum_of_two_flows_fits():
    # 4.2 + 2.1 == 6.300000000000001
    r = plan([z("a", 1200, 6), z("b", 1200, 4.2), z("c", 1200, 2.1)], P, "sequential", max_load=6.3)
    assert r.offsets == {"a": 0, "b": 1080, "c": 1080}
    assert not r.over_limit


def test_max_load_falls_back_to_the_lowest_peak_not_the_first_candidate():
    r = plan([z("a", 1800, 6), z("b", 600, 2), z("c", 900, 1)], P, "sequential", max_load=2.5)
    assert r.offsets == {"a": 0, "b": 1680, "c": 1680}
    assert r.over_limit


def test_simultaneous_two_waves_exactly_at_the_cover_point():
    zones = [z("a", 1000, 4, h=240), z("b", 1410, 3, h=60), z("c", 1410, 2, h=240), z("d", 500, 1, h=120)]
    assert plan(zones, P, "simultaneous").offsets == {"a": 0, "c": 0, "b": 1290, "d": 1290}


def test_simultaneous_second_wave_never_starts_before_the_period():
    r = plan([z("a", 100, 2), z("b", 2800, 1, h=150)], P, "simultaneous")
    assert r.offsets == {"a": 0, "b": 0}
