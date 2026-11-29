"""Integration tests for undershoot detection in climate control loop.

This module tests the integration of UndershootDetector with the climate control
loop, verifying that Ki adjustments are properly triggered and applied when
temperature remains below setpoint for extended periods.
"""

from __future__ import annotations

import pytest
import time
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

from custom_components.adaptive_climate.const import (
    HeatingType,
    MIN_CYCLES_FOR_LEARNING,
    SEVERE_UNDERSHOOT_MULTIPLIER,
    UNDERSHOOT_THRESHOLDS,
)
from custom_components.adaptive_climate.adaptive.learning import AdaptiveLearner
from custom_components.adaptive_climate.pid_controller import PID
from homeassistant.components.climate import HVACMode


@pytest.fixture
def mock_hass():
    """Create a mock Home Assistant instance."""
    hass = MagicMock()
    hass.data = {
        "adaptive_climate": {
            "coordinator": MagicMock(),
            "debug": True,  # Enable debug mode for full attribute visibility
        }
    }
    return hass


@pytest.fixture
def adaptive_learner():
    """Create an AdaptiveLearner instance."""
    return AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)


@pytest.fixture
def pid_controller():
    """Create a PID controller instance."""
    return PID(
        kp=100.0,
        ki=10.0,
        kd=5.0,
        ke=0.0,
        out_min=0.0,
        out_max=100.0,
        sampling_period=60,
        cold_tolerance=0.5,
        hot_tolerance=0.5,
        heating_type=HeatingType.FLOOR_HYDRONIC,
    )


@pytest.fixture
def mock_thermostat(mock_hass, adaptive_learner, pid_controller):
    """Create a mock thermostat with undershoot detection enabled."""
    thermostat = MagicMock()
    thermostat.hass = mock_hass
    thermostat.entity_id = "climate.bedroom"
    thermostat._zone_id = "bedroom"
    thermostat._hvac_mode = HVACMode.HEAT
    thermostat._current_temp = 18.0
    thermostat._target_temp = 20.0
    thermostat._cold_tolerance = 0.5
    thermostat._last_control_time = time.monotonic()
    thermostat._pid_controller = pid_controller
    thermostat._ki = pid_controller.ki
    thermostat.async_write_ha_state = MagicMock()

    # Set up coordinator with zone data
    zone_data = {"adaptive_learner": adaptive_learner}
    mock_hass.data["adaptive_climate"]["coordinator"].get_zone_data.return_value = zone_data

    return thermostat


class TestUndershootDetectionIntegration:
    """Test undershoot detector integration with climate control loop."""

    def test_updates_detector_on_each_control_loop(self, mock_thermostat, adaptive_learner):
        """Test that detector is updated on each control loop iteration."""
        from custom_components.adaptive_climate.climate_control import ClimateControlMixin

        # Simulate control loop calling update_undershoot_detector
        current_time = time.monotonic()
        dt_seconds = current_time - mock_thermostat._last_control_time

        # Initial state
        detector = adaptive_learner.undershoot_detector
        assert detector.time_below_target == 0.0
        assert detector.thermal_debt == 0.0

        # Update detector (simulating what happens in _async_control_heating)
        adaptive_learner.update_undershoot_detector(
            temp=mock_thermostat._current_temp,
            setpoint=mock_thermostat._target_temp,
            dt_seconds=dt_seconds,
            cold_tolerance=mock_thermostat._cold_tolerance,
        )

        # Verify detector was updated
        assert detector.time_below_target > 0.0
        assert detector.thermal_debt > 0.0

    def test_ki_adjustment_scales_integral(self, mock_thermostat, adaptive_learner, pid_controller):
        """Test that Ki adjustment properly scales integral to prevent output spike."""
        # Set up conditions for Ki adjustment
        detector = adaptive_learner.undershoot_detector

        # Accumulate significant debt and time (4+ hours, 2+ °C·h)
        # Floor hydronic threshold: 4.0 hours, 2.0 °C·h
        # Use 4 hours with 0.6°C error to trigger time threshold
        detector.time_below_target = 4.0 * 3600.0  # 4 hours in seconds
        detector.thermal_debt = 2.4  # 0.6 * 4 hours

        # Set integral to non-zero value
        pid_controller.integral = 50.0
        old_ki = pid_controller.ki
        old_integral = pid_controller.integral

        # Check for adjustment (no cycles completed yet)
        new_ki = adaptive_learner.check_undershoot_adjustment(cycles_completed=0, current_ki=old_ki, physics_ki=10.0)

        # Verify adjustment was recommended
        assert new_ki is not None
        assert new_ki > old_ki

        # Simulate what climate_control.py does
        scale_factor = old_ki / new_ki
        pid_controller.scale_integral(scale_factor)
        pid_controller.ki = new_ki

        # Verify integral was scaled to maintain same output contribution
        expected_integral = old_integral * scale_factor
        assert abs(pid_controller.integral - expected_integral) < 0.01

        # Verify Ki was updated
        assert pid_controller.ki == new_ki

    def test_no_adjustment_when_enough_cycles_completed_without_severe_undershoot(
        self, mock_thermostat, adaptive_learner
    ):
        """Test that detector does not trigger adjustments after MIN_CYCLES when undershoot is not severe."""
        # Set up conditions for Ki adjustment - but NOT severe undershoot
        detector = adaptive_learner.undershoot_detector
        detector.time_below_target = 4.0 * 3600.0  # 4 hours - meets time threshold
        detector.thermal_debt = 2.4  # Above threshold but < severe (4.0)

        # Check with no completed cycles - should adjust
        new_ki = adaptive_learner.check_undershoot_adjustment(cycles_completed=0, current_ki=10.0, physics_ki=10.0)
        assert new_ki is not None

        # Reset for next test
        detector.last_adjustment_time = None

        # Check with few cycles - should still adjust (< MIN_CYCLES_FOR_LEARNING)
        new_ki = adaptive_learner.check_undershoot_adjustment(cycles_completed=3, current_ki=10.0, physics_ki=10.0)
        assert new_ki is not None

        # Reset for next test
        detector.last_adjustment_time = None

        # Accumulate moderate debt (not severe)
        detector.time_below_target = 8.0 * 3600.0  # 8 hours
        detector.thermal_debt = 3.5  # Above threshold but < severe (4.0)

        # Check with MIN_CYCLES completed - should NOT adjust (normal learning handles it)
        new_ki = adaptive_learner.check_undershoot_adjustment(
            cycles_completed=MIN_CYCLES_FOR_LEARNING, current_ki=10.0, physics_ki=10.0
        )
        assert new_ki is None

    def test_last_boost_is_clamped_to_the_ki_cap(self, mock_thermostat, adaptive_learner):
        """The boost that would pass 3x the physics Ki stops exactly at 3x; the next one is blocked."""
        detector = adaptive_learner.undershoot_detector
        detector.time_below_target = 4.0 * 3600.0
        detector.thermal_debt = 2.4

        new_ki = adaptive_learner.check_undershoot_adjustment(cycles_completed=0, current_ki=29.0, physics_ki=10.0)
        assert new_ki == pytest.approx(30.0)

        detector.last_adjustment_time = None
        detector.thermal_debt = 2.4
        assert (
            adaptive_learner.check_undershoot_adjustment(cycles_completed=0, current_ki=30.0, physics_ki=10.0) is None
        )

    def test_no_boost_without_a_physics_baseline(self, mock_thermostat, adaptive_learner):
        detector = adaptive_learner.undershoot_detector
        detector.time_below_target = 4.0 * 3600.0
        detector.thermal_debt = 2.4

        assert adaptive_learner.check_undershoot_adjustment(cycles_completed=0, current_ki=10.0) is None
        assert detector.last_adjustment_time is None

    def test_failing_cycles_count_with_a_realistic_starting_delta(self):
        """A cycle that stalls 0.6° short started at least that far below target."""
        from custom_components.adaptive_climate.adaptive.cycle_analysis import CycleMetrics

        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        for _ in range(10):
            learner.add_cycle_metrics(
                CycleMetrics(rise_time=None, overshoot=None, undershoot=0.6, settling_time=45.0, starting_delta=0.8)
            )
        assert learner.undershoot_detector.consecutive_undershoot_cycles == 10

    def test_cooling_cycle_does_not_clear_a_disarm(self, adaptive_learner):
        from custom_components.adaptive_climate.adaptive.cycle_analysis import CycleMetrics
        from custom_components.adaptive_climate.helpers.hvac_mode import get_hvac_cool_mode

        failing = CycleMetrics(rise_time=None, overshoot=None, undershoot=0.6, settling_time=90.0, starting_delta=1.0)
        adaptive_learner.update_undershoot_detector(17.0, 20.0, 60.0, 0.5, contact_open=True)
        adaptive_learner.update_undershoot_detector(20.0, 20.0, 60.0, 0.5)

        adaptive_learner.add_cycle_metrics(failing, mode=get_hvac_cool_mode())
        adaptive_learner.add_cycle_metrics(failing)
        assert adaptive_learner.undershoot_detector.consecutive_undershoot_cycles == 0

        adaptive_learner.add_cycle_metrics(failing)
        assert adaptive_learner.undershoot_detector.consecutive_undershoot_cycles == 1

    def test_resets_on_temperature_recovery(self, mock_thermostat, adaptive_learner):
        """Test that detector resets when temperature rises above setpoint."""
        detector = adaptive_learner.undershoot_detector

        # Accumulate debt
        adaptive_learner.update_undershoot_detector(
            temp=18.0,
            setpoint=20.0,
            dt_seconds=3600.0,  # 1 hour
            cold_tolerance=0.5,
        )

        assert detector.time_below_target > 0.0
        assert detector.thermal_debt > 0.0

        # Temperature rises above setpoint
        adaptive_learner.update_undershoot_detector(
            temp=20.5,
            setpoint=20.0,
            dt_seconds=60.0,
            cold_tolerance=0.5,
        )

        # Verify reset
        assert detector.time_below_target == 0.0
        assert detector.thermal_debt == 0.0

    def test_holds_state_within_tolerance_band(self, mock_thermostat, adaptive_learner):
        """Test that detector holds state when within tolerance band."""
        detector = adaptive_learner.undershoot_detector

        # Accumulate some debt
        adaptive_learner.update_undershoot_detector(
            temp=18.0,
            setpoint=20.0,
            dt_seconds=1800.0,  # 30 minutes
            cold_tolerance=0.5,
        )

        time_after_first = detector.time_below_target
        debt_after_first = detector.thermal_debt

        # Move into tolerance band (within cold_tolerance)
        adaptive_learner.update_undershoot_detector(
            temp=19.7,  # 20.0 - 0.3, within tolerance (error = 0.3 < 0.5)
            setpoint=20.0,
            dt_seconds=60.0,
            cold_tolerance=0.5,
        )

        # With H15 decay, time_below_target decays even within tolerance
        # Verify debt was held (not accumulated) but time decayed
        import math
        from custom_components.adaptive_climate.const import UNDERSHOOT_TBT_DECAY_TAU, HeatingType

        tau = UNDERSHOOT_TBT_DECAY_TAU[HeatingType.FLOOR_HYDRONIC]
        expected_time = time_after_first * math.exp(-60.0 / tau)
        assert detector.time_below_target == pytest.approx(expected_time, rel=0.01)
        assert detector.thermal_debt == pytest.approx(debt_after_first, rel=0.01)  # debt also decays


class TestUndershootDetectionDifferentHeatingTypes:
    """Test undershoot detection behavior across different heating types."""

    @pytest.mark.parametrize(
        "heating_type,time_threshold",
        [
            (HeatingType.FLOOR_HYDRONIC, 4.0),
            (HeatingType.RADIATOR, 2.0),
            (HeatingType.CONVECTOR, 1.5),
            (HeatingType.FORCED_AIR, 0.75),
        ],
    )
    def test_heating_type_specific_thresholds(self, heating_type, time_threshold):
        """Test that different heating types use correct thresholds."""
        learner = AdaptiveLearner(heating_type=heating_type)
        detector = learner.undershoot_detector

        # Set state directly to test threshold behavior (bypasses decay)
        # Just below threshold - should not trigger
        detector._time_below_target = (time_threshold - 0.1) * 3600.0
        detector._thermal_debt = 0.1  # Small debt, below threshold
        assert not detector.should_adjust_ki(cycles_completed=0, current_ki=1.0, physics_baseline_ki=1.0)

        # Just above threshold - should trigger
        detector._time_below_target = (time_threshold + 0.1) * 3600.0
        assert detector.should_adjust_ki(cycles_completed=0, current_ki=1.0, physics_baseline_ki=1.0)


class TestUndershootDetectionCooldown:
    """Test cooldown behavior between adjustments."""

    def test_enforces_cooldown_between_adjustments(self):
        """Test that detector enforces cooldown period between adjustments."""
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        detector = learner.undershoot_detector

        # First adjustment
        detector.time_below_target = 4.0 * 3600.0
        detector.thermal_debt = 2.4

        # Apply adjustment
        assert detector.should_adjust_ki(cycles_completed=0, current_ki=1.0, physics_baseline_ki=1.0)
        detector.apply_adjustment()

        # Immediately try to adjust again (still in cooldown)
        detector.time_below_target = 8.0 * 3600.0
        detector.thermal_debt = 4.8

        # Should be blocked by cooldown
        assert not detector.should_adjust_ki(cycles_completed=0, current_ki=1.0, physics_baseline_ki=1.0)

        # Fast-forward time past cooldown (floor_hydronic: 24 hours)
        from datetime import timezone

        detector.last_adjustment_time = datetime.now(timezone.utc) - timedelta(hours=24.5)

        # Should be allowed now
        assert detector.should_adjust_ki(cycles_completed=0, current_ki=1.0, physics_baseline_ki=1.0)


class TestPersistentUndershootCatch22:
    """Test the catch-22 scenario where normal learning cannot progress.

    This tests the real-world failure case:
    - Many cycles completed (15+)
    - 0% confidence (cycles never converge because system undershoots)
    - Low output (18%), consistently below setpoint (0.6°C)
    - Ki boost should be applied despite cycles_completed > 0
    """

    def test_catch22_severe_undershoot_enables_adjustment(self):
        """Test that severe undershoot enables Ki adjustment after many cycles."""
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        detector = learner.undershoot_detector

        # Simulate the real-world scenario:
        # With H15 decay, we need larger error to overcome steady-state decay
        # Using 2.0°C error (severe undershoot) for 8 hours
        # Steady-state with tau=4h: debt = error / (1 - exp(-1h/4h)) ≈ error / 0.22 ≈ 9.1 for 2°C
        for _ in range(8):  # 8 hours of updates
            learner.update_undershoot_detector(
                temp=18.0,  # 2.0°C below setpoint (severe)
                setpoint=20.0,
                dt_seconds=3600.0,  # 1 hour
                cold_tolerance=0.3,  # Typical tolerance
            )

        # Verify severe undershoot condition is met
        thresholds = UNDERSHOOT_THRESHOLDS[HeatingType.FLOOR_HYDRONIC]
        severe_threshold = thresholds["debt_threshold"] * SEVERE_UNDERSHOOT_MULTIPLIER
        assert detector.thermal_debt >= severe_threshold, (
            f"Expected severe undershoot >= {severe_threshold}, got {detector.thermal_debt}"
        )

        # With 15 completed cycles (like the real case), should still allow adjustment
        new_ki = learner.check_undershoot_adjustment(cycles_completed=15, current_ki=10.0, physics_ki=10.0)

        # Verify adjustment is recommended
        assert new_ki is not None, "Expected Ki adjustment recommendation for severe undershoot"
        expected_multiplier = thresholds["ki_multiplier"]  # 1.15 for floor_hydronic
        assert new_ki == pytest.approx(10.0 * expected_multiplier, rel=0.01)

    def test_moderate_undershoot_blocked_after_min_cycles(self):
        """Test that moderate undershoot is blocked once normal learning can handle it."""
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        detector = learner.undershoot_detector

        # Accumulate moderate undershoot (not severe)
        # 4 hours at 0.4°C error = 1.6 °C·h (< severe threshold of 4.0)
        for _ in range(4):
            learner.update_undershoot_detector(
                temp=19.6,  # 0.4°C below setpoint
                setpoint=20.0,
                dt_seconds=3600.0,
                cold_tolerance=0.3,
            )

        # Verify NOT severe
        thresholds = UNDERSHOOT_THRESHOLDS[HeatingType.FLOOR_HYDRONIC]
        severe_threshold = thresholds["debt_threshold"] * SEVERE_UNDERSHOOT_MULTIPLIER
        assert detector.thermal_debt < severe_threshold

        # Add time to meet time threshold
        detector.time_below_target = 5.0 * 3600.0  # 5 hours (> 4 hour threshold)

        # With MIN_CYCLES completed, should NOT adjust (normal learning takes over)
        new_ki = learner.check_undershoot_adjustment(
            cycles_completed=MIN_CYCLES_FOR_LEARNING, current_ki=10.0, physics_ki=10.0
        )
        assert new_ki is None, "Expected no adjustment for moderate undershoot after min cycles"

    def test_catch22_multiple_adjustments_with_cooldown(self):
        """Test that multiple adjustments are possible with cooldown enforcement."""
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        detector = learner.undershoot_detector

        # First adjustment
        detector.thermal_debt = 5.0  # Severe (>= 4.0)
        detector.time_below_target = 8.0 * 3600.0

        new_ki = learner.check_undershoot_adjustment(cycles_completed=15, current_ki=10.0, physics_ki=10.0)
        assert new_ki is not None

        # Immediate second adjustment blocked by cooldown
        detector.thermal_debt = 6.0  # Still severe
        new_ki = learner.check_undershoot_adjustment(cycles_completed=15, current_ki=11.5, physics_ki=10.0)
        assert new_ki is None, "Expected cooldown to block immediate second adjustment"

        # Fast-forward past cooldown (24 hours for floor_hydronic)
        from datetime import timezone

        detector.last_adjustment_time = datetime.now(timezone.utc) - timedelta(hours=25)

        # Now should allow adjustment
        new_ki = learner.check_undershoot_adjustment(cycles_completed=15, current_ki=11.5, physics_ki=10.0)
        assert new_ki is not None

    def test_clear_history_does_not_reopen_boosting_at_the_cap(self):
        """Clearing learning resets the detector but not Ki, so a Ki at the cap stays blocked."""
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        detector = learner.undershoot_detector

        detector.thermal_debt = 5.0
        detector.time_below_target = 8.0 * 3600.0
        assert learner.check_undershoot_adjustment(cycles_completed=15, current_ki=30.0, physics_ki=10.0) is None

        learner.clear_history()
        detector.thermal_debt = 5.0
        detector.time_below_target = 8.0 * 3600.0
        assert learner.check_undershoot_adjustment(cycles_completed=15, current_ki=30.0, physics_ki=10.0) is None

    def test_catch22_different_heating_types(self):
        """Test catch-22 resolution works for different heating types."""
        for heating_type in [HeatingType.RADIATOR, HeatingType.CONVECTOR, HeatingType.FORCED_AIR]:
            learner = AdaptiveLearner(heating_type=heating_type)
            detector = learner.undershoot_detector

            # Get severe threshold for this heating type
            thresholds = UNDERSHOOT_THRESHOLDS[heating_type]
            severe_threshold = thresholds["debt_threshold"] * SEVERE_UNDERSHOOT_MULTIPLIER

            # Accumulate severe undershoot
            detector.thermal_debt = severe_threshold + 0.5
            detector.time_below_target = thresholds["time_threshold_hours"] * 3600.0

            # Should allow adjustment even with many cycles
            new_ki = learner.check_undershoot_adjustment(cycles_completed=20, current_ki=10.0, physics_ki=10.0)
            assert new_ki is not None, f"Expected Ki adjustment for {heating_type} with severe undershoot"
