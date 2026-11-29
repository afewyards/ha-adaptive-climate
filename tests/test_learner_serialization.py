"""Tests for AdaptiveLearner serialization and format migrations."""

import pytest
from custom_components.adaptive_climate.adaptive.learning import AdaptiveLearner
from custom_components.adaptive_climate.adaptive.cycle_analysis import CycleMetrics
from custom_components.adaptive_climate.adaptive.learner_serialization import (
    CURRENT_VERSION,
    _migrate_v12_to_v13,
    restore_learner_from_dict,
)
from custom_components.adaptive_climate.const import HeatingType


class TestV9FormatSerialization:
    """Test v9 format with contribution tracker persistence."""

    def test_v9_includes_contribution_tracker_data(self):
        """Test that v10 format includes contribution_tracker data (v9 legacy)."""
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)

        # Add a cycle to populate history
        cycle = CycleMetrics(
            overshoot=0.2,
            undershoot=0.1,
            settling_time=25.0,
            oscillations=1,
            rise_time=15.0,
        )
        learner.add_cycle_metrics(cycle)

        # Serialize
        data = learner.to_dict()

        # Should be v10 format
        assert data["format_version"] == CURRENT_VERSION

        # Should include contribution_tracker at top level
        assert "contribution_tracker" in data
        tracker_data = data["contribution_tracker"]

        # Should have expected fields
        assert "maintenance_contribution" in tracker_data
        assert "heating_rate_contribution" in tracker_data
        assert "recovery_cycle_count" in tracker_data

        # Initial values should be zero
        assert tracker_data["maintenance_contribution"] == 0.0
        assert tracker_data["heating_rate_contribution"] == 0.0
        assert tracker_data["recovery_cycle_count"] == 0

    def test_v9_serialization_with_non_zero_contributions(self):
        """Test v9 serialization with actual contribution values."""
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)

        # Manually set contribution values (will be set by integration in Task 6)
        if hasattr(learner, "_contribution_tracker"):
            learner._contribution_tracker._maintenance_contribution = 15.0
            learner._contribution_tracker._heating_rate_contribution = 8.0
            learner._contribution_tracker._recovery_cycle_count = 5

        # Serialize
        data = learner.to_dict()

        # Check serialized values
        tracker_data = data["contribution_tracker"]
        if hasattr(learner, "_contribution_tracker"):
            assert tracker_data["maintenance_contribution"] == 15.0
            assert tracker_data["heating_rate_contribution"] == 8.0
            assert tracker_data["recovery_cycle_count"] == 5
        else:
            # If not integrated yet, should still have zero values
            assert tracker_data["maintenance_contribution"] == 0.0
            assert tracker_data["heating_rate_contribution"] == 0.0
            assert tracker_data["recovery_cycle_count"] == 0

    def test_v9_deserialization_restores_contribution_tracker(self):
        """Test that v10 deserialization restores contribution tracker state."""
        # Create v10 format data manually
        v10_data = {
            "format_version": 10,
            "heating": {
                "cycle_history": [],
                "auto_apply_count": 0,
                "convergence_confidence": 0.0,
            },
            "cooling": {
                "cycle_history": [],
                "auto_apply_count": 0,
                "convergence_confidence": 0.0,
            },
            "contribution_tracker": {
                "maintenance_contribution": 12.5,
                "heating_rate_contribution": 6.3,
                "recovery_cycle_count": 3,
            },
            "undershoot_detector": {},
            "last_adjustment_time": None,
            "consecutive_converged_cycles": 0,
            "pid_converged_for_ke": False,
        }

        # Deserialize using the function directly
        restored = restore_learner_from_dict(v10_data)

        # Should detect v10 format
        assert restored["format_version"] == CURRENT_VERSION

        # Should have contribution_tracker_state
        assert "contribution_tracker_state" in restored
        tracker_state = restored["contribution_tracker_state"]

        assert tracker_state["maintenance_contribution"] == 12.5
        assert tracker_state["heating_rate_contribution"] == 6.3
        assert tracker_state["recovery_cycle_count"] == 3

    def test_v9_round_trip_preserves_contribution_tracker(self):
        """Test that serialization and deserialization preserves contribution tracker."""
        learner1 = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)

        # Add some cycles
        for _ in range(3):
            cycle = CycleMetrics(
                overshoot=0.15,
                undershoot=0.08,
                settling_time=45.0,
                oscillations=0,
                rise_time=30.0,
            )
            learner1.add_cycle_metrics(cycle)

        # Manually set contributions if tracker exists
        if hasattr(learner1, "_contribution_tracker"):
            learner1._contribution_tracker._maintenance_contribution = 20.0
            learner1._contribution_tracker._heating_rate_contribution = 10.0
            learner1._contribution_tracker._recovery_cycle_count = 2

        # Serialize
        data = learner1.to_dict()

        # Deserialize into new learner
        learner2 = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        learner2.restore_from_dict(data)

        # Check that contribution tracker was restored
        if hasattr(learner2, "_contribution_tracker"):
            assert learner2._contribution_tracker.maintenance_contribution == 20.0
            assert learner2._contribution_tracker.heating_rate_contribution == 10.0
            assert learner2._contribution_tracker.recovery_cycle_count == 2


class TestStartingDeltaSerialization:
    """Test that starting_delta is properly serialized and restored."""

    def test_starting_delta_is_serialized(self):
        """Test that starting_delta field is included in serialized cycle data."""
        cycle = CycleMetrics(
            overshoot=0.2,
            undershoot=0.1,
            settling_time=25.0,
            oscillations=1,
            rise_time=15.0,
            starting_delta=1.5,  # Set a specific starting_delta
        )

        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner.add_cycle_metrics(cycle)

        # Serialize
        data = learner.to_dict()

        # Check that starting_delta is in the serialized cycle
        assert len(data["heating"]["cycle_history"]) == 1
        serialized_cycle = data["heating"]["cycle_history"][0]
        assert "starting_delta" in serialized_cycle
        assert serialized_cycle["starting_delta"] == 1.5

    def test_starting_delta_is_deserialized(self):
        """Test that starting_delta is restored from serialized data."""
        # Create serialized data with starting_delta
        v10_data = {
            "format_version": 10,
            "heating": {
                "cycle_history": [
                    {
                        "overshoot": 0.2,
                        "undershoot": 0.1,
                        "settling_time": 25.0,
                        "oscillations": 1,
                        "rise_time": 15.0,
                        "starting_delta": 2.3,
                        "mode": "heating",
                    }
                ],
                "auto_apply_count": 0,
                "convergence_confidence": 0.0,
            },
            "cooling": {
                "cycle_history": [],
                "auto_apply_count": 0,
                "convergence_confidence": 0.0,
            },
            "contribution_tracker": {
                "maintenance_contribution": 0.0,
                "heating_rate_contribution": 0.0,
                "recovery_cycle_count": 0,
            },
            "undershoot_detector": {},
            "last_adjustment_time": None,
            "consecutive_converged_cycles": 0,
            "pid_converged_for_ke": False,
        }

        # Deserialize
        restored = restore_learner_from_dict(v10_data)

        # Check that starting_delta was restored
        assert len(restored["heating_cycle_history"]) == 1
        cycle = restored["heating_cycle_history"][0]
        assert cycle.starting_delta == 2.3

    def test_starting_delta_round_trip(self):
        """Test that starting_delta survives serialization round-trip."""
        learner1 = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)

        # Add cycle with specific starting_delta
        cycle = CycleMetrics(
            overshoot=0.15,
            undershoot=0.08,
            settling_time=45.0,
            oscillations=0,
            rise_time=30.0,
            starting_delta=0.8,
        )
        learner1.add_cycle_metrics(cycle)

        # Serialize
        data = learner1.to_dict()

        # Deserialize into new learner
        learner2 = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        learner2.restore_from_dict(data)

        # Check that starting_delta was preserved
        assert len(learner2._heating_cycle_history) == 1
        restored_cycle = learner2._heating_cycle_history[0]
        assert restored_cycle.starting_delta == 0.8

    def test_missing_starting_delta_defaults_to_none(self):
        """Test that missing starting_delta in old data defaults to None."""
        # Create v10 data without starting_delta (simulating old persisted data)
        v10_data = {
            "format_version": 10,
            "heating": {
                "cycle_history": [
                    {
                        "overshoot": 0.2,
                        "undershoot": 0.1,
                        "settling_time": 25.0,
                        "oscillations": 1,
                        "rise_time": 15.0,
                        "mode": "heating",
                        # No starting_delta field
                    }
                ],
                "auto_apply_count": 0,
                "convergence_confidence": 0.0,
            },
            "cooling": {
                "cycle_history": [],
                "auto_apply_count": 0,
                "convergence_confidence": 0.0,
            },
            "contribution_tracker": {
                "maintenance_contribution": 0.0,
                "heating_rate_contribution": 0.0,
                "recovery_cycle_count": 0,
            },
            "undershoot_detector": {},
            "last_adjustment_time": None,
            "consecutive_converged_cycles": 0,
            "pid_converged_for_ke": False,
        }

        # Deserialize
        restored = restore_learner_from_dict(v10_data)

        # Check that starting_delta defaults to None
        assert len(restored["heating_cycle_history"]) == 1
        cycle = restored["heating_cycle_history"][0]
        assert cycle.starting_delta is None

    def test_heat_below_round_trip_and_cycle_without_the_key(self):
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        for heat_below in (0.42, None, 0.0):
            learner.add_cycle_metrics(
                CycleMetrics(
                    overshoot=0.15,
                    undershoot=0.08,
                    settling_time=45.0,
                    rise_time=30.0,
                    starting_delta=0.8,
                    heat_below=heat_below,
                )
            )
        data = learner.to_dict()
        stored = data["heating"]["cycle_history"]
        assert [cycle["heat_below"] for cycle in stored] == [0.42, None, 0.0]
        assert data["format_version"] == CURRENT_VERSION

        del stored[0]["heat_below"]
        restored = restore_learner_from_dict(data)
        assert [cycle.heat_below for cycle in restored["heating_cycle_history"]] == [None, None, 0.0]

        round_trip = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        round_trip.restore_from_dict(learner.to_dict())
        assert [cycle.heat_below for cycle in round_trip.cycle_history] == [0.42, None, 0.0]

    def test_output_saturated_round_trip_and_store_without_the_key(self):
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        for share in (0.75, None):
            learner.add_cycle_metrics(CycleMetrics(overshoot=0.1, rise_time=30.0, output_saturated=share))
        data = learner.to_dict()
        assert data["format_version"] == CURRENT_VERSION
        assert [cycle["output_saturated"] for cycle in data["heating"]["cycle_history"]] == [0.75, None]

        for cycle in data["heating"]["cycle_history"]:
            del cycle["output_saturated"]
        round_trip = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        round_trip.restore_from_dict(data)
        assert [cycle.output_saturated for cycle in round_trip.cycle_history] == [None, None]

        round_trip.restore_from_dict(learner.to_dict())
        assert [cycle.output_saturated for cycle in round_trip.cycle_history] == [0.75, None]


class TestV9ToV10Migration:
    """Test migration from v9 to v10 format."""

    def test_v10_round_trip(self):
        """Test v10 state serializes and restores correctly."""
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)

        # Add heating rate data
        if hasattr(learner, "_heating_rate_learner"):
            from datetime import datetime, timezone

            learner._heating_rate_learner.add_observation(
                rate=0.5,
                duration_min=60,
                source="session",
                stalled=False,
                delta=3.0,
                outdoor_temp=8.0,
                timestamp=datetime.now(timezone.utc),
            )

        # Serialize
        data = learner.to_dict()
        assert data["format_version"] == CURRENT_VERSION
        assert "heating_rate_learner" in data

        # Restore
        restored = restore_learner_from_dict(data)
        assert "heating_rate_learner_state" in restored

        # Verify observation was preserved
        learner_state = restored["heating_rate_learner_state"]
        assert learner_state is not None

        # Restore into new learner to verify
        learner2 = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner2.restore_from_dict(data)

        if hasattr(learner2, "_heating_rate_learner"):
            assert learner2._heating_rate_learner.get_observation_count() == 1


class TestBackwardCompatibility:
    """Test backward compatibility with existing serialization."""

    def test_current_version_is_13(self):
        """Test that CURRENT_VERSION constant is set to 13."""
        assert CURRENT_VERSION == 13

    def test_v11_includes_all_prior_fields(self):
        """Test that v11 format includes all prior-version fields."""
        learner = AdaptiveLearner(heating_type=HeatingType.CONVECTOR)

        cycle = CycleMetrics(
            overshoot=0.18,
            undershoot=0.09,
            settling_time=20.0,
            oscillations=0,
            rise_time=12.0,
        )
        learner.add_cycle_metrics(cycle)

        data = learner.to_dict()

        # Check v8+ fields are present
        assert "format_version" in data
        assert "heating" in data
        assert "cooling" in data
        assert "undershoot_detector" in data
        assert "last_adjustment_time" in data
        assert "consecutive_converged_cycles" in data
        assert "pid_converged_for_ke" in data
        # Check v11 field
        assert "last_seasonal_shift" in data

    def test_mode_keyed_structure_preserved(self):
        """Test that mode-keyed structure (v5+) is preserved in v11."""
        learner = AdaptiveLearner(heating_type=HeatingType.FORCED_AIR)

        data = learner.to_dict()

        # Check mode-keyed structure
        assert "heating" in data
        assert "cooling" in data
        assert "cycle_history" in data["heating"]
        assert "auto_apply_count" in data["heating"]
        assert "convergence_confidence" in data["heating"]
        assert "cycle_history" in data["cooling"]
        assert "auto_apply_count" in data["cooling"]
        assert "convergence_confidence" in data["cooling"]


class TestLastSeasonalShiftPersistence:
    """Test that last_seasonal_shift survives serialization round-trips."""

    def test_seasonal_shift_none_by_default(self):
        """Fresh learner serializes last_seasonal_shift as None."""
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        data = learner.to_dict()
        assert data["last_seasonal_shift"] is None

    def test_seasonal_shift_serialized_as_iso8601(self):
        """When set, last_seasonal_shift is serialized as ISO-8601 string."""
        from datetime import timezone

        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        ts = __import__("datetime").datetime(2025, 3, 15, 10, 30, 0, tzinfo=timezone.utc)
        learner._validation._last_seasonal_shift = ts

        data = learner.to_dict()

        assert isinstance(data["last_seasonal_shift"], str)
        assert data["last_seasonal_shift"] == ts.isoformat()

    def test_seasonal_shift_round_trip(self):
        """last_seasonal_shift survives serialize → deserialize → restore."""
        from datetime import timezone

        learner1 = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        ts = __import__("datetime").datetime(2025, 3, 15, 10, 30, 0, tzinfo=timezone.utc)
        learner1._validation._last_seasonal_shift = ts

        data = learner1.to_dict()
        assert data["format_version"] == CURRENT_VERSION

        learner2 = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC)
        learner2.restore_from_dict(data)

        restored_shift = learner2._validation._last_seasonal_shift
        assert restored_shift is not None
        assert restored_shift == ts

    def test_seasonal_shift_null_round_trip(self):
        """None last_seasonal_shift round-trips to None (no shift recorded)."""
        learner1 = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        # Ensure it's None
        learner1._validation._last_seasonal_shift = None

        data = learner1.to_dict()

        learner2 = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner2.restore_from_dict(data)

        assert learner2._validation._last_seasonal_shift is None

    def test_seasonal_shift_auto_apply_block_survives_restart(self):
        """After restore, check_auto_apply_limits still enforces the block."""
        import datetime
        from homeassistant.util import dt as dt_util

        learner1 = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        # Simulate a shift 1 day ago (block lasts 7 days)
        one_day_ago = dt_util.utcnow() - datetime.timedelta(days=1)
        learner1._validation._last_seasonal_shift = one_day_ago

        data = learner1.to_dict()

        learner2 = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner2.restore_from_dict(data)

        # The block should still be active: check_auto_apply_limits returns an error string
        result = learner2.check_auto_apply_limits(1.5, 0.01, 10.0)
        assert result is not None
        assert "Seasonal shift block" in result

    def test_v10_migration_adds_null_seasonal_shift(self):
        """Migrating from v10 → v11 adds last_seasonal_shift=null."""
        v10_data = {
            "format_version": 10,
            "heating": {"cycle_history": [], "auto_apply_count": 0, "convergence_confidence": 0.0},
            "cooling": {"cycle_history": [], "auto_apply_count": 0, "convergence_confidence": 0.0},
            "undershoot_detector": {},
            "contribution_tracker": {
                "maintenance_contribution": 0.0,
                "heating_rate_contribution": 0.0,
                "recovery_cycle_count": 0,
            },
            "heating_rate_learner": {},
            "last_adjustment_time": None,
            "consecutive_converged_cycles": 0,
            "pid_converged_for_ke": False,
        }

        result = restore_learner_from_dict(v10_data)

        assert result["format_version"] == CURRENT_VERSION
        assert result["last_seasonal_shift"] is None


class TestVersionMigrations:
    """Test per-version migration: cycle_history always preserved."""

    def _load_fixture(self, name: str) -> dict:
        import json
        import pathlib

        fixtures_dir = pathlib.Path(__file__).parent / "fixtures"
        return json.loads((fixtures_dir / name).read_text())

    def test_v4_cycle_history_preserved(self):
        data = self._load_fixture("learner_v4.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert result["heating_convergence_confidence"] == pytest.approx(35.0)

    def test_v5_cycle_history_preserved(self):
        data = self._load_fixture("learner_v5.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert result["heating_convergence_confidence"] == pytest.approx(28.0)

    def test_v6_cycle_history_and_undershoot_preserved(self):
        data = self._load_fixture("learner_v6.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert result["heating_convergence_confidence"] == pytest.approx(42.0)
        assert result["undershoot_detector_state"]["thermal_debt"] == pytest.approx(12.5)

    def test_v7_merges_chronic_into_undershoot(self):
        data = self._load_fixture("learner_v7.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert "chronic_approach_detector" not in data
        assert result["undershoot_detector_state"]["thermal_debt"] == pytest.approx(8.0)

    @staticmethod
    def _v12(heating_applies=0, cooling_applies=0, version=12, stamp="2026-11-09T23:59:00+00:00"):
        data = AdaptiveLearner(heating_type=HeatingType.RADIATOR).to_dict()
        data.update(format_version=version, last_adjustment_time=stamp)
        data["heating"]["auto_apply_count"] = heating_applies
        data["cooling"]["auto_apply_count"] = cooling_applies
        data["undershoot_detector"]["cumulative_ki_multiplier"] = 2.5
        return data

    def test_v12_clears_the_nightly_cooldown_stamp_when_nothing_was_auto_applied(self):
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner.restore_from_dict(self._v12())

        assert learner.get_last_adjustment_time() is None
        assert "cumulative_ki_multiplier" not in learner.to_dict()["undershoot_detector"]

    @pytest.mark.parametrize(("heating_applies", "cooling_applies"), [(1, 0), (0, 2)])
    def test_v12_keeps_the_cooldown_stamp_after_an_auto_apply(self, heating_applies, cooling_applies):
        result = restore_learner_from_dict(self._v12(heating_applies, cooling_applies))
        assert result["last_adjustment_time"] is not None

    @pytest.mark.parametrize("stamp", ["2026-11-10T00:00:00+00:00", "2026-11-20T03:00:00+00:00"])
    def test_v12_keeps_a_stamp_from_after_the_fix_without_auto_applies(self, stamp):
        result = restore_learner_from_dict(self._v12(stamp=stamp))
        assert result["last_adjustment_time"].isoformat() == stamp

    def test_v12_leaves_an_unparsable_stamp_alone(self):
        assert _migrate_v12_to_v13(self._v12(stamp="not a date"))["last_adjustment_time"] == "not a date"

    def test_current_version_keeps_the_cooldown_stamp_without_auto_applies(self):
        """The clear is a one-off migration; a boost stamp saved since must survive a restart."""
        result = restore_learner_from_dict(self._v12(version=CURRENT_VERSION))
        assert result["last_adjustment_time"] is not None

    def test_v8_cycle_history_and_failures_preserved(self):
        data = self._load_fixture("learner_v8.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert result["undershoot_detector_state"]["consecutive_failures"] == 2

    def test_v9_contribution_tracker_preserved(self):
        data = self._load_fixture("learner_v9.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert result["contribution_tracker_state"]["maintenance_contribution"] == pytest.approx(18.5)
        assert result["contribution_tracker_state"]["recovery_cycle_count"] == 4

    def test_v10_cycle_history_preserved(self):
        data = self._load_fixture("learner_v10.json")
        result = restore_learner_from_dict(data)
        assert len(result["heating_cycle_history"]) == 1
        assert result["contribution_tracker_state"]["maintenance_contribution"] == pytest.approx(22.0)
        # v10 → v11 migration adds null last_seasonal_shift
        assert result["last_seasonal_shift"] is None

    def test_v11_drops_undershoot_that_repeats_the_start_gap(self):
        """Undershoot measured from the cold start equals starting_delta; it becomes unknown."""
        result = restore_learner_from_dict(self._load_fixture("learner_v11.json"))
        stale, genuine, at_target, no_delta = result["heating_cycle_history"]

        assert stale.undershoot is None
        assert stale.starting_delta == 0.3
        assert (genuine.overshoot, genuine.undershoot, genuine.starting_delta) == (0.1, 0.2, 0.3)
        assert at_target.undershoot == 0.0
        assert no_delta.undershoot == 0.03

    def test_v11_drops_undershoot_above_the_start_gap(self):
        """Dead time took the room below the start reading; the stale value is still the cold start."""
        data = self._load_fixture("learner_v11.json")
        data["heating"]["cycle_history"] = [
            {"overshoot": 1.9, "undershoot": 1.9, "oscillations": 0, "rise_time": 30.0, "starting_delta": 0.9},
            {"overshoot": 0.1, "undershoot": 0.2, "oscillations": 0, "rise_time": 30.0, "starting_delta": 0.9},
        ]

        inflated, settled = restore_learner_from_dict(data)["heating_cycle_history"]

        assert inflated.undershoot is None
        assert settled.undershoot == 0.2

    @pytest.mark.parametrize("heating", [None, {"cycle_history": None}])
    def test_v11_null_containers_migrate(self, heating):
        data = self._load_fixture("learner_v11.json")
        data["heating"] = heating

        assert restore_learner_from_dict(data)["format_version"] == CURRENT_VERSION

    def test_v11_cooling_undershoot_only_rounded(self):
        result = restore_learner_from_dict(self._load_fixture("learner_v11.json"))
        (cooling,) = result["cooling_cycle_history"]

        assert (cooling.undershoot, cooling.starting_delta) == (0.5, 0.5)

    def test_v11_restore_scan_ignores_dropped_undershoot(self):
        """The chronic-approach restore scan does not count a cold start as a failure."""
        stale = {"overshoot": None, "undershoot": 0.6, "oscillations": 0, "rise_time": None, "starting_delta": 0.6}
        data = self._load_fixture("learner_v11.json")
        data["heating"]["cycle_history"] = [dict(stale) for _ in range(6)]
        data["undershoot_detector"]["consecutive_failures"] = 0
        learner = AdaptiveLearner(heating_type=HeatingType.FLOOR_HYDRONIC, chronic_approach_historic_scan=True)

        learner.restore_from_dict(data)

        assert learner.undershoot_detector._consecutive_failures == 0
        assert learner.to_dict()["format_version"] == CURRENT_VERSION

    def test_all_versions_produce_current_format(self):
        """After migration, format_version == CURRENT_VERSION for all fixtures."""
        for fname in [
            "learner_v4.json",
            "learner_v5.json",
            "learner_v6.json",
            "learner_v7.json",
            "learner_v8.json",
            "learner_v9.json",
            "learner_v10.json",
            "learner_v11.json",
        ]:
            data = self._load_fixture(fname)
            result = restore_learner_from_dict(data)
            assert result["format_version"] == CURRENT_VERSION, f"Failed for {fname}"


class TestCooldownState:
    def test_cycles_since_last_adjustment_round_trips(self):
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner._cycles_since_last_adjustment = 2
        restored = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        restored.restore_from_dict(learner.to_dict())
        assert restored._cycles_since_last_adjustment == 2

    def test_missing_key_defaults_to_zero(self):
        data = AdaptiveLearner(heating_type=HeatingType.RADIATOR).to_dict()
        del data["cycles_since_last_adjustment"]
        restored = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        restored.restore_from_dict(data)
        assert restored._cycles_since_last_adjustment == 0

    def test_read_only_calculation_keeps_cooldown(self):
        learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
        learner.calculate_pid_adjustment(100.0, 0.01, 0.0)
        assert learner._last_adjustment_time is None
        assert learner._last_skip_reason == "insufficient_data"


def test_naive_restored_timestamps_are_read_as_utc():
    from datetime import datetime, timezone

    data = AdaptiveLearner(heating_type=HeatingType.RADIATOR).to_dict()
    data["last_adjustment_time"] = "2025-03-15T10:30:00"
    data["last_seasonal_shift"] = "2025-03-15T11:30:00"
    learner = AdaptiveLearner(heating_type=HeatingType.RADIATOR)
    learner.restore_from_dict(data)
    assert learner._last_adjustment_time == datetime(2025, 3, 15, 10, 30, tzinfo=timezone.utc)
    assert learner._validation._last_seasonal_shift == datetime(2025, 3, 15, 11, 30, tzinfo=timezone.utc)
