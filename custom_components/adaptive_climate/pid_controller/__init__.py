from __future__ import annotations

import logging
import math
from time import monotonic

from .integral_drain import IntegralDrainGate

_LOGGER = logging.getLogger(__name__)

# Import constants with fallback for test environment
try:
    from ..const import INTEGRAL_DECAY_THRESHOLDS, HEATING_TYPE_CHARACTERISTICS
except (ImportError, ValueError):
    # Fallback for test environment or standalone usage
    INTEGRAL_DECAY_THRESHOLDS = {
        "floor_hydronic": 30.0,
        "radiator": 40.0,
        "convector": 50.0,
        "forced_air": 60.0,
    }
    HEATING_TYPE_CHARACTERISTICS = {
        "floor_hydronic": {"decay_exponent": 2.0},
        "radiator": {"decay_exponent": 1.0},
        "convector": {"decay_exponent": 1.0},
        "forced_air": {"decay_exponent": 0.5},
    }

# Minimum time delta (seconds) required for integral/derivative updates
# Rationale: 5s allows 5s sensor intervals, provides 5:1 SNR for 0.1°C noise, 102x safety margin vs 0.049s spike
# Balances responsiveness with noise rejection for fast sensor update rates
MIN_DT_FOR_DERIVATIVE = 5.0

# Threshold (°C) for bumpless transfer: skip if setpoint changed or error exceeds this
BUMPLESS_TRANSFER_THRESHOLD = 2.0

# Integral accumulation rate during transport delay dead time (25% of normal)
DEAD_TIME_INTEGRAL_RATE = 0.25


# Based on Arduino PID Library
# See https://github.com/br3ttb/Arduino-PID-Library
class PID:
    error: float

    def __init__(
        self,
        kp,
        ki,
        kd,
        ke=0,
        ke_wind=0.02,
        out_min=float("-inf"),
        out_max=float("+inf"),
        sampling_period=0,
        cold_tolerance=0.3,
        hot_tolerance=0.3,
        derivative_filter_alpha=0.15,
        integral_decay_multiplier=1.5,
        integral_exp_decay_tau=None,
        heating_type="radiator",
    ):
        """A proportional-integral-derivative controller using P-on-M (proportional-on-measurement).
        :param kp: Proportional coefficient.
        :type kp: float
        :param ki: Integral coefficient in units of %/(°C·hour).
        :type ki: float
        :param kd: Derivative coefficient in units of %/(°C/hour).
        :type kd: float
        :param ke: Outdoor temperature compensation coefficient.
        :type ke: float
        :param ke_wind: Wind speed compensation coefficient (per m/s).
        :type ke_wind: float
        :param out_min: Lower output limit.
        :type out_min: float
        :param out_max: Upper output limit.
        :type out_max: float
        :param sampling_period: time period between two PID calculations in seconds
        :type sampling_period: float
        :param cold_tolerance: Temperature below setpoint to trigger heating when PID mode is OFF.
        :type cold_tolerance: float
        :param hot_tolerance: Temperature above setpoint to trigger cooling when PID mode is OFF.
        :type hot_tolerance: float
        :param derivative_filter_alpha: EMA filter alpha for derivative term (0.0-1.0).
                                       Lower values = more filtering. 1.0 = no filter.
        :type derivative_filter_alpha: float
        :param integral_decay_multiplier: Multiplier for integral decay when error opposes integral sign.
                                          Higher values = faster decay during overhang. Minimum 1.0.
        :type integral_decay_multiplier: float
        :param integral_exp_decay_tau: Time constant (hours) for exponential integral decay during overhang.
                                       Half-life = 0.693 * tau. None disables exponential decay.
        :type integral_exp_decay_tau: float
        :param heating_type: Heating system type (floor_hydronic, radiator, convector, forced_air).
        :type heating_type: str
        """
        if kp is None:
            raise ValueError("kp must be specified")
        if ki is None:
            raise ValueError("ki must be specified")
        if kd is None:
            raise ValueError("kd must be specified")
        if out_min >= out_max:
            raise ValueError("out_min must be less than out_max")

        self._Kp = kp
        self._Ki = ki
        self._Kd = kd
        self._Ke = ke
        self._Ke_wind = ke_wind
        self._out_min = out_min
        self._out_max = out_max
        self._proportional = 0.0
        self._integral = 0.0
        self._derivative = 0.0
        self._derivative_filtered = 0.0  # EMA-filtered derivative value
        self._derivative_filter_alpha = derivative_filter_alpha
        self._last_set_point = 0
        self._set_point = 0
        self._input = None
        self._input_time = None
        self._last_input = None
        self._last_input_time = None
        self._error = 0
        self._input_diff = 0
        self._dext = 0
        self._dt = 0
        self._last_output = 0
        self._output = 0
        self._proportional = 0
        self._derivative = 0
        self._external = 0
        self._feedforward = 0.0
        self._mode = "AUTO"
        self._sampling_period = sampling_period
        self._cold_tolerance = cold_tolerance
        self._hot_tolerance = hot_tolerance
        self._last_output_before_off = None  # Stores output before switching to OFF mode for bumpless transfer
        self._wind_speed = 0.0  # Current wind speed in m/s (defaults to 0 if unavailable)
        self._integral_decay_multiplier = max(1.0, integral_decay_multiplier)
        self._integral_exp_decay_tau = integral_exp_decay_tau
        self._heating_type = heating_type
        self._auto_apply_count = 0
        self._drain_gate = IntegralDrainGate()
        # Clamping state tracking for learning feedback
        self._was_clamped = False
        self._clamp_reason = None  # 'tolerance' or 'safety_net'
        # Dead time (transport delay) tracking
        self._transport_delay: float | None = None  # Transport delay in minutes
        self._dead_time_start: float | None = None  # Start time of dead time period (input_time)

    @property
    def mode(self):
        return self._mode

    @mode.setter
    def mode(self, mode):
        if mode.upper() not in ["AUTO", "OFF"]:
            raise ValueError(f"mode must be 'AUTO' or 'OFF', got '{mode}'")
        new_mode = mode.upper()
        # Store output before switching to OFF for bumpless transfer
        if self._mode == "AUTO" and new_mode == "OFF":
            self._last_output_before_off = self._output
        # Clear samples when switching from OFF to AUTO to prevent stale data
        if self._mode == "OFF" and new_mode == "AUTO":
            self.clear_samples()
        self._mode = new_mode

    @property
    def out_max(self):
        return self._out_max

    @out_max.setter
    def out_max(self, out_max):
        self._out_max = out_max

    @property
    def out_min(self):
        return self._out_min

    @out_min.setter
    def out_min(self, out_min):
        self._out_min = out_min

    @property
    def sampling_period(self):
        return self._sampling_period

    @property
    def error(self):
        return self._error

    @property
    def proportional(self):
        return self._proportional

    @property
    def integral(self):
        return self._integral

    @integral.setter
    def integral(self, i):
        if not isinstance(i, float):
            raise ValueError(f"Integral should be a float, got {type(i).__name__}")
        if not math.isfinite(i):
            raise ValueError(f"Integral must be finite, got {i}")
        self._integral = i

    @property
    def ki(self):
        """Get the integral gain coefficient."""
        return self._Ki

    @ki.setter
    def ki(self, value):
        """Set the integral gain coefficient."""
        if not isinstance(value, (int, float)):
            raise ValueError(f"Ki should be a number, got {type(value).__name__}")
        self._Ki = value

    @property
    def derivative(self):
        return self._derivative

    @property
    def external(self):
        return self._external

    @property
    def feedforward(self):
        """Get the current feedforward term value."""
        return self._feedforward

    def set_feedforward(self, ff):
        """Set the feedforward term for thermal coupling compensation.

        The feedforward term is subtracted from the PID output to reduce
        heating demand when neighboring zones are providing thermal coupling.

        Args:
            ff: Feedforward value in % (0-100). Positive values reduce output.

        Raises:
            TypeError: If ff is not numeric.
            ValueError: If ff is NaN, Inf, or negative.
        """
        if not isinstance(ff, (int, float)):
            raise TypeError(f"Feedforward must be numeric, got {type(ff).__name__!r}")
        fval = float(ff)
        if not math.isfinite(fval):
            raise ValueError(f"Feedforward must be finite, got {fval}")
        if fval < 0:
            raise ValueError(f"Feedforward must be >= 0, got {fval}")
        self._feedforward = fval

    @property
    def dt(self):
        return self._dt

    @property
    def integral_decay_multiplier(self):
        """Get the integral decay multiplier for overhang situations."""
        return self._integral_decay_multiplier

    @integral_decay_multiplier.setter
    def integral_decay_multiplier(self, value):
        """Set the integral decay multiplier (minimum 1.0)."""
        self._integral_decay_multiplier = max(1.0, value)

    @property
    def has_transfer_state(self):
        """Check if bumpless transfer state is available."""
        return self._last_output_before_off is not None

    @property
    def was_clamped(self):
        """Check if output was clamped during current cycle.

        This flag is sticky - once set True, it remains True until
        reset_clamp_state() is called (typically at cycle start).
        """
        return self._was_clamped

    @property
    def clamp_reason(self):
        """Get the reason for clamping ('tolerance' or 'safety_net').

        Returns None if not clamped. If multiple clamps occur,
        this reflects the most recent reason.
        """
        return self._clamp_reason

    def reset_clamp_state(self):
        """Reset clamping state for a new cycle.

        Call this at cycle start to ensure fresh clamping detection
        for each heating/cooling cycle.
        """
        self._was_clamped = False
        self._clamp_reason = None

    def set_transport_delay(self, minutes: float):
        """Set transport delay (dead time) for manifold systems.

        When transport delay is set to a positive value, the dead time period starts
        from the last known input_time, and integral accumulation is reduced to 25%
        of normal rate during this period. This models the delay between boiler
        heating and heat reaching the zone.

        Args:
            minutes: Transport delay in minutes. Set to 0 or None to disable dead time.
        """
        if minutes is None or minutes == 0:
            self._transport_delay = None
            self._dead_time_start = None
        else:
            self._transport_delay = minutes
            # Start dead time from the last known input time
            # If no input_time yet, will be set on first calc()
            if self._input_time is not None:
                self._dead_time_start = self._input_time
            else:
                # Sentinel value - will be set on first calc()
                self._dead_time_start = -1.0

    def reset_dead_time(self):
        """Clear dead time state.

        Called when heater turns off to reset dead time tracking.
        Integral accumulation returns to normal rate after this call.
        """
        self._transport_delay = None
        self._dead_time_start = None

    def decay_integral(self, factor: float) -> None:
        """Decay integral term by factor (0-1). Used during humidity pause.

        Args:
            factor: Decay factor between 0 and 1. The integral is multiplied
                   by this factor. 0.0 clears integral, 1.0 preserves it.
                   Values outside [0, 1] are clamped silently; NaN raises ValueError.

        Raises:
            ValueError: If factor is NaN.
        """
        if math.isnan(factor):
            raise ValueError("Decay factor must not be NaN")
        # Clamp to [0, 1]: negative would flip sign, >1 would amplify
        self._integral *= max(0.0, min(1.0, factor))
        # Re-clamp to output bounds (H10): decay may push integral outside bounds
        # when external/feedforward terms reduce available headroom.
        self.clamp_integral(self._external, self._feedforward)

    def clamp_integral(self, external: float = 0.0, feedforward: float = 0.0) -> None:
        """Clamp integral to valid bounds given current out_min/out_max and offsets.

        Call after restoring integral from state to prevent violations when
        out_max/Ke/F changed across restart.

        Args:
            external: Current external (Ke) term value.
            feedforward: Current feedforward (F) term value.
        """
        # F is subtracted from the output, so it adds headroom at the top
        i_max = self._out_max - external + feedforward
        i_min = self._out_min - external - feedforward
        self._integral = max(min(self._integral, i_max), i_min)

    def scale_integral(self, factor: float) -> None:
        """Scale the integral term by a factor.

        Used when adjusting Ki to prevent output spikes.
        When Ki increases, scale integral down: integral *= old_ki / new_ki

        Raises:
            ValueError: If factor is not finite or <= 0.
        """
        if not math.isfinite(factor):
            raise ValueError(f"Scale factor must be finite, got {factor}")
        if factor <= 0:
            raise ValueError(f"Scale factor must be > 0, got {factor}")
        self._integral *= factor
        # Re-clamp to output bounds (H10): scaling may push integral outside bounds.
        self.clamp_integral(self._external, self._feedforward)

    def prepare_bumpless_transfer(self):
        """Prepare for bumpless transfer by setting integral to maintain continuity.

        This method calculates the integral term needed to maintain the same output
        as before the mode was switched to OFF, preventing sudden output jumps when
        switching back to AUTO mode.

        Should be called on first calc() after OFF→AUTO transition, and only if:
        - Setpoint hasn't changed significantly (< 2°C)
        - Error is not too large (< 2°C)
        """
        if not self.has_transfer_state:
            return

        # Skip transfer if setpoint changed significantly or error is large
        if abs(self._set_point - self._last_set_point) > BUMPLESS_TRANSFER_THRESHOLD:
            _LOGGER.debug(
                "Bumpless transfer skipped: setpoint changed by %.2f°C", abs(self._set_point - self._last_set_point)
            )
            self._last_output_before_off = None
            return

        if abs(self._error) > BUMPLESS_TRANSFER_THRESHOLD:
            _LOGGER.debug("Bumpless transfer skipped: error too large (%.2f°C)", abs(self._error))
            self._last_output_before_off = None
            return

        # Calculate required integral to match last output
        # Output = P + I + D + E - F, so I = Output - P - E + F (D=0 on first calc after OFF)
        required_integral = self._last_output_before_off - self._proportional - self._external + self._feedforward

        # Clamp to valid range accounting for external and feedforward terms
        required_integral = max(
            min(required_integral, self._out_max - self._external + self._feedforward),
            self._out_min - self._external - self._feedforward,
        )

        self._integral = required_integral
        _LOGGER.debug(
            "Bumpless transfer: set integral to %.2f%% to maintain output %.2f%%",
            self._integral,
            self._last_output_before_off,
        )

        # Clear the transfer state after use
        self._last_output_before_off = None

    def set_pid_param(self, kp=None, ki=None, kd=None, ke=None):
        """Set PID parameters.

        Raises:
            TypeError: If any provided gain is not numeric.
            ValueError: If any provided gain is NaN, Inf, or negative.
        """

        def _validate_gain(name: str, value: object) -> float:
            if not isinstance(value, (int, float)):
                raise TypeError(f"PID gain '{name}' must be numeric, got {type(value).__name__!r}")
            fval = float(value)
            if not math.isfinite(fval):
                raise ValueError(f"PID gain '{name}' must be finite, got {fval}")
            if fval < 0:
                raise ValueError(f"PID gain '{name}' must be >= 0, got {fval}")
            return fval

        if kp is not None:
            self._Kp = _validate_gain("kp", kp)
        if ki is not None:
            self._Ki = _validate_gain("ki", ki)
        if kd is not None:
            self._Kd = _validate_gain("kd", kd)
        if ke is not None:
            self._Ke = _validate_gain("ke", ke)

    def clear_samples(self):
        """Clear the samples values and timestamp to restart PID from clean state after
        a switch off of the thermostat"""
        self._input = None
        self._input_time = None
        self._last_input = None
        self._last_input_time = None
        self._derivative_filtered = 0.0
        self._drain_gate.reset()

    def set_auto_apply_count(self, count):
        """Set the auto-apply count for tracking PID adjustments.

        Args:
            count: Number of auto-applies that have been performed.
        """
        self._auto_apply_count = count

    def should_apply_decay(self):
        """Check if integral decay safety net should be activated.

        The safety net applies exponential decay when:
        1. System is untuned (auto_apply_count == 0)
        2. Integral is excessive (above heating-type threshold)
        3. Temperature is within tolerance zone (approaching setpoint)

        After first auto-apply, safety net is disabled to prevent interference
        with learned PID parameters.

        Returns:
            True if decay should be applied, False otherwise.
        """
        # Safety net disabled after first auto-apply
        if self._auto_apply_count > 0:
            return False

        # Get threshold for this heating type
        threshold = INTEGRAL_DECAY_THRESHOLDS.get(self._heating_type, 50.0)

        # Check if integral is excessive
        if abs(self._integral) <= threshold:
            return False

        # Check if temperature is within tolerance zone
        # For heating (positive integral), check cold_tolerance
        # For cooling (negative integral), check hot_tolerance
        if self._integral > 0:
            # Heating: error < cold_tolerance means approaching setpoint from below
            if abs(self._error) >= self._cold_tolerance:
                return False
        else:
            # Cooling: error > -hot_tolerance means approaching setpoint from above
            if abs(self._error) >= self._hot_tolerance:
                return False

        return True

    def _accumulate_integral(self, dt_hours: float, decay_multiplier: float) -> None:
        """Accumulate integral term, reducing rate during transport delay dead time.

        During transport delay, integral accumulates at DEAD_TIME_INTEGRAL_RATE (25%)
        of normal. If an interval spans the dead time boundary, it is split proportionally.
        """
        base = self._Ki * self._error * decay_multiplier

        if not self._transport_delay or self._transport_delay <= 0:
            self._integral += base * dt_hours
            return

        # Capture start time on first calc() after set_transport_delay()
        if self._dead_time_start == -1.0:
            self._dead_time_start = self._input_time

        if self._dead_time_start is None or self._dead_time_start < 0:
            self._integral += base * dt_hours
            return

        elapsed_seconds = self._input_time - self._dead_time_start
        transport_delay_seconds = self._transport_delay * 60.0

        if elapsed_seconds < transport_delay_seconds:
            # Entirely within dead time
            self._integral += base * dt_hours * DEAD_TIME_INTEGRAL_RATE
        elif elapsed_seconds - self._dt < transport_delay_seconds:
            # Interval spans dead time boundary — split proportionally
            time_in_dead = transport_delay_seconds - (elapsed_seconds - self._dt)
            time_normal = self._dt - time_in_dead
            self._integral += base * (time_in_dead / 3600.0) * DEAD_TIME_INTEGRAL_RATE
            self._integral += base * (time_normal / 3600.0)
        else:
            # Entirely after dead time
            self._integral += base * dt_hours

    def calc(self, input_val, set_point, input_time=None, last_input_time=None, ext_temp=None, wind_speed=None):
        """Adjusts and holds the given setpoint.

        Args:
            input_val (float): The input value.
            set_point (float): The target value.
            input_time (float): The timestamp in seconds of the input value to compute dt
            last_input_time (float): The timestamp in seconds of the previous input value to
            compute dt
            ext_temp (float): The outdoor temperature value.
            wind_speed (float): The wind speed in m/s (optional).

        Returns:
            A value between `out_min` and `out_max`.
        """
        # Validate inputs for NaN and Inf values
        if math.isnan(input_val) or math.isinf(input_val):
            _LOGGER.warning("Invalid input_val received: %s. Returning cached output.", input_val)
            return self._output, False
        if math.isnan(set_point) or math.isinf(set_point):
            _LOGGER.warning("Invalid set_point received: %s. Returning cached output.", set_point)
            return self._output, False
        if ext_temp is not None and (math.isnan(ext_temp) or math.isinf(ext_temp)):
            _LOGGER.warning("Invalid ext_temp received: %s. Returning cached output.", ext_temp)
            return self._output, False

        if (
            self._sampling_period != 0
            and self._last_input_time is not None
            and monotonic() - self._last_input_time < self._sampling_period
        ):
            return self._output, False  # If last sample is too young, keep last output value

        self._last_input = self._input
        if self._sampling_period == 0:
            self._last_input_time = last_input_time
        else:
            self._last_input_time = self._input_time
        self._last_output = self._output

        # Refresh with actual values
        self._input = input_val
        if self._sampling_period == 0:
            if input_time is None:
                _LOGGER.warning(
                    "PID controller in event-driven mode (sampling_period=0) but no "
                    "input_time provided. Using current time as fallback."
                )
                self._input_time = monotonic()
            else:
                self._input_time = input_time
        else:
            self._input_time = monotonic()
        self._last_set_point = self._set_point
        self._set_point = set_point

        if self.mode == "OFF":  # If PID is off, simply switch between min and max output
            if input_val <= set_point - self._cold_tolerance:
                self._output = self._out_max
                _LOGGER.debug("PID is off and input lower than set point: heater ON")
                return self._output, True
            elif input_val >= set_point + self._hot_tolerance:
                self._output = self._out_min
                _LOGGER.debug("PID is off and input higher than set point: heater OFF")
                return self._output, True
            else:
                return self._output, False

        # Compute all the working error variables
        self._error = set_point - input_val
        if self._last_input is not None:
            self._input_diff = self._input - self._last_input
        else:
            self._input_diff = 0
        if self._last_input_time is not None:
            self._dt = self._input_time - self._last_input_time
        else:
            self._dt = 0

        # No setpoint compare on the first calc: _last_set_point is still its initial value there.
        setpoint_changed = self._last_input is not None and set_point != self._last_set_point
        self._drain_gate.update(self._error, setpoint_changed, self._cold_tolerance, self._input_time)

        # Use outdoor temperature directly for external compensation
        # (EMA filtering is handled by the coordinator at house level)
        if ext_temp is not None:
            self._dext = set_point - ext_temp
        else:
            self._dext = 0

        # Update wind speed (treat None as 0)
        if wind_speed is not None:
            self._wind_speed = wind_speed
        else:
            self._wind_speed = 0.0

        # Compensate losses due to external temperature and wind
        # Formula: external = Ke * dext + Ke_wind * wind_speed * dext
        # Wind increases heat loss proportionally to temperature difference
        # Above setpoint the compensation fades out linearly over cold_tolerance, reaching 0
        # where the output clamp takes over. A hard cut at the setpoint makes the output jump.
        self._external = self._Ke * self._dext + self._Ke_wind * self._wind_speed * self._dext
        if self._error < 0:
            fade = 1.0 + self._error / self._cold_tolerance if self._cold_tolerance > 0 else 0.0
            self._external *= max(0.0, fade)

        # Calculate proportional term using P-on-M (proportional-on-measurement)
        # P-on-M: proportional term based on negative derivative of measurement
        # This eliminates output spikes when setpoint changes
        if self._last_input is not None and self._dt != 0:
            self._proportional = -self._Kp * self._input_diff
        else:
            self._proportional = 0.0

        # Apply bumpless transfer if transitioning from OFF to AUTO
        # This must be done after P and E terms are calculated but before integral updates
        if self.has_transfer_state:
            self.prepare_bumpless_transfer()

        # Apply timing threshold to prevent derivative spikes from rapid non-sensor calls
        # Only update integral and derivative if dt >= MIN_DT_FOR_DERIVATIVE
        if self._dt >= MIN_DT_FOR_DERIVATIVE:
            # Back-calculation anti-windup: prevent windup when saturated AND error drives further saturation
            # Allow wind-down when error opposes saturation (e.g., saturated high but error negative)
            # P-on-M: integrate continuously, no reset on setpoint change
            # Directional saturation check: only block integration when saturated AND error drives further saturation
            saturated_high = self._last_output >= self._out_max and self._error > 0
            saturated_low = self._last_output <= self._out_min and self._error < 0
            if not (saturated_high or saturated_low):
                # Convert dt from seconds to hours for dimensional correctness
                # Ki has units of %/(°C·hour), so dt must be in hours
                dt_hours = self._dt / 3600.0

                # Asymmetric integral decay: apply multiplier when error opposes integral sign
                # This accelerates integral wind-down during thermal overhang (e.g., floor heating
                # where temperature overshoots setpoint due to thermal mass)
                # Overhang conditions:
                # - Positive integral (was heating) + negative error (temp above setpoint)
                # - Negative integral (was cooling) + positive error (temp below setpoint)
                is_overhang = (self._integral > 0 and self._error < 0) or (self._integral < 0 and self._error > 0)
                fast_drain = is_overhang and (self._integral < 0 or self._out_max <= 0 or self._drain_gate.armed)
                decay_multiplier = self._integral_decay_multiplier if fast_drain else 1.0

                # Progressive tolerance-based integral decay (safety net for untuned systems)
                # When should_apply_decay() returns True (untuned + excessive integral + within tolerance),
                # apply progressive decay that ramps from 1.0 at tolerance edge to full decay_multiplier at setpoint
                if fast_drain and self.should_apply_decay():
                    # Track safety net activation for learning feedback
                    self._was_clamped = True
                    self._clamp_reason = "safety_net"

                    # Calculate progress through tolerance zone (0 at edge, 1 at setpoint)
                    # For heating (positive integral), use cold_tolerance
                    # For cooling (negative integral), use hot_tolerance
                    tolerance = self._cold_tolerance if self._integral > 0 else self._hot_tolerance
                    error_abs = abs(self._error)

                    # progress = (tolerance - error) / tolerance
                    # At tolerance edge: error = tolerance, progress = 0
                    # At setpoint: error = 0, progress = 1
                    progress = (tolerance - error_abs) / tolerance
                    progress = max(0.0, min(1.0, progress))  # Clamp to [0, 1]

                    # Apply heating-type specific decay curve
                    decay_exponent = HEATING_TYPE_CHARACTERISTICS.get(self._heating_type, {}).get("decay_exponent", 1.0)
                    shaped_progress = progress**decay_exponent

                    # Calculate effective decay: ramps from 1.0 to decay_multiplier
                    # effective_decay = 1 + shaped_progress * (decay_multiplier - 1)
                    decay_multiplier = 1.0 + shaped_progress * (self._integral_decay_multiplier - 1.0)

                # Accumulate integral, accounting for transport delay dead time
                self._accumulate_integral(dt_hours, decay_multiplier)

                # Exponential integral decay during overhang
                # Provides aggressive decay that naturally slows as integral approaches zero
                if fast_drain and self._integral_exp_decay_tau:
                    self._integral *= math.exp(-dt_hours / self._integral_exp_decay_tau)

            # Integral clamping accounts for external and feedforward terms to ensure total output respects bounds
            # Formula: I_max = out_max - E + F, I_min = out_min - E - F
            # F is subtracted from the output, so the upper bound adds it back: I + E - F can still reach out_max.
            # The lower bound keeps -F so an active feedforward never pushes the integral up.
            # Note: Clamping always runs (not just when accumulating) to handle feedforward changes
            self._integral = max(
                min(self._integral, self._out_max - self._external + self._feedforward),
                self._out_min - self._external - self._feedforward,
            )

            # Calculate derivative
            # Convert dt to hours for dimensional correctness
            # Kd has units of %/(°C/hour), so dt must be in hours
            dt_hours = self._dt / 3600.0
            raw_derivative = -(self._Kd * self._input_diff) / dt_hours

            # Apply EMA filter to reduce sensor noise amplification
            # Formula: filtered = alpha * raw + (1 - alpha) * prev_filtered
            # alpha = 1.0 disables filter (no filtering)
            # alpha = 0.0 gives maximum filtering (derivative becomes constant)
            self._derivative_filtered = (
                self._derivative_filter_alpha * raw_derivative
                + (1.0 - self._derivative_filter_alpha) * self._derivative_filtered
            )
            self._derivative = self._derivative_filtered

        elif self._dt > 0:
            # dt is positive but below threshold - freeze I and D at last values
            # Prevents derivative spikes from rapid non-sensor calls (external, contact, periodic loop)
            # Integral and derivative remain unchanged from previous calculation
            _LOGGER.debug(
                "PID: dt=%.3fs < %.1fs threshold, freeze I=%.2f D=%.2f (rapid non-sensor call)",
                self._dt,
                MIN_DT_FOR_DERIVATIVE,
                self._integral,
                self._derivative_filtered,
            )
        else:
            # First call (dt=0) - initialize D to zero, preserve restored I
            # Note: Don't reset integral - it may have been restored from previous session
            self._derivative = 0.0
            self._derivative_filtered = 0.0

        # Compute PID Output
        # Formula: output = P + I + D + E - F
        # Feedforward (F) is subtracted to reduce output when thermal coupling provides heat
        output = self._proportional + self._integral + self._derivative + self._external - self._feedforward

        # Clamp output to 0 when beyond tolerance threshold
        # Heating: temp beyond cold_tolerance above setpoint (error < -cold_tolerance) → no heating
        # Cooling: temp beyond hot_tolerance below setpoint (error > hot_tolerance) → no cooling
        # This allows gentle coasting through the tolerance band without abrupt cutoff
        if self._error < -self._cold_tolerance:  # Beyond tolerance above setpoint - no heating needed
            if output > 0:  # Only track if clamp actually affects output
                self._was_clamped = True
                self._clamp_reason = "tolerance"
            output = min(output, 0)
        elif self._error > self._hot_tolerance:  # Beyond tolerance below setpoint - no cooling needed
            if output < 0:  # Only track if clamp actually affects output
                self._was_clamped = True
                self._clamp_reason = "tolerance"
            output = max(output, 0)

        self._output = max(min(output, self._out_max), self._out_min)
        return self._output, True
