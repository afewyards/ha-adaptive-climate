"""PWM (Pulse Width Modulation) controller for Adaptive Climate integration.

Manages duty accumulation for sub-threshold PID outputs and PWM switching logic.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any, Callable

# These imports are only needed when running in Home Assistant
try:
    from homeassistant.components.climate import HVACMode

    HAS_HOMEASSISTANT = True
except ImportError:
    HAS_HOMEASSISTANT = False
    HVACMode = Any

from .heat_pipeline import HeatPipeline

if TYPE_CHECKING:
    from ..climate import AdaptiveThermostat
    from .heater_controller import HeaterController
    from .zone_timing import ZoneTimingSet

_LOGGER = logging.getLogger(__name__)


class PWMController:
    """Controller for PWM (Pulse Width Modulation) operations.

    Handles duty accumulation for sub-threshold PID outputs and PWM switching.
    When PID output is too small to sustain min_open_time, the controller
    accumulates "duty credit" over time until enough accumulates to fire a minimum pulse.
    """

    def __init__(
        self,
        thermostat: AdaptiveThermostat,
        pwm_duration: int,
        difference: float,
        min_open_time: float,
        min_closed_time: float,
        valve_actuation_time: float = 0.0,
        heat_pipeline: HeatPipeline | None = None,
    ):
        """Initialize the PWMController.

        Args:
            thermostat: Reference to the parent thermostat entity
            pwm_duration: PWM period in seconds
            difference: Output range (max - min)
            min_open_time: Minimum open time in seconds
            min_closed_time: Minimum closed time in seconds
            valve_actuation_time: Valve actuation time in seconds (default: 0.0)
            heat_pipeline: Optional HeatPipeline for exponential committed-heat tracking.
                When provided, ``calculate_adjusted_on_time`` subtracts in-flight heat
                from the required on-time instead of blindly adding transport_delay.
        """
        self._thermostat = thermostat
        self._pwm = pwm_duration
        self._difference = difference
        self._min_open_time = min_open_time
        self._min_closed_time = min_closed_time
        self._valve_actuation_time = valve_actuation_time
        self._transport_delay: float = 0.0
        self._heat_pipeline: HeatPipeline | None = heat_pipeline

        # Duty accumulator for sub-threshold outputs
        self._duty_accumulator_seconds: float = 0.0
        self._last_accumulator_calc_time: float | None = None

        self._zone_set: ZoneTimingSet | None = None
        self._skip_slot = False
        self._threshold_reached_at: float | None = None

        # monotonic; set by async_pwm_switch for the zone's heating-blocks attribute
        self.closes_at: float | None = None
        self.next_open_at: float | None = None

    def set_zone_timing(self, zone_set: ZoneTimingSet | None) -> None:
        self._zone_set = zone_set

    def skip_slot_once(self) -> None:
        """Let the next pulse start without waiting for the zone's slot."""
        if self._zone_set is not None:
            self._skip_slot = True

    def report_output(
        self,
        hvac_mode: HVACMode,
        on_time: float,
        started: bool = False,
        now: float | None = None,
        closes_at: float | None = None,
    ) -> None:
        """Tell the zone's timing set the commanded on-time (0: no demand), whether the pulse just started,
        and when the open valve is due to close."""
        if self._zone_set is None:
            return
        now = time.monotonic() if now is None else now
        self._zone_set.report(self._thermostat.entity_id, self._mode(hvac_mode), on_time, now, closes_at)
        if started:
            self._mark_started(now)

    @staticmethod
    def _mode(hvac_mode: HVACMode) -> str:
        return "cool" if hvac_mode == HVACMode.COOL else "heat"  # HEAT_COOL drives the heater

    def _mark_started(self, now: float) -> None:
        """Book the start at ``now``, taken before the turn-on, so a rollover during it cannot move it."""
        self._skip_slot = False
        if self._zone_set is not None:
            self._zone_set.mark_started(self._thermostat.entity_id, now, self._held_open_time)

    @property
    def _held_open_time(self) -> float:
        """How long HeaterController keeps a valve open at least (its effective_min_open_time)."""
        return self._min_open_time + self._valve_actuation_time + self._transport_delay

    def report_closing(self, hvac_mode: HVACMode, heater_controller: HeaterController, time_changed: float) -> None:
        """Report no demand; a valve that is still open closes now, or when its minimum open time is over."""
        if self._zone_set is None:
            return
        now = time.monotonic()
        closes_at = max(now, time_changed + self._held_open_time) if heater_controller.is_active(hvac_mode) else None
        self.report_output(hvac_mode, 0.0, now=now, closes_at=closes_at)

    def _may_start(
        self,
        on_time: float,
        due_at: float,
        own_timer_done: bool,
        get_cycle_start_time: Callable[[], float],
        now: float,
    ) -> bool:
        """The set decides when a pulse of ``on_time`` due at ``due_at`` starts; without a set or an on-time,
        the zone's own timer does."""
        if self._zone_set is None or on_time <= 0:
            return own_timer_done
        # same check as HeaterController.async_turn_on: a start it refuses would use up the slot
        if now - get_cycle_start_time() < self._min_closed_time:
            return False
        return self._skip_slot or self._zone_set.may_start(self._thermostat.entity_id, now, due_at=due_at)

    def _accumulator_may_fire(self, hvac_mode: HVACMode, get_cycle_start_time: Callable[[], float], now: float) -> bool:
        if self._zone_set is None:
            return True
        if self._threshold_reached_at is None:
            self._threshold_reached_at = now
        self.report_output(hvac_mode, self._min_open_time, now=now)
        return self._may_start(self._min_open_time, self._threshold_reached_at, True, get_cycle_start_time, now)

    def update_open_closed_times(
        self,
        min_open_time: float,
        min_closed_time: float,
    ) -> None:
        """Update the minimum open/closed times.

        This is used when the PID mode changes, as different modes
        may have different minimum cycle requirements.

        Args:
            min_open_time: Minimum open time in seconds
            min_closed_time: Minimum closed time in seconds
        """
        self._min_open_time = min_open_time
        self._min_closed_time = min_closed_time

    def set_transport_delay(self, delay_seconds: float) -> None:
        """Set the manifold transport delay.

        Args:
            delay_seconds: Transport delay in seconds (0 if manifold warm)
        """
        self._transport_delay = delay_seconds

    @property
    def _max_accumulator(self) -> float:
        """Return maximum accumulator value (2x min_open_time)."""
        return 2.0 * self._min_open_time

    @property
    def duty_accumulator_seconds(self) -> float:
        """Return the current duty accumulator value in seconds."""
        return self._duty_accumulator_seconds

    @property
    def min_open_time(self) -> float:
        """Return the minimum open time in seconds."""
        return self._min_open_time

    def set_duty_accumulator(self, seconds: float) -> None:
        """Set the duty accumulator value (used during state restoration).

        Args:
            seconds: Accumulator value in seconds
        """
        self._duty_accumulator_seconds = min(seconds, self._max_accumulator)

    def reset_duty_accumulator(self) -> None:
        """Reset duty accumulator to zero.

        Called when:
        - Setpoint changes significantly (>0.5°C)
        - HVAC mode changes to OFF
        - Contact sensor opens (window/door)
        """
        self._duty_accumulator_seconds = 0.0
        self._last_accumulator_calc_time = None
        self._threshold_reached_at = None

    def _calculate_heat_duration(
        self,
        control_output: float,
        difference: float,
    ) -> float:
        """Calculate raw heat delivery duration from PID output.

        This is the heat delivery time without any valve actuation or minimum
        cycle adjustments. Used for accumulation logic.

        Args:
            control_output: Current PID control output
            difference: Output range (max - min)

        Returns:
            Raw heat duration in seconds
        """
        if difference == 0 or control_output == 0:
            return 0.0

        duty = control_output / difference
        return self._pwm * duty

    def set_heat_pipeline(self, pipeline: HeatPipeline) -> None:
        """Inject or replace the heat pipeline (used when pipeline is created lazily).

        Args:
            pipeline: HeatPipeline instance to use for committed-heat tracking.
        """
        self._heat_pipeline = pipeline

    def calculate_adjusted_on_time(
        self,
        control_output: float,
        difference: float,
    ) -> float:
        """Calculate valve-on duration accounting for actuation and transport delays.

        **Exponential model (when HeatPipeline is available):**
        Subtracts already-committed in-flight heat from the desired heat quantum.
        This eliminates the M05 asymmetry bug (transport_delay was added on open but
        not symmetrically removed on close) and adapts each burst to actual pipe state:

            needed = max(0, heat_duration - committed_heat_remaining)
            on_time = valve_actuation_time + max(needed, min_open_time)

        If ``needed == 0`` the valve stays closed — committed heat is already enough.

        **Legacy linear model (no HeatPipeline):**
        Preserves previous behaviour for backward compatibility:

            on_time = transport_delay + valve_actuation_time + max(heat_duration, min_open_time)

        Args:
            control_output: Current PID control output
            difference: Output range (max - min)

        Returns:
            Adjusted on-time in seconds.  Zero means "don't open valve this cycle".
        """
        heat_duration = self._calculate_heat_duration(control_output, difference)
        if heat_duration == 0:
            return 0.0

        if self._heat_pipeline is not None:
            # Exponential model: subtract in-flight heat so we don't over-deliver
            committed = self._heat_pipeline.committed_heat_remaining(time.monotonic())
            needed = max(0.0, heat_duration - committed)
            if needed == 0.0:
                return 0.0
            return self._valve_actuation_time + max(needed, self._min_open_time)

        # Legacy linear model: add full transport_delay + valve_actuation_time
        # (kept for backward compatibility with systems that have no pipeline)
        return self._transport_delay + self._valve_actuation_time + max(heat_duration, self._min_open_time)

    def get_close_command_offset(self) -> float:
        """Get offset in seconds to send close command early.

        Returns half the valve actuation time, since the valve will continue
        delivering heat while it closes.

        Returns:
            Offset in seconds
        """
        return self._valve_actuation_time / 2

    async def async_pwm_switch(
        self,
        control_output: float,
        hvac_mode: HVACMode,
        heater_controller,  # Import cycle prevention - pass controller
        get_cycle_start_time: Callable[[], float],
        set_is_heating: Callable[[bool], None],
        set_last_heat_cycle_time: Callable[[float], None],
        time_changed: float,
        set_time_changed: Callable[[float], None],
        force_on: bool,
        force_off: bool,
        set_force_on: Callable[[bool], None],
        set_force_off: Callable[[bool], None],
    ) -> None:
        """Turn off and on the heater proportionally to control_value.

        Args:
            control_output: Current PID control output
            hvac_mode: Current HVAC mode
            heater_controller: HeaterController instance for device operations
            get_cycle_start_time: Callable that returns cycle start time
            set_is_heating: Callback to set heating state
            set_last_heat_cycle_time: Callback to set last heat cycle time
            time_changed: Last time state changed
            set_time_changed: Callback to set time changed
            force_on: Force turn on flag
            force_off: Force turn off flag
            set_force_on: Callback to set force on flag
            set_force_off: Callback to set force off flag
        """
        entities = heater_controller.get_entities(hvac_mode)
        thermostat_entity_id = self._thermostat.entity_id

        time_passed = time.monotonic() - time_changed
        self.closes_at = None
        self.next_open_at = None

        # Handle no-demand cases - reset accumulator and turn off
        # HEAT mode: positive output = demand, zero/negative = no demand
        # COOL mode: negative output = demand, zero/positive = no demand
        no_demand = (
            control_output == 0
            or (hvac_mode == HVACMode.HEAT and control_output < 0)
            or (hvac_mode == HVACMode.COOL and control_output > 0)
        )
        if no_demand:
            self._duty_accumulator_seconds = 0.0
            self._last_accumulator_calc_time = None
            self._skip_slot = False
            self.report_closing(hvac_mode, heater_controller, time_changed)
            await heater_controller.async_turn_off(
                hvac_mode=hvac_mode,
                get_cycle_start_time=get_cycle_start_time,
                set_is_heating=set_is_heating,
                set_last_heat_cycle_time=set_last_heat_cycle_time,
            )
            set_force_on(False)
            set_force_off(False)
            return

        # Compute time_on based on PWM duration and PID output
        # Use calculate_adjusted_on_time to account for valve actuation delay
        time_on = self.calculate_adjusted_on_time(
            control_output=abs(control_output),
            difference=self._difference,
        )
        time_off = self._pwm - time_on

        # For accumulation check, use raw heat duration (not adjusted on-time)
        heat_duration = self._calculate_heat_duration(
            control_output=abs(control_output),
            difference=self._difference,
        )

        # If calculated heat duration < min_open_time, accumulate duty
        if 0 < heat_duration < self._min_open_time:
            # If heater is already ON (e.g., during minimum pulse), don't accumulate
            # but DO try to turn off (respects min_cycle protection internally)
            if heater_controller.is_active(hvac_mode):
                _LOGGER.debug(
                    "%s: Sub-threshold output but heater already ON - attempting turn off",
                    thermostat_entity_id,
                )
                # Reset accumulator to prevent immediate re-firing after turn-off
                self._duty_accumulator_seconds = 0.0
                self._last_accumulator_calc_time = None
                self.report_closing(hvac_mode, heater_controller, time_changed)
                await heater_controller.async_turn_off(
                    hvac_mode=hvac_mode,
                    get_cycle_start_time=get_cycle_start_time,
                    set_is_heating=set_is_heating,
                    set_last_heat_cycle_time=set_last_heat_cycle_time,
                )
                set_force_on(False)
                set_force_off(False)
                return

            # Check if accumulator has already reached threshold to fire minimum pulse
            at_threshold = self._duty_accumulator_seconds >= self._min_open_time
            if at_threshold:
                # Safety check: don't fire if heating would be counterproductive
                # (This can happen after restart when PID integral keeps output positive
                # even though temperature is already above setpoint)
                current_temp = getattr(self._thermostat, "_current_temp", None)
                target_temp = getattr(self._thermostat, "_target_temp", None)
                if isinstance(current_temp, (int, float)) and isinstance(target_temp, (int, float)):
                    if hvac_mode == HVACMode.HEAT and current_temp >= target_temp:
                        _LOGGER.info(
                            "%s: Accumulator threshold reached but skipping pulse - "
                            "temp %.2f°C already at/above target %.2f°C. Resetting accumulator.",
                            thermostat_entity_id,
                            current_temp,
                            target_temp,
                        )
                        self._duty_accumulator_seconds = 0.0
                        self._last_accumulator_calc_time = None
                        await heater_controller.async_turn_off(
                            hvac_mode=hvac_mode,
                            get_cycle_start_time=get_cycle_start_time,
                            set_is_heating=set_is_heating,
                            set_last_heat_cycle_time=set_last_heat_cycle_time,
                        )
                        set_force_on(False)
                        set_force_off(False)
                        return
                    elif hvac_mode == HVACMode.COOL and current_temp <= target_temp:
                        _LOGGER.info(
                            "%s: Accumulator threshold reached but skipping pulse - "
                            "temp %.2f°C already at/below target %.2f°C. Resetting accumulator.",
                            thermostat_entity_id,
                            current_temp,
                            target_temp,
                        )
                        self._duty_accumulator_seconds = 0.0
                        self._last_accumulator_calc_time = None
                        await heater_controller.async_turn_off(
                            hvac_mode=hvac_mode,
                            get_cycle_start_time=get_cycle_start_time,
                            set_is_heating=set_is_heating,
                            set_last_heat_cycle_time=set_last_heat_cycle_time,
                        )
                        set_force_on(False)
                        set_force_off(False)
                        return

            now = time.monotonic()
            if at_threshold and self._accumulator_may_fire(hvac_mode, get_cycle_start_time, now):
                _LOGGER.info(
                    "%s: Accumulator threshold reached (%.0fs >= %.0fs). Firing minimum pulse.",
                    thermostat_entity_id,
                    self._duty_accumulator_seconds,
                    self._min_open_time,
                )
                # Set demand state before turning on
                heater_controller._has_demand = True

                # Fire minimum pulse
                await heater_controller.async_turn_on(
                    hvac_mode=hvac_mode,
                    get_cycle_start_time=get_cycle_start_time,
                    set_is_heating=set_is_heating,
                    set_last_heat_cycle_time=set_last_heat_cycle_time,
                )

                # Update time tracking
                set_time_changed(time.monotonic())

                # Subtract minimum pulse duration from accumulator
                self._duty_accumulator_seconds -= self._min_open_time
                self._threshold_reached_at = None
                self._mark_started(now)

                set_force_on(False)
                set_force_off(False)
                return

            # Below threshold (or held for its slot) - accumulate duty scaled by actual elapsed time
            # heat_duration is for the full PWM period; scale by actual interval
            if self._duty_accumulator_seconds < self._min_open_time:
                self._threshold_reached_at = None
                self.report_output(hvac_mode, 0.0)
            current_time = time.monotonic()
            duty_fraction = abs(control_output) / self._difference
            remaining = max(0.0, self._min_open_time - self._duty_accumulator_seconds)
            self.next_open_at = now + remaining / duty_fraction if duty_fraction else None
            if self._last_accumulator_calc_time is not None:
                actual_dt = current_time - self._last_accumulator_calc_time
                # duty_to_add = actual_dt * (heat_duration / pwm) = actual_dt * duty_fraction
                duty_to_add = actual_dt * heat_duration / self._pwm
            else:
                # First calculation - don't accumulate, just set baseline
                duty_to_add = 0.0
            self._last_accumulator_calc_time = current_time

            self._duty_accumulator_seconds = min(
                self._duty_accumulator_seconds + duty_to_add,
                self._max_accumulator,
            )
            _LOGGER.debug(
                "%s: Sub-threshold output - accumulated %.1fs (total: %.0fs / %.0fs)",
                thermostat_entity_id,
                duty_to_add,
                self._duty_accumulator_seconds,
                self._min_open_time,
            )
            await heater_controller.async_turn_off(
                hvac_mode=hvac_mode,
                get_cycle_start_time=get_cycle_start_time,
                set_is_heating=set_is_heating,
                set_last_heat_cycle_time=set_last_heat_cycle_time,
            )
            set_force_on(False)
            set_force_off(False)
            return

        # Normal duty threshold met - reset accumulator
        self._duty_accumulator_seconds = 0.0
        self._last_accumulator_calc_time = None

        if 0 < time_off < self._min_closed_time:
            # time_off is too short, increase time_on and time_off
            time_on *= self._min_closed_time / time_off
            # Clamp time_on to ensure time_off remains at least min_closed_time
            time_on = min(time_on, self._pwm - self._min_closed_time)
            time_off = self._min_closed_time

        is_device_active = heater_controller.is_active(hvac_mode)

        # Calculate when to send the close command (earlier by half valve actuation time)
        close_command_offset = self.get_close_command_offset()
        time_to_close = time_on - close_command_offset
        closes_at = time_changed + max(time_to_close, self._held_open_time) if is_device_active else None
        self.report_output(hvac_mode, max(time_to_close, 0.0), closes_at=closes_at)

        if is_device_active:
            self.closes_at = closes_at
            self.next_open_at = time_changed + self._pwm
            if time_to_close <= time_passed or force_off:
                _LOGGER.info("%s: ON time passed. Request turning OFF %s", thermostat_entity_id, ", ".join(entities))
                await heater_controller.async_turn_off(
                    hvac_mode=hvac_mode,
                    get_cycle_start_time=get_cycle_start_time,
                    set_is_heating=set_is_heating,
                    set_last_heat_cycle_time=set_last_heat_cycle_time,
                )
                set_time_changed(time.monotonic())
            else:
                _LOGGER.info(
                    "%s: Time until %s turns OFF: %s sec",
                    thermostat_entity_id,
                    ", ".join(entities),
                    int(time_to_close - time_passed),
                )
                await heater_controller.async_turn_on(
                    hvac_mode=hvac_mode,
                    get_cycle_start_time=get_cycle_start_time,
                    set_is_heating=set_is_heating,
                    set_last_heat_cycle_time=set_last_heat_cycle_time,
                )
        else:
            due_at = time_changed + time_off
            now = time.monotonic()
            planned = (
                self._zone_set.planned_start(thermostat_entity_id, self._mode(hvac_mode)) if self._zone_set else None
            )
            self.next_open_at = due_at if planned is None else planned
            # in COOL a lowered setpoint raises demand but sets force_off; with a set it skips the slot like force_on
            setpoint_bypass = force_on or (self._zone_set is not None and hvac_mode == HVACMode.COOL and force_off)
            if setpoint_bypass or self._may_start(
                time_to_close, due_at, time_off <= time_passed, get_cycle_start_time, now
            ):
                _LOGGER.info("%s: OFF time passed. Request turning ON %s", thermostat_entity_id, ", ".join(entities))
                await heater_controller.async_turn_on(
                    hvac_mode=hvac_mode,
                    get_cycle_start_time=get_cycle_start_time,
                    set_is_heating=set_is_heating,
                    set_last_heat_cycle_time=set_last_heat_cycle_time,
                )
                set_time_changed(time.monotonic())
                if time_to_close > 0:  # a 0 s pulse does not use up the slot
                    self._mark_started(now)
            else:
                if self._zone_set is not None and time_to_close > 0:
                    _LOGGER.info(
                        "%s: Waiting for its slot in %s to turn ON %s",
                        thermostat_entity_id,
                        self._zone_set.name,
                        ", ".join(entities),
                    )
                else:
                    _LOGGER.info(
                        "%s: Time until %s turns ON: %s sec",
                        thermostat_entity_id,
                        ", ".join(entities),
                        int(time_off - time_passed),
                    )
                await heater_controller.async_turn_off(
                    hvac_mode=hvac_mode,
                    get_cycle_start_time=get_cycle_start_time,
                    set_is_heating=set_is_heating,
                    set_last_heat_cycle_time=set_last_heat_cycle_time,
                )

        set_force_on(False)
        set_force_off(False)
