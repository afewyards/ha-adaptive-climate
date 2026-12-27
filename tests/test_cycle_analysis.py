"""Tests for cycle analysis functions."""

from datetime import datetime, timedelta

import pytest

from custom_components.adaptive_climate.adaptive.cycle_analysis import (
    calculate_overshoot,
    calculate_settling_time,
    calculate_undershoot,
    CycleMetrics,
)


def _history(*temps: float) -> list[tuple[datetime, float]]:
    base = datetime(2024, 1, 1, 6, 0)
    return [(base + timedelta(minutes=10 * i), t) for i, t in enumerate(temps)]


class TestCalculateUndershoot:
    """Undershoot is the deepest point below target at or after the cycle's highest reading."""

    def test_cold_start_ignored_once_temperature_rises(self):
        assert calculate_undershoot(_history(18.0, 19.5, 20.3, 20.1, 19.9), 20.0) == pytest.approx(0.1)

    def test_recovery_reaching_target_has_no_undershoot(self):
        assert calculate_undershoot(_history(18.0, 19.0, 20.0, 20.2, 20.1), 20.0) == 0.0

    def test_dip_after_peak_counts(self):
        assert calculate_undershoot(_history(19.8, 20.2, 19.5, 19.9), 20.0) == pytest.approx(0.5)

    def test_partial_rise_measures_gap_left_after_best_point(self):
        assert calculate_undershoot(_history(20.0, 20.4, 20.6, 20.5), 21.0) == pytest.approx(0.5)

    def test_flat_or_falling_cycle_keeps_gap_from_start(self):
        assert calculate_undershoot(_history(20.7, 20.7, 20.7), 21.0) == pytest.approx(0.3)
        assert calculate_undershoot(_history(20.8, 20.7, 20.6), 21.0) == pytest.approx(0.4)

    def test_empty_history(self):
        assert calculate_undershoot([], 20.0) is None

    def test_rounded_to_sensor_precision(self):
        assert calculate_undershoot(_history(20.7, 20.7), 21.0) == 0.3


def test_calculate_overshoot_rounded_to_sensor_precision():
    history = _history(20.8, 21.1, 21.3, 21.0)
    assert calculate_overshoot(history, 21.0) == 0.3
    assert calculate_overshoot(history, 21.0, phase_aware=False) == 0.3


class TestCalculateSettlingTime:
    """Test calculate_settling_time function."""

    def test_settling_time_with_reference_time(self):
        """Test settling time calculated from reference_time not first sample.

        When device_off_time is passed as reference_time, settling time should be
        calculated from device_off_time, not from the first temperature sample.
        This is important because temperature history may include heating phase,
        but settling time should only measure time after heating stops.
        """
        target_temp = 21.0
        tolerance = 0.2

        # Simulate heating cycle with temperature history starting during heating
        base_time = datetime(2024, 1, 1, 10, 0)
        device_off_time = base_time + timedelta(minutes=20)  # Heater stops at 20 min

        temperature_history = [
            (base_time, 19.0),  # Start of history (during heating)
            (base_time + timedelta(minutes=5), 19.5),
            (base_time + timedelta(minutes=10), 20.0),
            (base_time + timedelta(minutes=15), 20.5),
            (base_time + timedelta(minutes=20), 21.0),  # Device turns off here
            (base_time + timedelta(minutes=25), 21.3),  # Overshoot (outside tolerance)
            (base_time + timedelta(minutes=30), 21.25),  # Still overshooting (outside tolerance)
            (base_time + timedelta(minutes=35), 21.1),  # Settles within tolerance
            (base_time + timedelta(minutes=40), 21.0),
            (base_time + timedelta(minutes=45), 21.0),
        ]

        # Calculate settling time from device_off_time
        settling_time = calculate_settling_time(
            temperature_history, target_temp, tolerance=tolerance, reference_time=device_off_time
        )

        # Settling time should be from device_off_time (20 min) to settle point (35 min)
        # That's 15 minutes, NOT from start of history (which would be 35 minutes)
        assert settling_time is not None
        assert settling_time == pytest.approx(15.0, abs=0.1)

    def test_settling_time_without_reference_time(self):
        """Test backward compatibility when reference_time=None (uses first sample).

        When reference_time is not provided, settling time should be calculated
        from the first sample in temperature_history (legacy behavior).
        """
        target_temp = 21.0
        tolerance = 0.2

        base_time = datetime(2024, 1, 1, 10, 0)

        temperature_history = [
            (base_time, 19.0),  # Start - reference point when reference_time=None
            (base_time + timedelta(minutes=5), 19.5),
            (base_time + timedelta(minutes=10), 20.0),
            (base_time + timedelta(minutes=15), 20.5),
            (base_time + timedelta(minutes=20), 21.0),
            (base_time + timedelta(minutes=25), 21.3),  # Overshoot
            (base_time + timedelta(minutes=30), 21.25),  # Still overshooting
            (base_time + timedelta(minutes=35), 21.1),  # Settles within tolerance
            (base_time + timedelta(minutes=40), 21.0),
            (base_time + timedelta(minutes=45), 21.0),
        ]

        # Calculate settling time without reference_time (legacy behavior)
        settling_time = calculate_settling_time(
            temperature_history, target_temp, tolerance=tolerance, reference_time=None
        )

        # Settling time should be from first sample (0 min) to settle point (35 min)
        assert settling_time is not None
        assert settling_time == pytest.approx(35.0, abs=0.1)

    def test_settling_time_reference_before_history_start(self):
        """Test reference_time before first sample uses first sample timestamp."""
        target_temp = 21.0
        tolerance = 0.2

        base_time = datetime(2024, 1, 1, 10, 0)
        # Reference time is 10 minutes BEFORE first sample
        reference_time = base_time - timedelta(minutes=10)

        temperature_history = [
            (base_time, 20.5),  # First sample (outside tolerance)
            (base_time + timedelta(minutes=5), 20.7),  # Still outside
            (base_time + timedelta(minutes=10), 20.85),  # Settles
            (base_time + timedelta(minutes=15), 21.0),
        ]

        settling_time = calculate_settling_time(
            temperature_history, target_temp, tolerance=tolerance, reference_time=reference_time
        )

        # Should calculate from first sample (base_time), not reference_time
        # Settling at 10 minutes from base_time
        assert settling_time is not None
        assert settling_time == pytest.approx(10.0, abs=0.1)

    def test_settling_time_reference_after_settling(self):
        """Test reference_time after temperature already settled returns 0 or small value."""
        target_temp = 21.0
        tolerance = 0.2

        base_time = datetime(2024, 1, 1, 10, 0)

        temperature_history = [
            (base_time, 20.8),
            (base_time + timedelta(minutes=5), 21.0),  # Settles at 5 min
            (base_time + timedelta(minutes=10), 21.0),
            (base_time + timedelta(minutes=15), 21.1),
            (base_time + timedelta(minutes=20), 21.0),
        ]

        # Reference time is at 10 minutes, but temp settled at 5 minutes
        reference_time = base_time + timedelta(minutes=10)

        settling_time = calculate_settling_time(
            temperature_history, target_temp, tolerance=tolerance, reference_time=reference_time
        )

        # Temperature was already settled at reference_time, so settling_time
        # should be 0 or the time to the first point after reference that confirms settling
        assert settling_time is not None
        # The first sample at/after reference_time that stays settled is at 10 min
        # and it stays settled through 15 and 20 min, so settling is immediate (0)
        assert settling_time == pytest.approx(0.0, abs=0.1)

    def test_settling_time_never_settles_with_reference_time(self):
        """Test that None is returned when temperature never settles after reference_time."""
        target_temp = 21.0
        tolerance = 0.2

        base_time = datetime(2024, 1, 1, 10, 0)
        reference_time = base_time + timedelta(minutes=10)

        temperature_history = [
            (base_time, 19.0),
            (base_time + timedelta(minutes=5), 19.5),
            (base_time + timedelta(minutes=10), 20.0),  # Reference time here
            (base_time + timedelta(minutes=15), 20.5),
            (base_time + timedelta(minutes=20), 20.7),  # Never reaches target
        ]

        settling_time = calculate_settling_time(
            temperature_history, target_temp, tolerance=tolerance, reference_time=reference_time
        )

        assert settling_time is None

    def test_settling_time_reference_in_middle_of_history(self):
        """Test reference_time in middle of temperature history."""
        target_temp = 21.0
        tolerance = 0.2

        base_time = datetime(2024, 1, 1, 10, 0)
        reference_time = base_time + timedelta(minutes=15)

        temperature_history = [
            (base_time, 19.0),  # Pre-reference samples
            (base_time + timedelta(minutes=5), 19.5),
            (base_time + timedelta(minutes=10), 20.0),
            (base_time + timedelta(minutes=15), 20.5),  # Reference time here
            (base_time + timedelta(minutes=20), 21.0),
            (base_time + timedelta(minutes=25), 21.3),  # Overshoot (outside tolerance)
            (base_time + timedelta(minutes=30), 21.1),  # Settles
            (base_time + timedelta(minutes=35), 21.0),
            (base_time + timedelta(minutes=40), 21.0),
        ]

        settling_time = calculate_settling_time(
            temperature_history, target_temp, tolerance=tolerance, reference_time=reference_time
        )

        # Should measure from reference_time (15 min) to settling (30 min) = 15 min
        assert settling_time is not None
        assert settling_time == pytest.approx(15.0, abs=0.1)

    def test_settling_time_is_zero_when_the_room_stays_in_the_band_across_heater_off(self):
        base_time = datetime(2024, 1, 1, 10, 0, 0)
        history = [(base_time + timedelta(minutes=m), 21.0) for m in range(5)]
        off = base_time + timedelta(minutes=1, seconds=1)  # between two samples

        assert calculate_settling_time(history, 21.0, reference_time=off) == 0.0

    def test_settling_time_waits_for_the_first_sample_in_the_band_after_heater_off(self):
        base_time = datetime(2024, 1, 1, 10, 0, 0)
        history = [
            (base_time, 20.5),
            (base_time + timedelta(minutes=1), 20.5),
            (base_time + timedelta(minutes=2), 21.0),
        ]
        off = base_time + timedelta(minutes=1, seconds=30)

        assert calculate_settling_time(history, 21.0, reference_time=off) == 0.5

    def test_settling_time_counts_the_last_entry_into_the_band(self):
        """A room that leaves the band again settles when it comes back, not at the first entry."""
        base_time = datetime(2024, 1, 1, 10, 0)
        temps = [21.0, 21.0, 21.1, 21.1, 21.4, 21.5, 21.3, 21.1, 21.0]
        history = [(base_time + timedelta(minutes=5 * i), t) for i, t in enumerate(temps)]

        assert calculate_settling_time(history, 21.0, tolerance=0.2, reference_time=base_time) == pytest.approx(35.0)
        assert calculate_settling_time(history[:6], 21.0, tolerance=0.2, reference_time=base_time) is None


class TestCycleMetrics:
    """Test CycleMetrics dataclass."""

    def test_cycle_metrics_decay_fields(self):
        """Test CycleMetrics stores decay-related fields correctly.

        CycleMetrics should accept and store three new optional decay fields:
        - integral_at_tolerance_entry: Integral value when temp enters tolerance band
        - integral_at_setpoint_cross: Integral value when temp crosses setpoint
        - decay_contribution: Calculated integral contribution from decay period
        """
        # Create CycleMetrics with decay fields
        metrics = CycleMetrics(
            overshoot=0.5,
            undershoot=0.2,
            settling_time=15.0,
            oscillations=2,
            rise_time=10.0,
            integral_at_tolerance_entry=1.5,
            integral_at_setpoint_cross=2.3,
            decay_contribution=0.8,
        )

        # Verify all decay fields are stored correctly
        assert metrics.integral_at_tolerance_entry == 1.5
        assert metrics.integral_at_setpoint_cross == 2.3
        assert metrics.decay_contribution == 0.8

        # Verify other fields still work
        assert metrics.overshoot == 0.5
        assert metrics.undershoot == 0.2
        assert metrics.settling_time == 15.0
        assert metrics.oscillations == 2
        assert metrics.rise_time == 10.0

    def test_cycle_metrics_decay_fields_optional(self):
        """Test that decay fields are optional and default to None."""
        # Create CycleMetrics without decay fields
        metrics = CycleMetrics(
            overshoot=0.3,
            settling_time=12.0,
        )

        # Verify decay fields default to None
        assert metrics.integral_at_tolerance_entry is None
        assert metrics.integral_at_setpoint_cross is None
        assert metrics.decay_contribution is None

        # Verify other fields still work
        assert metrics.overshoot == 0.3
        assert metrics.settling_time == 12.0

    def test_cycle_metrics_decay_fields_partial(self):
        """Test that decay fields can be set individually."""
        # Set only some decay fields
        metrics = CycleMetrics(
            overshoot=0.4,
            integral_at_tolerance_entry=1.2,
            decay_contribution=0.5,
        )

        # Verify specified fields are set
        assert metrics.integral_at_tolerance_entry == 1.2
        assert metrics.decay_contribution == 0.5

        # Verify unspecified decay field defaults to None
        assert metrics.integral_at_setpoint_cross is None

        # Verify other fields work
        assert metrics.overshoot == 0.4

    def test_cycle_metrics_has_was_clamped(self):
        """Test CycleMetrics has was_clamped field with default False."""
        # Create CycleMetrics with was_clamped set to True
        metrics_clamped = CycleMetrics(
            overshoot=0.5,
            was_clamped=True,
        )
        assert metrics_clamped.was_clamped is True

        # Create CycleMetrics without was_clamped (should default to False)
        metrics_default = CycleMetrics(
            overshoot=0.3,
        )
        assert metrics_default.was_clamped is False

        # Verify explicit False works
        metrics_not_clamped = CycleMetrics(
            overshoot=0.4,
            was_clamped=False,
        )
        assert metrics_not_clamped.was_clamped is False

    def test_cycle_metrics_new_steady_state_fields(self):
        """Test CycleMetrics stores new steady-state tracking fields correctly."""
        # Create CycleMetrics with all new fields set
        metrics = CycleMetrics(
            overshoot=0.5,
            settling_time=15.0,
            end_temp=21.3,
            settling_mae=0.15,
            inter_cycle_drift=0.08,
        )

        # Verify all new fields are stored correctly
        assert metrics.end_temp == 21.3
        assert metrics.settling_mae == 0.15
        assert metrics.inter_cycle_drift == 0.08

        # Verify other fields still work
        assert metrics.overshoot == 0.5
        assert metrics.settling_time == 15.0

    def test_cycle_metrics_new_steady_state_fields_optional(self):
        """Test that new steady-state fields are optional and default to None."""
        # Create CycleMetrics without new fields
        metrics = CycleMetrics(
            overshoot=0.3,
            settling_time=12.0,
        )

        # Verify new fields default to None
        assert metrics.end_temp is None
        assert metrics.settling_mae is None
        assert metrics.inter_cycle_drift is None

        # Verify other fields still work
        assert metrics.overshoot == 0.3
        assert metrics.settling_time == 12.0

    def test_cycle_metrics_new_steady_state_fields_partial(self):
        """Test that new steady-state fields can be set individually."""
        # Set only some new fields
        metrics = CycleMetrics(
            overshoot=0.4,
            end_temp=21.2,
            inter_cycle_drift=0.05,
        )

        # Verify specified fields are set
        assert metrics.end_temp == 21.2
        assert metrics.inter_cycle_drift == 0.05

        # Verify unspecified new field defaults to None
        assert metrics.settling_mae is None

        # Verify other fields work
        assert metrics.overshoot == 0.4

    def test_cycle_metrics_has_dead_time_field(self):
        """Test CycleMetrics has dead_time field with default None."""
        # Create CycleMetrics with dead_time set to a float value
        metrics_with_dead_time = CycleMetrics(
            overshoot=0.5,
            dead_time=2.5,
        )
        assert metrics_with_dead_time.dead_time == 2.5

        # Create CycleMetrics without dead_time (should default to None)
        metrics_default = CycleMetrics(
            overshoot=0.3,
        )
        assert metrics_default.dead_time is None

        # Verify explicit None works
        metrics_none = CycleMetrics(
            overshoot=0.4,
            dead_time=None,
        )
        assert metrics_none.dead_time is None

    def test_cycle_metrics_dead_time_accepts_float(self):
        """Test CycleMetrics accepts dead_time as float value."""
        # Test various float values
        metrics1 = CycleMetrics(overshoot=0.2, dead_time=1.0)
        assert metrics1.dead_time == 1.0

        metrics2 = CycleMetrics(overshoot=0.3, dead_time=5.75)
        assert metrics2.dead_time == 5.75

        metrics3 = CycleMetrics(overshoot=0.4, dead_time=0.0)
        assert metrics3.dead_time == 0.0

        # Verify dead_time works alongside other fields
        metrics4 = CycleMetrics(
            overshoot=0.5,
            settling_time=15.0,
            dead_time=3.2,
        )
        assert metrics4.dead_time == 3.2
        assert metrics4.overshoot == 0.5
        assert metrics4.settling_time == 15.0

    def test_cycle_metrics_mode_field_heating(self):
        """Test CycleMetrics can be created with mode='heating'."""
        metrics = CycleMetrics(
            overshoot=0.5,
            undershoot=0.2,
            settling_time=15.0,
            mode="heating",
        )

        assert metrics.mode == "heating"
        assert metrics.overshoot == 0.5
        assert metrics.undershoot == 0.2
        assert metrics.settling_time == 15.0

    def test_cycle_metrics_mode_field_cooling(self):
        """Test CycleMetrics can be created with mode='cooling'."""
        metrics = CycleMetrics(
            overshoot=0.3,
            undershoot=0.1,
            settling_time=12.0,
            mode="cooling",
        )

        assert metrics.mode == "cooling"
        assert metrics.overshoot == 0.3
        assert metrics.undershoot == 0.1
        assert metrics.settling_time == 12.0

    def test_cycle_metrics_mode_field_optional(self):
        """Test mode field is optional and defaults to None for backwards compatibility."""
        # Create CycleMetrics without mode field
        metrics = CycleMetrics(
            overshoot=0.4,
            settling_time=10.0,
        )

        # Verify mode defaults to None for backwards compatibility
        assert metrics.mode is None

        # Verify other fields still work
        assert metrics.overshoot == 0.4
        assert metrics.settling_time == 10.0

    def test_cycle_metrics_mode_field_explicit_none(self):
        """Test mode field can be explicitly set to None."""
        metrics = CycleMetrics(
            overshoot=0.5,
            mode=None,
        )

        assert metrics.mode is None
        assert metrics.overshoot == 0.5

    def test_cycle_metrics_mode_field_with_all_fields(self):
        """Test mode field works alongside all other CycleMetrics fields."""
        metrics = CycleMetrics(
            overshoot=0.5,
            undershoot=0.2,
            settling_time=15.0,
            oscillations=2,
            rise_time=10.0,
            heater_cycles=5,
            outdoor_temp_avg=5.0,
            integral_at_tolerance_entry=1.5,
            integral_at_setpoint_cross=2.3,
            decay_contribution=0.8,
            was_clamped=True,
            end_temp=21.3,
            settling_mae=0.15,
            inter_cycle_drift=0.08,
            dead_time=2.5,
            mode="heating",
        )

        # Verify mode is set correctly
        assert metrics.mode == "heating"

        # Verify other fields are preserved
        assert metrics.overshoot == 0.5
        assert metrics.undershoot == 0.2
        assert metrics.settling_time == 15.0
        assert metrics.oscillations == 2
        assert metrics.rise_time == 10.0
        assert metrics.heater_cycles == 5
        assert metrics.outdoor_temp_avg == 5.0
        assert metrics.integral_at_tolerance_entry == 1.5
        assert metrics.integral_at_setpoint_cross == 2.3
        assert metrics.decay_contribution == 0.8
        assert metrics.was_clamped is True
        assert metrics.end_temp == 21.3
        assert metrics.settling_mae == 0.15
        assert metrics.inter_cycle_drift == 0.08
        assert metrics.dead_time == 2.5


def test_calculate_overshoot_components():
    """Split overshoot into controllable and committed portions."""
    from custom_components.adaptive_climate.adaptive.cycle_analysis import (
        calculate_overshoot_components,
    )

    # Peak 0.5°C above setpoint, 2 min of committed heat, heating at 0.1°C/min
    controllable, committed = calculate_overshoot_components(
        peak_temp=21.5,
        setpoint=21.0,
        committed_heat_seconds=120,
        heating_rate=0.1 / 60,  # °C per second
    )

    # Committed: 120s × 0.1/60 = 0.2°C
    # Controllable: 0.5 - 0.2 = 0.3°C
    assert committed == pytest.approx(0.2, abs=0.01)
    assert controllable == pytest.approx(0.3, abs=0.01)


def test_calculate_overshoot_components_all_committed():
    """When all overshoot is from committed heat."""
    from custom_components.adaptive_climate.adaptive.cycle_analysis import (
        calculate_overshoot_components,
    )

    controllable, committed = calculate_overshoot_components(
        peak_temp=21.2,
        setpoint=21.0,
        committed_heat_seconds=300,
        heating_rate=0.1 / 60,
    )

    # Committed would be 0.5°C but total is only 0.2°C
    assert committed == pytest.approx(0.2, abs=0.01)
    assert controllable == 0.0


def test_calculate_overshoot_components_no_overshoot():
    """When there is no overshoot at all."""
    from custom_components.adaptive_climate.adaptive.cycle_analysis import (
        calculate_overshoot_components,
    )

    controllable, committed = calculate_overshoot_components(
        peak_temp=21.0,
        setpoint=21.0,
        committed_heat_seconds=120,
        heating_rate=0.1 / 60,
    )

    assert committed == 0.0
    assert controllable == 0.0


def test_calculate_overshoot_components_no_committed_heat():
    """When there is no committed heat (perfect timing)."""
    from custom_components.adaptive_climate.adaptive.cycle_analysis import (
        calculate_overshoot_components,
    )

    controllable, committed = calculate_overshoot_components(
        peak_temp=21.3,
        setpoint=21.0,
        committed_heat_seconds=0,
        heating_rate=0.1 / 60,
    )

    # All overshoot is controllable; rounded so 21.3 - 21.0 compares as 0.3
    assert committed == 0.0
    assert controllable == 0.3


def test_cycle_metrics_overshoot_split_fields():
    """Test CycleMetrics stores controllable and committed overshoot fields."""
    from custom_components.adaptive_climate.adaptive.cycle_analysis import CycleMetrics

    # Create CycleMetrics with overshoot split
    metrics = CycleMetrics(
        overshoot=0.5,  # Total overshoot
        controllable_overshoot=0.3,  # Controllable portion
        committed_overshoot=0.2,  # Committed portion
        settling_time=15.0,
    )

    # Verify split fields are stored correctly
    assert metrics.overshoot == 0.5
    assert metrics.controllable_overshoot == 0.3
    assert metrics.committed_overshoot == 0.2
    assert metrics.settling_time == 15.0


def test_cycle_metrics_overshoot_split_fields_optional():
    """Test that overshoot split fields are optional and default to None."""
    from custom_components.adaptive_climate.adaptive.cycle_analysis import CycleMetrics

    # Create CycleMetrics without split fields (backward compatibility)
    metrics = CycleMetrics(
        overshoot=0.4,
        settling_time=12.0,
    )

    # Verify split fields default to None
    assert metrics.controllable_overshoot is None
    assert metrics.committed_overshoot is None

    # Verify total overshoot still works
    assert metrics.overshoot == 0.4
    assert metrics.settling_time == 12.0
