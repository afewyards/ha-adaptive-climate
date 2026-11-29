"""Real-time arming and the cycle-mode disarm exclusion of UndershootDetector."""

import math

import pytest

from custom_components.adaptive_climate.adaptive.cycle_analysis import CycleMetrics
from custom_components.adaptive_climate.adaptive.undershoot_detector import UndershootDetector
from custom_components.adaptive_climate.const import (
    HeatingType,
    UNDERSHOOT_THRESHOLDS,
    UNDERSHOOT_TBT_DECAY_TAU,
    get_convergence_thresholds,
)

AT_BASELINE = {"current_ki": 0.01, "physics_baseline_ki": 0.01}


def failing_cycle(heating_type=HeatingType.FLOOR_HYDRONIC):
    return CycleMetrics(
        rise_time=None,
        settling_time=None,
        undershoot=UNDERSHOOT_THRESHOLDS[heating_type]["undershoot_threshold"] + 0.1,
        overshoot=None,
        starting_delta=UNDERSHOOT_THRESHOLDS[heating_type]["undershoot_threshold"] + 0.5,
    )


@pytest.fixture
def detector():
    return UndershootDetector(HeatingType.FLOOR_HYDRONIC)


class TestArming:
    """Real-time mode pauses after an open contact or a target rise."""

    def test_restored_debt_survives_the_first_tick(self):
        detector = UndershootDetector(HeatingType.FLOOR_HYDRONIC)
        detector.thermal_debt = 1.5

        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)

        decay = math.exp(-60.0 / UNDERSHOOT_TBT_DECAY_TAU[HeatingType.FLOOR_HYDRONIC])
        assert detector.thermal_debt == pytest.approx(1.5 * decay + 60.0 / 3600.0)

    def test_room_that_never_reaches_target_triggers(self):
        detector = UndershootDetector(HeatingType.FLOOR_HYDRONIC)
        for _ in range(16 * 60):
            detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.should_adjust_ki(cycles_completed=0, **AT_BASELINE)

    def test_open_contact_on_the_first_tick_disarms(self):
        detector = UndershootDetector(HeatingType.FLOOR_HYDRONIC)
        detector.thermal_debt = 1.5

        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5, contact_open=True)
        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.thermal_debt == 0.0

    def test_open_contact_clears_and_blocks_until_target(self, detector):
        detector.update_realtime(temp=18.0, setpoint=20.0, dt_seconds=3600.0, cold_tolerance=0.5)
        assert detector.thermal_debt > 0

        detector.update_realtime(temp=17.0, setpoint=20.0, dt_seconds=3600.0, cold_tolerance=0.5, contact_open=True)
        assert detector.time_below_target == 0.0
        assert detector.thermal_debt == 0.0

        # Window closed but the room is still recovering
        detector.update_realtime(temp=17.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.thermal_debt == 0.0

        # Within tolerance even with the contact open does not re-arm
        detector.update_realtime(temp=19.8, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5, contact_open=True)
        detector.update_realtime(temp=18.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.thermal_debt == 0.0

        detector.update_realtime(temp=19.8, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        detector.update_realtime(temp=18.0, setpoint=20.0, dt_seconds=3600.0, cold_tolerance=0.5)
        assert detector.thermal_debt == pytest.approx(2.0, abs=0.01)

    def test_target_increase_disarms(self, detector):
        detector.update(temp=18.0, setpoint=20.0, dt_seconds=3600.0, cold_tolerance=0.5)
        assert detector.thermal_debt > 0

        # Night setback ends: target rises while the room is still cold
        detector.update(temp=18.0, setpoint=21.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.thermal_debt == 0.0
        detector.update(temp=19.0, setpoint=21.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.thermal_debt == 0.0

        detector.update(temp=20.6, setpoint=21.0, dt_seconds=60.0, cold_tolerance=0.5)
        detector.update(temp=19.0, setpoint=21.0, dt_seconds=3600.0, cold_tolerance=0.5)
        assert detector.thermal_debt == pytest.approx(2.0, abs=0.01)

    def test_target_decrease_keeps_accumulating(self, detector):
        detector.update(temp=17.0, setpoint=20.0, dt_seconds=3600.0, cold_tolerance=0.5)
        before = detector.time_below_target

        detector.update(temp=17.0, setpoint=19.5, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.time_below_target > before

    @pytest.mark.parametrize("heating_type", list(HeatingType))
    def test_rearms_once_disarmed_longer_than_rise_time_max(self, heating_type):
        limit = get_convergence_thresholds(heating_type)["rise_time_max"] * 60.0
        detector = UndershootDetector(heating_type)
        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=0.0, cold_tolerance=0.3)
        detector.update_realtime(temp=19.0, setpoint=21.0, dt_seconds=0.0, cold_tolerance=0.3)

        detector.update_realtime(temp=19.0, setpoint=21.0, dt_seconds=limit, cold_tolerance=0.3)
        assert detector.time_below_target == 0.0

        detector.update_realtime(temp=19.0, setpoint=21.0, dt_seconds=60.0, cold_tolerance=0.3)
        assert detector.time_below_target == pytest.approx(60.0)

    def test_tick_spanning_the_timeout_counts_only_the_excess(self, detector):
        limit = get_convergence_thresholds(HeatingType.FLOOR_HYDRONIC)["rise_time_max"] * 60.0
        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=0.0, cold_tolerance=0.3)
        detector.update_realtime(temp=17.0, setpoint=21.0, dt_seconds=0.0, cold_tolerance=0.3)

        detector.update_realtime(temp=17.0, setpoint=21.0, dt_seconds=limit + 120.0, cold_tolerance=0.3)

        assert detector.time_below_target == pytest.approx(120.0)
        assert detector.thermal_debt == pytest.approx(4.0 * 120.0 / 3600.0)

    def test_open_contact_keeps_restarting_the_timeout(self, detector):
        limit = get_convergence_thresholds(HeatingType.FLOOR_HYDRONIC)["rise_time_max"] * 60.0
        for _ in range(3):
            detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=limit, cold_tolerance=0.5, contact_open=True)

        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=limit, cold_tolerance=0.5)
        assert detector.time_below_target == 0.0

        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.time_below_target == pytest.approx(60.0)

    def test_saturated_output_adds_nothing_after_a_timeout_rearm(self, detector):
        limit = get_convergence_thresholds(HeatingType.FLOOR_HYDRONIC)["rise_time_max"] * 60.0
        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=0.0, cold_tolerance=0.5, contact_open=True)
        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=limit + 60.0, cold_tolerance=0.5, saturated=True)
        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=3600.0, cold_tolerance=0.5, saturated=True)
        assert detector.time_below_target == 0.0

        detector.update_realtime(temp=19.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        assert detector.time_below_target == pytest.approx(60.0)


class TestCycleModeExclusions:
    """A cycle is not an approach failure when real-time mode was disarmed since the previous cycle."""

    def rearm(self, detector, setpoint=20.0):
        detector.update_realtime(temp=setpoint, setpoint=setpoint, dt_seconds=60.0, cold_tolerance=0.5)

    def test_cycle_after_open_contact_is_not_a_failure(self, detector):
        detector.add_cycle(failing_cycle())
        detector.update_realtime(temp=17.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5, contact_open=True)
        self.rearm(detector)

        detector.add_cycle(failing_cycle())
        assert detector.consecutive_undershoot_cycles == 1

        detector.add_cycle(failing_cycle())
        assert detector.consecutive_undershoot_cycles == 2

    def test_cycle_after_a_target_rise_is_not_a_failure(self, detector):
        detector.update_realtime(temp=19.8, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5)
        detector.add_cycle(failing_cycle())
        detector.update_realtime(temp=19.8, setpoint=21.0, dt_seconds=60.0, cold_tolerance=0.5)
        self.rearm(detector, 21.0)

        detector.add_cycle(failing_cycle())
        assert detector.consecutive_undershoot_cycles == 1

        detector.add_cycle(failing_cycle())
        assert detector.consecutive_undershoot_cycles == 2

    def test_cycles_while_still_disarmed_are_not_failures(self, detector):
        detector.update_realtime(temp=17.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5, contact_open=True)
        detector.add_cycle(failing_cycle())
        detector.add_cycle(failing_cycle())
        assert detector.consecutive_undershoot_cycles == 0

    def test_clean_cycle_while_disarmed_still_resets_streak(self, detector):
        detector.add_cycle(failing_cycle())
        detector.update_realtime(temp=17.0, setpoint=20.0, dt_seconds=60.0, cold_tolerance=0.5, contact_open=True)
        clean = CycleMetrics(rise_time=20.0, settling_time=5.0, undershoot=0.1, overshoot=0.2, starting_delta=1.0)
        detector.add_cycle(clean)
        assert detector.consecutive_undershoot_cycles == 0
