"""State restoration manager for Adaptive Climate integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.climate import HVACMode

from ..const import PIDChangeReason
from .pid_tuning import calculate_physics_gains

if TYPE_CHECKING:
    from homeassistant.core import State
    from ..climate import AdaptiveThermostat


_LOGGER = logging.getLogger(__name__)


class StateRestorer:
    """Manager for restoring thermostat state from Home Assistant's state restoration.

    Handles restoration of:
    - Target temperature setpoint
    - Active preset mode
    - HVAC mode
    - PID controller values (integral, gains, mode)
    - PID history for rollback support
    """

    def __init__(self, thermostat: AdaptiveThermostat) -> None:
        """Initialize the StateRestorer.

        Args:
            thermostat: Reference to the parent thermostat entity
        """
        self._thermostat = thermostat

    def restore(self, old_state: State | None) -> None:
        """Restore all state from a previous session.

        This is the main entry point that orchestrates the full restoration
        process by calling both _restore_state and _restore_pid_values.

        Args:
            old_state: The restored state object from async_get_last_state(),
                      or None if no previous state exists.
        """
        self._restore_state(old_state)
        if old_state is not None:
            self._restore_pid_values(old_state)
        else:
            # No saved state (fresh start) - ensure initial physics gains are recorded
            self._ensure_initial_gains_recorded()

    def _restore_state(self, old_state: State | None) -> None:
        """Restore climate entity state from Home Assistant's state restoration.

        This method restores:
        - Target temperature setpoint
        - Active preset mode
        - HVAC mode

        Note: Preset temperatures are not restored as they now come from controller config.

        Args:
            old_state: The restored state object from async_get_last_state(),
                      or None if no previous state exists.
        """
        # Import here to avoid circular imports
        from homeassistant.const import ATTR_TEMPERATURE
        from homeassistant.components.climate import ATTR_PRESET_MODE, HVACMode

        thermostat = self._thermostat

        if old_state is not None:
            # Restore target temperature
            if old_state.attributes.get(ATTR_TEMPERATURE) is None:
                if thermostat._target_temp is None:
                    if thermostat._ac_mode:
                        thermostat._target_temp = thermostat.max_temp
                    else:
                        thermostat._target_temp = thermostat.min_temp
                _LOGGER.warning(
                    "%s: No setpoint available in old state, falling back to %s",
                    thermostat.entity_id,
                    thermostat._target_temp,
                )
            else:
                thermostat._target_temp = float(old_state.attributes.get(ATTR_TEMPERATURE))

            # Restore preset mode
            if old_state.attributes.get(ATTR_PRESET_MODE) is not None:
                thermostat._attr_preset_mode = old_state.attributes.get(ATTR_PRESET_MODE)
                # Sync to temperature manager if initialized
                if thermostat._temperature_manager:
                    thermostat._temperature_manager.restore_state(
                        preset_mode=thermostat._attr_preset_mode,
                        saved_target_temp=thermostat._saved_target_temp,
                    )

            # Restore HVAC mode — guard against "unavailable"/"unknown" on restore
            if not thermostat._hvac_mode and old_state.state:
                # Build valid mode set from class attributes (works with StrEnum and test mocks)
                _valid_modes = frozenset(
                    v
                    for m in ("OFF", "HEAT", "COOL", "HEAT_COOL", "AUTO", "DRY", "FAN_ONLY")
                    if isinstance(v := getattr(HVACMode, m, None), str)
                )
                if old_state.state in _valid_modes:
                    thermostat.set_hvac_mode(old_state.state)
                else:
                    _LOGGER.warning(
                        "%s: Ignoring invalid HVAC mode %r on restore, falling back to OFF",
                        thermostat.entity_id,
                        old_state.state,
                    )
                    thermostat.set_hvac_mode(HVACMode.OFF)
        else:
            # No previous state, set defaults
            if thermostat._target_temp is None:
                if thermostat._ac_mode:
                    thermostat._target_temp = thermostat.max_temp
                else:
                    thermostat._target_temp = thermostat.min_temp
            _LOGGER.warning("%s: No setpoint to restore, setting to %s", thermostat.entity_id, thermostat._target_temp)

    def _restore_pid_values(self, old_state: State) -> None:
        """Restore PID controller values from Home Assistant's state restoration.

        This method restores:
        - PID integral value (pid_i)
        - PID gains: kp, ki, kd, ke (via gains_manager from pid_history)

        Args:
            old_state: The restored state object from async_get_last_state().
                      Must not be None.
        """
        thermostat = self._thermostat

        if old_state is None or thermostat._pid_controller is None:
            return

        # Restore PID integral value (check new name first, then legacy)
        integral_value = old_state.attributes.get("integral")
        if integral_value is None:
            integral_value = old_state.attributes.get("pid_i")  # Legacy name
        if isinstance(integral_value, (float, int)) and not isinstance(integral_value, bool):
            thermostat._i = float(integral_value)
            if thermostat._gains_manager:
                # Route through PIDStateManager so integral is clamped to current
                # [out_min - E - F, out_max - E - F] bounds — handles the case where
                # out_max / Ke / F changed across restart (C05).
                thermostat._gains_manager.set_integral(thermostat._i, PIDChangeReason.RESTORE)
                # Sync _i to the post-clamp value stored in the PID controller
                thermostat._i = thermostat._pid_controller.integral
            else:
                thermostat._pid_controller.integral = thermostat._i
                thermostat._pid_controller.clamp_integral(
                    external=thermostat._pid_controller._external,
                    feedforward=thermostat._pid_controller._feedforward,
                )
            _LOGGER.info("%s: Restored integral=%.2f", thermostat.entity_id, thermostat._i)
        else:
            _LOGGER.warning(
                "%s: No integral in old_state (integral=%s, pid_i=%s). Available attrs: %s",
                thermostat.entity_id,
                old_state.attributes.get("integral"),
                old_state.attributes.get("pid_i"),
                list(old_state.attributes.keys()),
            )

        # Restore PID gains (kp, ki, kd, ke) via gains_manager
        if thermostat._gains_manager:
            # Use gains_manager's restore_from_state() which handles:
            # - Restoring kp, ki, kd, ke from attributes (defaults ke to 0.0)
            # - Recording a snapshot with reason='restore'
            # - Migrating old history format
            thermostat._gains_manager.restore_from_state(old_state)

            # Only 0.74.0 saved `proportional`. It had reset the heating Kp for a P term on the error,
            # which is far too large for this P term. No other version saves it, so this runs once.
            if "proportional" in old_state.attributes:
                self._undo_kp_migration(old_state)

            # Ensure initial physics gains are recorded if history is empty
            # This handles fresh starts where no saved state exists
            thermostat._gains_manager.ensure_initial_history_recorded()

            # Log restored values (access via properties which read from gains_manager)
            _LOGGER.info(
                "%s: Restored PID values via gains_manager - Kp=%.4f, Ki=%.5f, Kd=%.3f, Ke=%s",
                thermostat.entity_id,
                thermostat._kp,
                thermostat._ki,
                thermostat._kd,
                thermostat._ke or 0,
            )
        else:
            # This should never happen since gains_manager is initialized in async_setup_managers()
            # before restore() is called. Log error and skip gain restoration.
            _LOGGER.error(
                "%s: gains_manager not available during restoration - this indicates an initialization order bug",
                thermostat.entity_id,
            )

        # Restore actuator cycle counts for wear tracking
        if thermostat._heater_controller:
            # Handle cycle_count - new structure (dict or int) or old structure (separate fields)
            cycle_count = old_state.attributes.get("cycle_count")
            if cycle_count is not None:
                if isinstance(cycle_count, dict):
                    # New structure: {"heater": N, "cooler": M}
                    heater_count = cycle_count.get("heater", 0)
                    cooler_count = cycle_count.get("cooler", 0)
                else:
                    # New structure for demand_switch: single int
                    heater_count = cycle_count
                    cooler_count = 0

                # Apply counts from new structure
                thermostat._heater_controller.set_heater_cycle_count(int(heater_count))
                thermostat._heater_controller.set_cooler_cycle_count(int(cooler_count))
                _LOGGER.info(
                    "%s: Restored cycle_count heater=%d, cooler=%d",
                    thermostat.entity_id,
                    int(heater_count),
                    int(cooler_count),
                )
            else:
                # Old structure: separate fields (backward compatibility)
                heater_count = old_state.attributes.get("heater_cycle_count")
                if heater_count is not None:
                    thermostat._heater_controller.set_heater_cycle_count(int(heater_count))
                    _LOGGER.info("%s: Restored heater_cycle_count=%d", thermostat.entity_id, int(heater_count))

                cooler_count = old_state.attributes.get("cooler_cycle_count")
                if cooler_count is not None:
                    thermostat._heater_controller.set_cooler_cycle_count(int(cooler_count))
                    _LOGGER.info("%s: Restored cooler_cycle_count=%d", thermostat.entity_id, int(cooler_count))

            # NOTE: duty_accumulator is intentionally NOT restored across restarts.
            # The accumulator handles sub-threshold duty within a single session, but
            # restoring it can cause spurious heating when combined with a restored
            # PID integral that keeps control_output positive even when temp > setpoint.

            # The cycle session is not restored: the fresh CycleTrackerManager starts idle, and a restored
            # active flag would block every future CYCLE_STARTED. The next heater turn-on starts a new session.
            if old_state.attributes.get("_cycle_active"):
                _LOGGER.debug("%s: Discarded stale cycle session from before restart", thermostat.entity_id)

        # Note: PID history restoration is now handled by gains_manager.restore_from_state()
        # called earlier in this method (line 150)

    def _undo_kp_migration(self, old_state: State) -> None:
        """Put the heating Kp back to what it was before 0.74.0 reset it, or to physics when that is not known."""
        thermostat = self._thermostat
        history = old_state.attributes.get("pid_history")
        heating = history.get("heating") or [] if isinstance(history, dict) else []
        resets = [n for n, entry in enumerate(heating) if entry.get("reason") == "kp_migration"]
        new_kp = heating[resets[-1] - 1].get("kp") if resets and resets[-1] > 0 else None
        if new_kp is None:
            try:
                physics = calculate_physics_gains(thermostat)
            except ValueError:
                physics = None
            if physics is None:
                if not resets:  # 0.74.0 left the Kp of a zone without a room size alone
                    return
                _LOGGER.warning(
                    "%s: Kp was set by 0.74.0 and cannot be put back without a room size; reset the PID to physics",
                    thermostat.entity_id,
                )
                return
            new_kp = physics[1]
        old_kp = thermostat._gains_manager.get_gains(HVACMode.HEAT).kp
        thermostat._gains_manager.set_gains(PIDChangeReason.KP_MIGRATION_UNDO, kp=new_kp, mode=HVACMode.HEAT)
        # Cycles recorded with the 0.74.0 Kp say nothing about this loop
        coordinator = thermostat._coordinator
        learner = coordinator.get_adaptive_learner(thermostat.entity_id) if coordinator else None
        if learner:
            learner.clear_history(HVACMode.HEAT)
        _LOGGER.info("%s: Kp from 0.74.0 put back: %.4f -> %.4f (Ki and Kd kept)", thermostat.entity_id, old_kp, new_kp)

    def _ensure_initial_gains_recorded(self) -> None:
        """Ensure initial physics-calculated gains are recorded to history.

        Called when no saved state exists (fresh start). Records the initial
        physics-calculated gains to pid_history with PHYSICS_INIT reason.
        """
        thermostat = self._thermostat

        if thermostat._gains_manager:
            thermostat._gains_manager.ensure_initial_history_recorded()
            _LOGGER.info("%s: Recorded initial physics gains to history", thermostat.entity_id)
