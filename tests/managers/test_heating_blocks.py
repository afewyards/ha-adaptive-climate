from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from custom_components.adaptive_climate.managers.heating_blocks import BlockLog, build_heating_blocks

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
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
