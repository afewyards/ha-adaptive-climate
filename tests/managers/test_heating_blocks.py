from datetime import datetime, timedelta, timezone
from homeassistant.components.climate import HVACMode
from unittest.mock import MagicMock, patch

from custom_components.adaptive_climate.managers.heating_blocks import BlockLog, build_heating_blocks

T0 = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
M = timedelta(minutes=1)


def test_open_then_close_gives_one_block():
    log = BlockLog(900)
    log.record(True, T0)
    log.record(False, T0 + 5 * M)
    assert log.recent(T0 + 6 * M) == [[T0.isoformat(), (T0 + 5 * M).isoformat()]]


def test_open_block_has_no_end():
    log = BlockLog(900)
    log.record(True, T0)
    assert log.recent(T0) == [[T0.isoformat(), None]]


def test_repeated_calls_are_ignored():
    log = BlockLog(900)
    log.record(True, T0)
    log.record(True, T0 + M)
    log.record(False, T0 + 2 * M)
    log.record(False, T0 + 3 * M)
    assert log.recent(T0 + 4 * M) == [[T0.isoformat(), (T0 + 2 * M).isoformat()]]


def test_drops_blocks_older_than_three_periods():
    log = BlockLog(900)
    log.record(True, T0)
    log.record(False, T0 + M)
    assert log.recent(T0 + timedelta(seconds=3 * 900 + 1)) == []


def test_keeps_at_most_eight():
    log = BlockLog(900)
    for i in range(10):
        log.record(True, T0 + 2 * i * M)
        log.record(False, T0 + (2 * i + 1) * M)
    recent = log.recent(T0 + 20 * M)
    assert len(recent) == 8
    assert recent[-1][0] == (T0 + 18 * M).isoformat()


def _thermostat(pwm, log):
    t = MagicMock()
    t._pwm = pwm
    t._block_log = log
    t._heater_controller.pwm_controller = None
    t.hvac_mode = HVACMode.HEAT
    return t


def test_attribute_absent_without_pwm():
    assert build_heating_blocks(_thermostat(0, None)) is None


def test_attribute_present_when_off():
    with patch("custom_components.adaptive_climate.managers.heating_blocks.dt_util.utcnow", return_value=T0 + 2 * M):
        _check_off()


def _check_off():
    log = BlockLog(900)
    log.record(True, T0)
    log.record(False, T0 + M)
    result = build_heating_blocks(_thermostat(900, log))
    assert result is not None
    assert result["period"] == 900
    assert result["open_until"] is None and result["next_open_at"] is None
    assert len(result["recent"]) == 1


def test_still_open_block_is_kept_however_old():
    log = BlockLog(900)
    log.record(True, T0)
    assert log.recent(T0 + timedelta(hours=5)) == [[T0.isoformat(), None]]


def test_times_are_converted_from_monotonic_to_utc():
    now = T0 + 2 * M
    pwm = MagicMock()
    pwm.closes_at = 1000.0 + 300
    pwm.next_open_at = 1000.0 + 900
    log = BlockLog(900)
    log.record(True, T0)
    thermostat = _thermostat(900, log)
    thermostat._heater_controller.pwm_controller = pwm
    with (
        patch("custom_components.adaptive_climate.managers.heating_blocks.dt_util.utcnow", return_value=now),
        patch("custom_components.adaptive_climate.managers.heating_blocks.time.monotonic", return_value=1000.0),
    ):
        result = build_heating_blocks(thermostat)
    assert result is not None
    assert result["open_until"] == (now + timedelta(seconds=300)).isoformat()
    assert result["next_open_at"] == (now + timedelta(seconds=900)).isoformat()


def test_no_pwm_controller_gives_no_times():
    thermostat = _thermostat(900, BlockLog(900))
    thermostat._heater_controller = None
    result = build_heating_blocks(thermostat)
    assert result is not None
    assert result["open_until"] is None and result["next_open_at"] is None


def _times(is_open, closes_at, next_open_at, hvac_mode=HVACMode.HEAT):
    log = BlockLog(900)
    if is_open:
        log.record(True, T0)
    pwm = MagicMock()
    pwm.closes_at = closes_at
    pwm.next_open_at = next_open_at
    thermostat = _thermostat(900, log)
    thermostat._heater_controller.pwm_controller = pwm
    thermostat.hvac_mode = hvac_mode
    with (
        patch("custom_components.adaptive_climate.managers.heating_blocks.dt_util.utcnow", return_value=T0),
        patch("custom_components.adaptive_climate.managers.heating_blocks.time.monotonic", return_value=1000.0),
    ):
        result = build_heating_blocks(thermostat)
    assert result is not None
    return result["open_until"], result["next_open_at"]


def _at(seconds):
    return (T0 + timedelta(seconds=seconds)).isoformat()


def test_closed_valve_has_no_open_until():
    assert _times(False, 900.0, 1500.0) == (None, _at(500))


def test_off_zone_has_no_times():
    assert _times(True, 1300.0, 1900.0, HVACMode.OFF) == (None, None)


def test_open_valve_with_stale_due_time_has_no_next_open():
    assert _times(True, 1300.0, 900.0) == (_at(300), None)
    assert _times(True, 1300.0, 1200.0) == (_at(300), None)


def test_open_valve_keeps_next_open_after_its_close():
    assert _times(True, 1300.0, 1900.0) == (_at(300), _at(900))


def test_closed_valve_waiting_for_its_slot_keeps_a_past_next_open():
    assert _times(False, None, 900.0) == (None, _at(-100))
