"""Constants for Adaptive Climate"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import sys

DOMAIN = "adaptive_climate"

# Event names
EVENT_HEATER_CONTROL_FAILED = f"{DOMAIN}_heater_control_failed"


# StrEnum compatibility for Python < 3.11
if sys.version_info >= (3, 11):
    from enum import StrEnum
else:

    class StrEnum(str, Enum):
        """Drop-in replacement for StrEnum on Python < 3.11."""

        def __new__(cls, value):
            if not isinstance(value, str):
                raise TypeError(f"{value!r} is not a string")
            return str.__new__(cls, value)

        def __str__(self):
            return self.value

        def _generate_next_value_(name, start, count, last_values):
            return name.lower()


class HeatingType(StrEnum):
    """Heating system types."""

    FLOOR_HYDRONIC = "floor_hydronic"
    RADIATOR = "radiator"
    CONVECTOR = "convector"
    FORCED_AIR = "forced_air"


class ZoneTiming(StrEnum):
    INDEPENDENT = "independent"
    SEQUENTIAL = "sequential"
    SIMULTANEOUS = "simultaneous"


class ThermostatCondition(StrEnum):
    """Thermostat condition types for status tracking."""

    CONTACT_OPEN = "contact_open"
    HUMIDITY_SPIKE = "humidity_spike"
    OPEN_WINDOW = "open_window"
    NIGHT_SETBACK = "night_setback"
    LEARNING_GRACE = "learning_grace"
    AUTO_LEARNING_WINDOW = "auto_learning_window"


class ThermostatState(StrEnum):
    """Operational states for thermostat status."""

    IDLE = "idle"
    HEATING = "heating"
    COOLING = "cooling"
    SETTLING = "settling"


class OverrideType(StrEnum):
    """Override types for status attribute."""

    CONTACT_OPEN = "contact_open"
    HUMIDITY = "humidity"
    OPEN_WINDOW = "open_window"
    PREHEATING = "preheating"
    NIGHT_SETBACK = "night_setback"
    LEARNING_GRACE = "learning_grace"
    COOLING_SUPPLY_CLAMP = "cooling_supply_clamp"
    AUTO_LEARNING_WINDOW = "auto_learning_window"


# Override priority order (highest first)
OVERRIDE_PRIORITY = [
    OverrideType.CONTACT_OPEN,
    OverrideType.HUMIDITY,
    OverrideType.OPEN_WINDOW,
    OverrideType.COOLING_SUPPLY_CLAMP,
    OverrideType.PREHEATING,
    OverrideType.NIGHT_SETBACK,
    OverrideType.AUTO_LEARNING_WINDOW,
    OverrideType.LEARNING_GRACE,
]


class PIDChangeActor(StrEnum):
    """Actor that initiated a PID gain change."""

    USER = "user"  # Manual action (service call, UI, reset button)
    SYSTEM = "system"  # Startup, restore, init
    LEARNING = "learning"  # Adaptive tuning, auto-apply, undershoot boost


class PIDChangeReason(StrEnum):
    """Reason for a PID gain change."""

    PHYSICS_INIT = "physics_init"  # climate_init.py setup
    PHYSICS_RESET = "physics_reset"  # User reset to physics
    ADAPTIVE_APPLY = "adaptive_apply"  # Manual apply
    AUTO_APPLY = "auto_apply"  # Validation manager
    ROLLBACK = "rollback"
    HISTORY_RESTORE = "history_restore"  # User restore from history
    KE_PHYSICS = "ke_physics_enable"
    KE_LEARNING = "ke_learning_apply"
    UNDERSHOOT_BOOST = "undershoot_ki_boost"
    CHRONIC_APPROACH_BOOST = "chronic_approach_ki_boost"
    SERVICE_CALL = "service_call"  # Manual set_pid service
    RESTORE = "restore"
    SETPOINT_BOOST = "setpoint_boost"  # Integral boost/decay from setpoint change
    HUMIDITY_DECAY = "humidity_decay"  # Integral decay during humidity pause
    MODE_SWITCH = "mode_switch"  # Integral reset on HVAC mode switch
    KP_MIGRATION = "kp_migration"  # One-time Kp reset to physics for a state saved without a P term


# Mapping of PID change reasons to their initiating actor
REASON_TO_ACTOR: dict[PIDChangeReason, PIDChangeActor] = {
    PIDChangeReason.PHYSICS_INIT: PIDChangeActor.SYSTEM,
    PIDChangeReason.PHYSICS_RESET: PIDChangeActor.USER,
    PIDChangeReason.ADAPTIVE_APPLY: PIDChangeActor.USER,
    PIDChangeReason.AUTO_APPLY: PIDChangeActor.LEARNING,
    PIDChangeReason.ROLLBACK: PIDChangeActor.USER,
    PIDChangeReason.HISTORY_RESTORE: PIDChangeActor.USER,
    PIDChangeReason.KE_PHYSICS: PIDChangeActor.SYSTEM,
    PIDChangeReason.KE_LEARNING: PIDChangeActor.LEARNING,
    PIDChangeReason.UNDERSHOOT_BOOST: PIDChangeActor.LEARNING,
    PIDChangeReason.CHRONIC_APPROACH_BOOST: PIDChangeActor.LEARNING,
    PIDChangeReason.SERVICE_CALL: PIDChangeActor.USER,
    PIDChangeReason.RESTORE: PIDChangeActor.SYSTEM,
    PIDChangeReason.SETPOINT_BOOST: PIDChangeActor.USER,
    PIDChangeReason.HUMIDITY_DECAY: PIDChangeActor.SYSTEM,
    PIDChangeReason.MODE_SWITCH: PIDChangeActor.USER,
    PIDChangeReason.KP_MIGRATION: PIDChangeActor.SYSTEM,
}

DEFAULT_NAME = "Adaptive Climate"
DEFAULT_OUTPUT_PRECISION = 1
DEFAULT_OUTPUT_MIN = 0
DEFAULT_OUTPUT_MAX = 100
DEFAULT_OUT_CLAMP_LOW = 0
DEFAULT_OUT_CLAMP_HIGH = 100
DEFAULT_PWM = "00:15:00"
DEFAULT_MIN_CYCLE_DURATION = "00:00:00"
DEFAULT_MIN_OFF_CYCLE_DURATION = "00:00:00"
DEFAULT_TOLERANCE = 0.3
DEFAULT_MIN_TEMP = 7.0
DEFAULT_MAX_TEMP = 35.0
DEFAULT_TARGET_TEMP = 20.0
DEFAULT_TARGET_TEMP_STEP = 0.5
DEFAULT_PRECISION = 0.1
DEFAULT_KP = 100
DEFAULT_KI = 0
DEFAULT_KD = 0
DEFAULT_KE = 0
DEFAULT_SAMPLING_PERIOD = "00:00:00"
DEFAULT_CONTROL_INTERVAL = 60  # seconds - used when keep_alive not specified
DEFAULT_SENSOR_STALL = "06:00:00"
DEFAULT_OUTPUT_SAFETY = 5.0
DEFAULT_PRESET_SYNC_MODE = "none"

CONF_HEATER = "heater"
CONF_COOLER = "cooler"
CONF_INVERT_HEATER = "invert_heater"
CONF_SENSOR = "target_sensor"
CONF_OUTDOOR_SENSOR = "outdoor_sensor"
CONF_WIND_SPEED_SENSOR = "wind_speed_sensor"
CONF_MIN_TEMP = "min_temp"
CONF_MAX_TEMP = "max_temp"
CONF_TARGET_TEMP = "target_temp"
CONF_HOT_TOLERANCE = "hot_tolerance"
CONF_COLD_TOLERANCE = "cold_tolerance"
CONF_AC_MODE = "ac_mode"
CONF_FORCE_OFF_STATE = "force_off_state"
CONF_MIN_OPEN_TIME = "min_open_time"
CONF_MIN_CLOSED_TIME = "min_closed_time"
CONF_MIN_OPEN_TIME_PID_OFF = "min_open_time_pid_off"
CONF_MIN_CLOSED_TIME_PID_OFF = "min_closed_time_pid_off"
CONF_CONTROL_INTERVAL = "control_interval"
CONF_SAMPLING_PERIOD = "sampling_period"
CONF_SENSOR_STALL = "sensor_stall"
CONF_OUTPUT_SAFETY = "output_safety"
CONF_INITIAL_HVAC_MODE = "initial_hvac_mode"
CONF_PRESET_SYNC_MODE = "preset_sync_mode"
CONF_AWAY_TEMP = "away_temp"
CONF_ECO_TEMP = "eco_temp"
CONF_BOOST_TEMP = "boost_temp"
CONF_COMFORT_TEMP = "comfort_temp"
CONF_HOME_TEMP = "home_temp"
CONF_SLEEP_TEMP = "sleep_temp"
CONF_ACTIVITY_TEMP = "activity_temp"
CONF_PRECISION = "precision"
CONF_TARGET_TEMP_STEP = "target_temp_step"
CONF_OUTPUT_PRECISION = "output_precision"
CONF_OUTPUT_MIN = "output_min"
CONF_OUTPUT_MAX = "output_max"
CONF_OUT_CLAMP_LOW = "out_clamp_low"
CONF_OUT_CLAMP_HIGH = "out_clamp_high"
CONF_PWM = "pwm"
CONF_BOOST_PID_OFF = "boost_pid_off"
CONF_DEBUG = "debug"
DEFAULT_DEBUG = False
CONF_HEATING_TYPE = "heating_type"
CONF_COOLING_TYPE = "cooling_type"
CONF_DERIVATIVE_FILTER = "derivative_filter_alpha"
CONF_DISTURBANCE_REJECTION_ENABLED = "disturbance_rejection_enabled"
CONF_KE_LEARNING_FIRST = "ke_learning_first"
CONF_AUTO_APPLY_PID = "auto_apply_pid"
CONF_CHRONIC_APPROACH_HISTORIC_SCAN = "chronic_approach_historic_scan"
CONF_AREA = "area"
CONF_THERMAL_GROUPS = "thermal_groups"

# Heating system types (legacy constants for backward compatibility)
HEATING_TYPE_FLOOR_HYDRONIC = HeatingType.FLOOR_HYDRONIC
HEATING_TYPE_RADIATOR = HeatingType.RADIATOR
HEATING_TYPE_CONVECTOR = HeatingType.CONVECTOR
HEATING_TYPE_FORCED_AIR = HeatingType.FORCED_AIR

# Valid heating types
VALID_HEATING_TYPES = [
    HeatingType.FLOOR_HYDRONIC,
    HeatingType.RADIATOR,
    HeatingType.CONVECTOR,
    HeatingType.FORCED_AIR,
]


# PID gains dataclass for type-safe PID parameter storage
@dataclass(frozen=True)
class PIDGains:
    """Immutable PID gain parameters."""

    kp: float
    ki: float
    kd: float
    ke: float = 0.0


# Heating type characteristics lookup table
# Used by adaptive/physics.py for PID initialization
HEATING_TYPE_CHARACTERISTICS = {
    HeatingType.FLOOR_HYDRONIC: {
        "pid_modifier": 0.5,  # Very conservative
        "pwm_period": 900,  # 15 minutes
        "derivative_filter_alpha": 0.05,  # Heavy filtering - high thermal mass reduces noise sensitivity
        "baseline_power_w_m2": 20,  # Baseline power density for process gain scaling (W/m²)
        "reference_supply_temp": 45.0,  # Reference supply temp for PID scaling (°C) - typical floor heating
        "cold_tolerance": 0.5,  # Temperature tolerance below setpoint (°C)
        "hot_tolerance": 0.5,  # Temperature tolerance above setpoint (°C)
        "decay_exponent": 2.0,  # Exponential decay rate for integral during settling
        "max_settling_time": 90,  # Maximum settling time in minutes
        "description": "Floor heating with water - high thermal mass, slow response",
    },
    HeatingType.RADIATOR: {
        "pid_modifier": 0.7,  # Moderately conservative
        "pwm_period": 600,  # 10 minutes
        "derivative_filter_alpha": 0.10,  # Moderate filtering
        "baseline_power_w_m2": 50,  # Baseline power density for process gain scaling (W/m²)
        "reference_supply_temp": 70.0,  # Reference supply temp for PID scaling (°C) - traditional radiator
        "cold_tolerance": 0.3,  # Temperature tolerance below setpoint (°C)
        "hot_tolerance": 0.3,  # Temperature tolerance above setpoint (°C)
        "decay_exponent": 1.0,  # Exponential decay rate for integral during settling
        "max_settling_time": 45,  # Maximum settling time in minutes
        "description": "Traditional radiators - moderate thermal mass",
    },
    HeatingType.CONVECTOR: {
        "pid_modifier": 1.0,  # Standard
        "pwm_period": 300,  # 5 minutes
        "derivative_filter_alpha": 0.15,  # Light filtering - default balance
        "baseline_power_w_m2": 60,  # Baseline power density for process gain scaling (W/m²)
        "reference_supply_temp": 55.0,  # Reference supply temp for PID scaling (°C)
        "cold_tolerance": 0.2,  # Temperature tolerance below setpoint (°C)
        "hot_tolerance": 0.2,  # Temperature tolerance above setpoint (°C)
        "decay_exponent": 1.0,  # Exponential decay rate for integral during settling
        "max_settling_time": 30,  # Maximum settling time in minutes
        "description": "Convection heaters - low thermal mass, faster response",
    },
    HeatingType.FORCED_AIR: {
        "pid_modifier": 1.3,  # Aggressive
        "pwm_period": 180,  # 3 minutes
        "derivative_filter_alpha": 0.25,  # Minimal filtering - fast response needed
        "baseline_power_w_m2": 80,  # Baseline power density for process gain scaling (W/m²)
        "reference_supply_temp": 45.0,  # Reference supply temp for PID scaling (°C) - heat pump typical
        "cold_tolerance": 0.15,  # Temperature tolerance below setpoint (°C)
        "hot_tolerance": 0.15,  # Temperature tolerance above setpoint (°C)
        "decay_exponent": 0.5,  # Exponential decay rate for integral during settling
        "max_settling_time": 15,  # Maximum settling time in minutes
        "description": "Forced air heating - very low thermal mass, fast response",
    },
}

# Cooling system types characteristics lookup table
# Used for PID initialization and control in cooling mode
COOLING_TYPE_CHARACTERISTICS = {
    "forced_air": {
        "pid_modifier": 1.0,
        "pwm_period": 600,  # 10 min
        "min_cycle": 180,  # 3 min compressor protection
        "tau_ratio": 0.3,  # cooling tau = heating_tau * 0.3
    },
    "chilled_water": {
        "pid_modifier": 0.7,
        "pwm_period": 900,  # 15 min
        "min_cycle": 0,  # no compressor
        "tau_ratio": 0.6,
    },
    "mini_split": {
        "pid_modifier": 0.9,
        "pwm_period": 0,  # inverter modulating, no PWM
        "min_cycle": 180,
        "tau_ratio": 0.4,
    },
    "radiator": {
        "pid_modifier": 0.7,
        "pwm_period": 600,  # 10 min
        "min_cycle": 0,  # no compressor (fan coil units)
        "tau_ratio": 0.5,  # moderate cooling speed
    },
    "convector": {
        "pid_modifier": 1.0,
        "pwm_period": 300,  # 5 min
        "min_cycle": 0,  # no compressor
        "tau_ratio": 0.6,  # moderate cooling speed
    },
    "floor_hydronic": {
        "pid_modifier": 0.5,
        "pwm_period": 900,  # 15 min
        "min_cycle": 0,  # no compressor (valve-based)
        "tau_ratio": 0.8,  # slow cooling (high thermal mass)
    },
}

# Adaptive learning PID limits
# These ensure PID values stay within safe operating ranges
PID_LIMITS = {
    "kp_min": 0.2,  # below every physics-init Kp, so a learned step is never clamped upward
    "kp_max": 40.0,
    "ki_min": 0.0,
    "ki_max": 1000.0,  # Increased from 100.0 to 1000.0 in v0.7.0 (100x scaling for hourly units)
    "kd_min": 0.0,
    "kd_max": 3.3,  # v0.7.1: 60x total reduction for I/D balance (was 5.0, reduced from 200.0 in v0.7.0)
    "ke_min": 0.0,
    "ke_max": 2.0,  # Restored from 0.02 to 2.0 in v0.7.1 (100x restoration)
}

CONF_VALVE_ACTUATION_TIME = "valve_actuation_time"

# Valve actuation time defaults by heating type (seconds)
HEATING_TYPE_VALVE_DEFAULTS: dict[HeatingType, int] = {
    HeatingType.FLOOR_HYDRONIC: 120,
    HeatingType.RADIATOR: 90,
    HeatingType.CONVECTOR: 0,
    HeatingType.FORCED_AIR: 30,
}

# Convergence thresholds for adaptive learning
# System is considered "tuned" when ALL metrics are within these bounds
# Default thresholds (used for unknown heating types)
DEFAULT_CONVERGENCE_THRESHOLDS = {
    "overshoot_max": 0.2,  # Maximum acceptable overshoot in °C
    "undershoot_max": 0.2,  # Maximum acceptable undershoot in °C
    "oscillations_max": 1,  # Maximum acceptable oscillations
    "settling_time_max": 60,  # Maximum settling time in minutes
    "rise_time_max": 45,  # Maximum rise time in minutes
    "inter_cycle_drift_max": 0.25,  # Maximum cycle-to-cycle metric drift (°C)
    "settling_mae_max": 0.25,  # Maximum mean absolute error during settling (°C)
}

# Heating-type-specific convergence thresholds
# Slow systems (high thermal mass) get relaxed criteria to avoid false negatives
HEATING_TYPE_CONVERGENCE_THRESHOLDS = {
    HeatingType.FLOOR_HYDRONIC: {
        "overshoot_max": 0.3,  # Relaxed from 0.2°C - high thermal mass makes precise control harder
        "undershoot_max": 0.3,  # Relaxed from 0.2°C - matches overshoot_max
        "oscillations_max": 1,  # Same as default
        "settling_time_max": 120,  # Relaxed from 60 min - slow systems take longer to stabilize
        "rise_time_max": 90,  # Relaxed from 45 min - slower heating rate
        "inter_cycle_drift_max": 0.3,  # Relaxed - high thermal mass increases variability
        "settling_mae_max": 0.3,  # Relaxed - thermal mass makes precise settling harder
    },
    HeatingType.RADIATOR: {
        "overshoot_max": 0.25,  # Slightly relaxed from 0.2°C
        "undershoot_max": 0.25,  # Slightly relaxed from 0.2°C - matches overshoot_max
        "oscillations_max": 1,  # Same as default
        "settling_time_max": 90,  # Relaxed from 60 min - moderate thermal mass
        "rise_time_max": 60,  # Relaxed from 45 min - moderate heating rate
        "inter_cycle_drift_max": 0.25,  # Baseline - moderate thermal mass
        "settling_mae_max": 0.25,  # Baseline - moderate thermal mass
    },
    HeatingType.CONVECTOR: {
        "overshoot_max": 0.2,  # Baseline (same as default)
        "undershoot_max": 0.2,  # Baseline (same as default) - matches overshoot_max
        "oscillations_max": 1,  # Same as default
        "settling_time_max": 60,  # Baseline (same as default)
        "rise_time_max": 45,  # Baseline (same as default)
        "inter_cycle_drift_max": 0.2,  # Baseline - low thermal mass
        "settling_mae_max": 0.2,  # Baseline - low thermal mass
    },
    HeatingType.FORCED_AIR: {
        "overshoot_max": 0.15,  # Tightened from 0.2°C - fast systems should be more precise
        "undershoot_max": 0.15,  # Tightened from 0.2°C - matches overshoot_max
        "oscillations_max": 1,  # Same as default
        "settling_time_max": 45,  # Tightened from 60 min - fast settling expected
        "rise_time_max": 30,  # Tightened from 45 min - rapid heating rate
        "inter_cycle_drift_max": 0.15,  # Tight - very low thermal mass allows precise control
        "settling_mae_max": 0.15,  # Tight - fast response enables precise settling
    },
}

# Legacy alias for backward compatibility
CONVERGENCE_THRESHOLDS = DEFAULT_CONVERGENCE_THRESHOLDS


def get_convergence_thresholds(heating_type: str | None = None) -> dict[str, float]:
    """
    Get convergence thresholds for a specific heating type.

    Returns heating-type-specific thresholds if available, otherwise returns default thresholds.
    Slow systems (high thermal mass) get relaxed criteria to avoid false convergence negatives.

    Args:
        heating_type: One of HEATING_TYPE_* constants, or None for default thresholds

    Returns:
        Dict with convergence threshold values (overshoot_max, undershoot_max, oscillations_max,
        settling_time_max, rise_time_max, inter_cycle_drift_max, settling_mae_max)

    Example:
        >>> thresholds = get_convergence_thresholds(HEATING_TYPE_FLOOR_HYDROMIC)
        >>> thresholds["rise_time_max"]
        90  # Relaxed from 45 min default for slow floor heating
    """
    if heating_type and heating_type in HEATING_TYPE_CONVERGENCE_THRESHOLDS:
        return HEATING_TYPE_CONVERGENCE_THRESHOLDS[heating_type]
    return DEFAULT_CONVERGENCE_THRESHOLDS


# Rule threshold multipliers - scale convergence thresholds for rule activation
# Each rule uses: threshold = convergence_threshold * multiplier
RULE_THRESHOLD_MULTIPLIERS = {
    "moderate_overshoot": 1.0,  # Activate at convergence threshold (0.2°C baseline)
    "high_overshoot": 5.0,  # Activate at 5x convergence threshold (1.0°C baseline)
    "slow_response": 4 / 3,  # Activate at 1.33x rise time max (60 min baseline)
    "slow_settling": 1.5,  # Activate at 1.5x settling time max (90 min baseline)
    "undershoot": 1.5,  # Activate at 1.5x convergence threshold (0.3°C baseline)
    "many_oscillations": 3.0,  # Activate at 3x oscillation max (3 oscillations baseline)
    "some_oscillations": 1.0,  # Activate at convergence threshold (1 oscillation baseline)
}

# Rule threshold floors - minimum absolute thresholds to prevent excessive sensitivity
# Floors override calculated thresholds to account for sensor noise and comfort minimums
RULE_THRESHOLD_FLOORS = {
    "moderate_overshoot": 0.15,  # Minimum 0.15°C (sensor noise + comfort minimum)
    "high_overshoot": 1.0,  # Minimum 1.0°C (significant overshoot)
    "undershoot": 0.2,  # Minimum 0.2°C (sensor noise + comfort minimum)
}


def get_rule_thresholds(heating_type: str | None = None) -> dict[str, float]:
    """
    Get rule activation thresholds for a specific heating type.

    Rule thresholds are coupled to convergence thresholds to maintain consistency:
    each rule threshold is computed by multiplying the corresponding convergence
    threshold by a multiplier from RULE_THRESHOLD_MULTIPLIERS. Floors from
    RULE_THRESHOLD_FLOORS are applied to prevent excessive sensitivity.

    This coupling ensures that slow systems (high thermal mass) get proportionally
    relaxed rule thresholds to match their relaxed convergence criteria.

    The slow_settling threshold is taken directly from HEATING_TYPE_CHARACTERISTICS
    max_settling_time to provide heating-type-specific settling expectations.

    Args:
        heating_type: One of HEATING_TYPE_* constants, or None for default thresholds

    Returns:
        Dict with rule threshold values (moderate_overshoot, high_overshoot,
        slow_response, slow_settling, undershoot, many_oscillations, some_oscillations)

    Example:
        >>> thresholds = get_rule_thresholds(HEATING_TYPE_FLOOR_HYDRONIC)
        >>> thresholds["slow_response"]
        120.0  # 90 min rise_time_max * 1.33 multiplier
        >>> thresholds["slow_settling"]
        90  # max_settling_time from HEATING_TYPE_CHARACTERISTICS
        >>> thresholds["moderate_overshoot"]
        0.3  # 0.3°C overshoot_max * 1.0 multiplier (no floor applied)
    """
    # Get base convergence thresholds for this heating type
    convergence = get_convergence_thresholds(heating_type)

    # Compute rule thresholds by multiplying convergence values by multipliers
    moderate_overshoot = convergence["overshoot_max"] * RULE_THRESHOLD_MULTIPLIERS["moderate_overshoot"]
    high_overshoot = convergence["overshoot_max"] * RULE_THRESHOLD_MULTIPLIERS["high_overshoot"]
    slow_response = convergence["rise_time_max"] * RULE_THRESHOLD_MULTIPLIERS["slow_response"]
    undershoot = convergence["overshoot_max"] * RULE_THRESHOLD_MULTIPLIERS["undershoot"]
    many_oscillations = convergence["oscillations_max"] * RULE_THRESHOLD_MULTIPLIERS["many_oscillations"]
    some_oscillations = convergence["oscillations_max"] * RULE_THRESHOLD_MULTIPLIERS["some_oscillations"]

    # Use max_settling_time from HEATING_TYPE_CHARACTERISTICS directly for slow_settling
    # This provides heating-type-specific settling expectations (e.g., 90 min for floor_hydronic)
    if heating_type and heating_type in HEATING_TYPE_CHARACTERISTICS:
        slow_settling = HEATING_TYPE_CHARACTERISTICS[heating_type]["max_settling_time"]
    else:
        # Default fallback: use convergence threshold with multiplier
        slow_settling = convergence["settling_time_max"] * RULE_THRESHOLD_MULTIPLIERS["slow_settling"]

    # Apply floors to prevent excessive sensitivity
    moderate_overshoot = max(moderate_overshoot, RULE_THRESHOLD_FLOORS["moderate_overshoot"])
    high_overshoot = max(high_overshoot, RULE_THRESHOLD_FLOORS["high_overshoot"])
    undershoot = max(undershoot, RULE_THRESHOLD_FLOORS["undershoot"])

    return {
        "moderate_overshoot": moderate_overshoot,
        "high_overshoot": high_overshoot,
        "slow_response": slow_response,
        "slow_settling": slow_settling,
        "undershoot": undershoot,
        "many_oscillations": many_oscillations,
        "some_oscillations": some_oscillations,
    }


# Rule priority levels for PID adjustment conflict resolution
# Higher priority = takes precedence when rules conflict
RULE_PRIORITY_OSCILLATION = 3  # Safety - prevent oscillation damage
RULE_PRIORITY_OVERSHOOT = 2  # Stability - avoid temperature swings
RULE_PRIORITY_SLOW_RESPONSE = 1  # Performance - improve comfort

# Minimum number of cycles required before adaptive learning can recommend PID changes
# Increased from 3 to 6 in v0.7.0 for robust outlier detection with MAD
MIN_CYCLES_FOR_LEARNING = 6

# Maximum number of cycles to retain in history (FIFO eviction when exceeded)
MAX_CYCLE_HISTORY = 100

# Slow response rule diagnostic thresholds
MIN_OUTDOOR_TEMP_RANGE = 3.0  # Minimum outdoor temp variation needed for correlation analysis (°C)
SLOW_RESPONSE_CORRELATION_THRESHOLD = 0.6  # Correlation threshold for diagnosing Ki vs Kp issues

# Rule hysteresis band for preventing oscillation in PID adjustments (v0.7.0)
RULE_HYSTERESIS_BAND_PCT = 0.20  # 20% hysteresis band between activate/release thresholds

# Minimum interval between PID adjustments in hours (rate limiting)
# Updated from 24h to 8h in v0.7.0 for faster convergence with hybrid gate
MIN_ADJUSTMENT_INTERVAL = 8

# Minimum number of cycles between PID adjustments (hybrid rate limiting gate)
# Works in conjunction with MIN_ADJUSTMENT_INTERVAL - both must be satisfied
MIN_ADJUSTMENT_CYCLES = 3

# Convergence confidence tracking constants
CONVERGENCE_CONFIDENCE_HIGH = 1.0  # Maximum confidence level (fully converged)
CONFIDENCE_DECAY_RATE_DAILY = 0.02  # 2% confidence decay per day
CONFIDENCE_INCREASE_PER_GOOD_CYCLE = 0.1  # 10% confidence increase per good cycle

# Confidence tier thresholds for learning status and night setback gating
# Tier 1: Minimum confidence for "stable" status (basic convergence)
# Tier 2: Minimum confidence for "tuned" status (gates night setback)
# Tier 3: Minimum confidence for "optimized" status (very high confidence)
CONFIDENCE_TIER_1 = 40  # stable - basic convergence achieved
CONFIDENCE_TIER_2 = 70  # tuned - gates night setback functionality
CONFIDENCE_TIER_3 = 95  # optimized - very high confidence

# Heating type confidence scaling factors
# Applied to tier thresholds to account for thermal mass differences
# Slower systems (high thermal mass) need lower thresholds due to longer learning cycles
HEATING_TYPE_CONFIDENCE_SCALE = {
    HeatingType.FLOOR_HYDRONIC: 0.8,  # Lower threshold - slow response, longer learning
    HeatingType.RADIATOR: 0.9,  # Moderate threshold
    HeatingType.CONVECTOR: 1.0,  # Baseline threshold
    HeatingType.FORCED_AIR: 1.1,  # Higher threshold - fast response, quicker learning
}

# Comfort degradation notification thresholds
COMFORT_DEGRADATION_THRESHOLD = 65  # Absolute floor for alert
COMFORT_DROP_THRESHOLD = 15  # Points drop from rolling avg for alert
COMFORT_ALERT_COOLDOWN_HOURS = 24  # Hours between alerts per zone

# Recovery thresholds by heating type and learning status
# Maps (heating_type, is_stable) -> threshold in °C
RECOVERY_THRESHOLD_COLLECTING = {
    HeatingType.FLOOR_HYDRONIC: 0.5,
    HeatingType.RADIATOR: 0.3,
    HeatingType.CONVECTOR: 0.3,
    HeatingType.FORCED_AIR: 0.3,
}

RECOVERY_THRESHOLD_STABLE = {
    HeatingType.FLOOR_HYDRONIC: 0.8,
    HeatingType.RADIATOR: 0.5,
    HeatingType.CONVECTOR: 0.3,
    HeatingType.FORCED_AIR: 0.3,
}

# Maintenance confidence caps by heating type
MAINTENANCE_CONFIDENCE_CAP = {
    HeatingType.FLOOR_HYDRONIC: 0.25,
    HeatingType.RADIATOR: 0.30,
    HeatingType.CONVECTOR: 0.35,
    HeatingType.FORCED_AIR: 0.35,
}

# Heating rate confidence caps by heating type
HEATING_RATE_CONFIDENCE_CAP = {
    HeatingType.FLOOR_HYDRONIC: 0.30,
    HeatingType.RADIATOR: 0.20,
    HeatingType.CONVECTOR: 0.10,
    HeatingType.FORCED_AIR: 0.05,
}

# Settling windows by heating type (minutes from heat delivery end)
SETTLING_WINDOW_MINUTES = {
    HeatingType.FLOOR_HYDRONIC: 60,
    HeatingType.RADIATOR: 30,
    HeatingType.CONVECTOR: 15,
    HeatingType.FORCED_AIR: 10,
}

# Recovery cycle requirements for tier progression
RECOVERY_CYCLES_FOR_TIER1 = {
    HeatingType.FLOOR_HYDRONIC: 12,
    HeatingType.RADIATOR: 8,
    HeatingType.CONVECTOR: 6,
    HeatingType.FORCED_AIR: 6,
}

RECOVERY_CYCLES_FOR_TIER2 = {
    HeatingType.FLOOR_HYDRONIC: 20,
    HeatingType.RADIATOR: 15,
    HeatingType.CONVECTOR: 12,
    HeatingType.FORCED_AIR: 10,
}

# Cycle weighting constants
MAINTENANCE_BASE_WEIGHT = 0.3
RECOVERY_BASE_WEIGHT = 1.0
DELTA_MULTIPLIER_SCALE = 0.5
DELTA_MULTIPLIER_CAP = 2.0
OUTCOME_FACTOR_CLEAN = 1.0
OUTCOME_FACTOR_OVERSHOOT = 0.7
OUTCOME_FACTOR_UNDERSHOOT = 0.5
DUTY_BONUS = 0.15
DUTY_BONUS_THRESHOLD = 0.60
OUTDOOR_BONUS = 0.15
OUTDOOR_BONUS_THRESHOLD = 5.0  # °C
NIGHT_SETBACK_BONUS = 0.2
MAINTENANCE_DIMINISHING_RATE = 0.1

# Auto-learning setback constants
AUTO_LEARNING_SETBACK_DELTA = 0.5  # °C
AUTO_LEARNING_SETBACK_WINDOW_START = 3  # hour (3am)
AUTO_LEARNING_SETBACK_WINDOW_END = 5  # hour (5am)
AUTO_LEARNING_SETBACK_TRIGGER_DAYS = 7
AUTO_LEARNING_SETBACK_COOLDOWN_DAYS = 7

# Settling detection (v0.7.0)
SETTLING_MAD_THRESHOLD = 0.05  # Maximum MAD (°C) for temperature stability detection

# Settling timeout configuration (v0.7.0) - dynamic timeout based on thermal mass
SETTLING_TIMEOUT_MULTIPLIER = 30  # Multiplier for tau to calculate settling timeout
SETTLING_TIMEOUT_MIN = 60  # Minimum settling timeout in minutes
SETTLING_TIMEOUT_MAX = 240  # Maximum settling timeout in minutes (4 hours)

# After the last valve close, a fall this far (°C) below the peak ends the controller's own peak
OVERSHOOT_PEAK_END_FALL = 0.2

# Segment detection noise tolerance
# Temperature fluctuations below this threshold are ignored as sensor noise
SEGMENT_NOISE_TOLERANCE = 0.05  # 0.05C default

# Rate bounds for segment validation (C/hour)
# Rates outside these bounds are rejected as physically impossible
SEGMENT_RATE_MIN = 0.1  # Minimum 0.1 C/hour (extremely slow, but physically possible)
SEGMENT_RATE_MAX = 10.0  # Maximum 10 C/hour (very fast forced air systems)

# System-level configuration
CONF_MAIN_HEATER_SWITCH = "main_heater_switch"
CONF_MAIN_COOLER_SWITCH = "main_cooler_switch"
CONF_SOURCE_STARTUP_DELAY = "source_startup_delay"
CONF_SYNC_MODES = "sync_modes"
CONF_LEARNING_WINDOW_DAYS = "learning_window_days"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_PERSISTENT_NOTIFICATION = "persistent_notification"
CONF_HOUSE_ENERGY_RATING = "house_energy_rating"
CONF_SUPPLY_TEMP_SENSOR = "supply_temp_sensor"
CONF_RETURN_TEMP_SENSOR = "return_temp_sensor"
CONF_FLOW_RATE_SENSOR = "flow_rate_sensor"
CONF_VOLUME_METER_ENTITY = "volume_meter_entity"
CONF_FALLBACK_FLOW_RATE = "fallback_flow_rate"
CONF_ENERGY_METER_ENTITY = "energy_meter_entity"
CONF_ENERGY_COST_ENTITY = "energy_cost_entity"
CONF_SUPPLY_TEMPERATURE = "supply_temperature"

# Supply temperature validation bounds
SUPPLY_TEMP_MIN = 25.0
SUPPLY_TEMP_MAX = 80.0

# Per-zone configuration
CONF_AREA_M2 = "area_m2"
CONF_CEILING_HEIGHT = "ceiling_height"
CONF_WINDOW_AREA_M2 = "window_area_m2"
CONF_WINDOW_ORIENTATION = "window_orientation"
CONF_WINDOW_RATING = "window_rating"
CONF_DEMAND_SWITCH = "demand_switch"

CONF_MIN_LEARNING_EVENTS = "min_learning_events"
CONF_MIN_CYCLE_TIME_WARNING = "min_cycle_time_warning"
CONF_MIN_CYCLE_TIME_CRITICAL = "min_cycle_time_critical"
CONF_MAX_POWER_M2 = "max_power_m2"
CONF_MAX_POWER_W = "max_power_w"  # Total heater power in watts (for process gain scaling)

# Actuator wear tracking configuration
CONF_HEATER_RATED_CYCLES = "heater_rated_cycles"  # Expected lifetime cycles for heater actuator
CONF_COOLER_RATED_CYCLES = "cooler_rated_cycles"  # Expected lifetime cycles for cooler actuator

# Default rated cycles by actuator type
DEFAULT_RATED_CYCLES = {
    "contactor": 100000,  # Mechanical contactors (typical HVAC relay)
    "valve": 50000,  # Motorized valves (higher wear due to mechanical movement)
    "switch": 100000,  # Solid-state relays and electronic switches
}

# Actuator maintenance thresholds (percentage of rated cycles)
ACTUATOR_MAINTENANCE_SOON_PCT = 80  # Warning threshold - maintenance soon
ACTUATOR_MAINTENANCE_DUE_PCT = 90  # Critical threshold - maintenance due

# Contact sensor configuration
CONF_CONTACT_SENSORS = "contact_sensors"
CONF_CONTACT_ACTION = "contact_action"
CONF_CONTACT_DELAY = "contact_delay"
CONF_CONTACT_LEARNING_GRACE = "contact_learning_grace"

# Humidity detection configuration
CONF_HUMIDITY_SENSOR = "humidity_sensor"
CONF_HUMIDITY_SPIKE_THRESHOLD = "humidity_spike_threshold"
CONF_HUMIDITY_ABSOLUTE_MAX = "humidity_absolute_max"
CONF_HUMIDITY_DETECTION_WINDOW = "humidity_detection_window"
CONF_HUMIDITY_STABILIZATION_DELAY = "humidity_stabilization_delay"
CONF_HUMIDITY_EXIT_THRESHOLD = "humidity_exit_threshold"
CONF_HUMIDITY_EXIT_DROP = "humidity_exit_drop"

# Night setback configuration
CONF_NIGHT_SETBACK = "night_setback"
CONF_NIGHT_SETBACK_ENABLED = "enabled"
CONF_NIGHT_SETBACK_DELTA = "delta"
CONF_NIGHT_SETBACK_START = "start"
CONF_NIGHT_SETBACK_END = "end"
CONF_NIGHT_SETBACK_RECOVERY_DEADLINE = "recovery_deadline"
CONF_MIN_EFFECTIVE_ELEVATION = "min_effective_elevation"
DEFAULT_MIN_EFFECTIVE_ELEVATION = 10.0

# Preheat configuration
CONF_PREHEAT_ENABLED = "preheat_enabled"
CONF_MAX_PREHEAT_HOURS = "max_preheat_hours"

# Preheat configuration by heating type
HEATING_TYPE_PREHEAT_CONFIG = {
    "floor_hydronic": {"max_hours": 8.0, "cold_soak_margin": 1.5, "fallback_rate": 0.5},
    "radiator": {"max_hours": 4.0, "cold_soak_margin": 1.3, "fallback_rate": 1.2},
    "convector": {"max_hours": 2.0, "cold_soak_margin": 1.2, "fallback_rate": 2.0},
    "forced_air": {"max_hours": 1.5, "cold_soak_margin": 1.1, "fallback_rate": 4.0},
}

# Contact action types
CONTACT_ACTION_PAUSE = "pause"
CONTACT_ACTION_FROST = "frost_protection"
CONTACT_ACTION_CLAMP = "clamp"
CONTACT_ACTION_NONE = "none"

CONTACT_CLAMP_DELTA = 2.0  # °C offset for clamp action

VALID_CONTACT_ACTIONS = [
    CONTACT_ACTION_PAUSE,
    CONTACT_ACTION_FROST,
    CONTACT_ACTION_CLAMP,
    CONTACT_ACTION_NONE,
]

# Window orientations
WINDOW_ORIENTATION_NORTH = "north"
WINDOW_ORIENTATION_NORTHEAST = "northeast"
WINDOW_ORIENTATION_EAST = "east"
WINDOW_ORIENTATION_SOUTHEAST = "southeast"
WINDOW_ORIENTATION_SOUTH = "south"
WINDOW_ORIENTATION_SOUTHWEST = "southwest"
WINDOW_ORIENTATION_WEST = "west"
WINDOW_ORIENTATION_NORTHWEST = "northwest"
WINDOW_ORIENTATION_ROOF = "roof"

VALID_WINDOW_ORIENTATIONS = [
    WINDOW_ORIENTATION_NORTH,
    WINDOW_ORIENTATION_NORTHEAST,
    WINDOW_ORIENTATION_EAST,
    WINDOW_ORIENTATION_SOUTHEAST,
    WINDOW_ORIENTATION_SOUTH,
    WINDOW_ORIENTATION_SOUTHWEST,
    WINDOW_ORIENTATION_WEST,
    WINDOW_ORIENTATION_NORTHWEST,
    WINDOW_ORIENTATION_ROOF,
]

# Energy ratings
VALID_ENERGY_RATINGS = ["A++++", "A+++", "A++", "A+", "A", "B", "C", "D", "E", "F", "G"]

# Default values for new configuration options
DEFAULT_SOURCE_STARTUP_DELAY = 30
DEFAULT_CONTACT_DELAY = 120
DEFAULT_CONTACT_LEARNING_GRACE = 300
DEFAULT_LEARNING_WINDOW_DAYS = 7

# Humidity detection defaults
DEFAULT_HUMIDITY_SPIKE_THRESHOLD = 15  # % rise to trigger
DEFAULT_HUMIDITY_ABSOLUTE_MAX = 80  # % absolute cap
DEFAULT_HUMIDITY_DETECTION_WINDOW = 300  # seconds
DEFAULT_HUMIDITY_STABILIZATION_DELAY = 300  # seconds
DEFAULT_HUMIDITY_MAX_PAUSE = 3600  # 60 min max pause
DEFAULT_HUMIDITY_EXIT_THRESHOLD = 70  # % to start exit
DEFAULT_HUMIDITY_EXIT_DROP = 5  # % drop from peak to exit
DEFAULT_MIN_LEARNING_EVENTS = 3
DEFAULT_MIN_CYCLE_TIME_WARNING = 15
DEFAULT_MIN_CYCLE_TIME_CRITICAL = 10
DEFAULT_MAX_POWER_M2 = 20
DEFAULT_CEILING_HEIGHT = 2.5
DEFAULT_WINDOW_RATING = "hr++"
DEFAULT_FALLBACK_FLOW_RATE = 0.5
DEFAULT_NIGHT_SETBACK_DELTA = 2.0
DEFAULT_VACATION_TARGET_TEMP = 12.0
DEFAULT_FROST_PROTECTION_TEMP = 5.0
DEFAULT_SYNC_MODES = True
DEFAULT_DEMAND_THRESHOLD = 5.0  # PID output % threshold for zone demand
DEFAULT_PERSISTENT_NOTIFICATION = True

# Ke Learning constants
# Minimum consecutive converged cycles before Ke learning activates
MIN_CONVERGENCE_CYCLES_FOR_KE = 3
# Minimum observations required for Ke correlation calculation
KE_MIN_OBSERVATIONS = 5
# Minimum outdoor temperature range (Celsius) for meaningful correlation
KE_MIN_TEMP_RANGE = 5.0
# Minimum hours between Ke adjustments (rate limiting)
KE_ADJUSTMENT_INTERVAL = 48
# Step size for Ke adjustments (restored from 0.001 to 0.1 in v0.7.1 - 100x restoration)
KE_ADJUSTMENT_STEP = 0.1
# Minimum absolute correlation to consider Ke adjustment
KE_CORRELATION_THRESHOLD = 0.3
# Maximum observations to retain (FIFO eviction)
KE_MAX_OBSERVATIONS = 100
# Duration in minutes at target temperature to consider steady state
KE_STEADY_STATE_DURATION = 15

# Integral decay multiplier by heating type
# Applied during overhang (temp above setpoint but integral still positive)
# Slower systems need faster integral decay to prevent prolonged overshoot
DEFAULT_INTEGRAL_DECAY = 1.5

HEATING_TYPE_INTEGRAL_DECAY = {
    HeatingType.FLOOR_HYDRONIC: 3.0,  # High decay - very slow thermal response
    HeatingType.RADIATOR: 2.0,  # Moderate decay
    HeatingType.CONVECTOR: 1.5,  # Standard decay
    HeatingType.FORCED_AIR: 1.2,  # Low decay - fast response can self-correct
}

# Integral decay safety net thresholds (% of integral value)
# When settling time exceeds max_settling_time AND integral exceeds this threshold,
# activate exponential decay to prevent prolonged overshoot.
# Slower systems get lower thresholds to activate safety net earlier.
INTEGRAL_DECAY_THRESHOLDS = {
    HeatingType.FLOOR_HYDRONIC: 30.0,  # Low threshold - high thermal mass needs early intervention
    HeatingType.RADIATOR: 40.0,  # Moderate threshold
    HeatingType.CONVECTOR: 50.0,  # Standard threshold
    HeatingType.FORCED_AIR: 60.0,  # High threshold - fast response can handle larger integral
}

# Clamped cycle overshoot multipliers by heating type
# When a cycle is clamped (output limited by tolerance or safety net), the observed
# overshoot underestimates what would have occurred without clamping. These multipliers
# amplify the overshoot to better reflect actual thermal behavior for learning.
# Slower systems (high thermal mass) get higher multipliers since clamping hides more
# of the true overshoot due to delayed thermal response.
CLAMPED_OVERSHOOT_MULTIPLIER = {
    HeatingType.FLOOR_HYDRONIC: 1.5,  # High multiplier - thermal mass delays overshoot expression
    HeatingType.RADIATOR: 1.35,  # Moderate-high multiplier
    HeatingType.CONVECTOR: 1.2,  # Moderate multiplier
    HeatingType.FORCED_AIR: 1.1,  # Low multiplier - fast response shows true overshoot quickly
}

# Default clamped overshoot multiplier for unknown heating types
DEFAULT_CLAMPED_OVERSHOOT_MULTIPLIER = 1.25

# Exponential decay tau (hours) for integral during overhang
# Half-life = 0.693 * tau, derived from min_cycle_duration / 2
DEFAULT_EXP_DECAY_TAU = 0.12

HEATING_TYPE_EXP_DECAY_TAU = {
    HeatingType.FLOOR_HYDRONIC: 0.18,  # 7.5 min half-life (15 min cycle / 2)
    HeatingType.RADIATOR: 0.12,  # 5 min half-life (10 min cycle / 2)
    HeatingType.CONVECTOR: 0.06,  # 2.5 min half-life (5 min cycle / 2)
    HeatingType.FORCED_AIR: 0.036,  # 1.5 min half-life (3 min cycle / 2)
}

# Fast drain of a positive integral above setpoint (decay multiplier + exp decay) only runs while armed.
# Armed by a setpoint increase or a sag deeper than this many cold_tolerances below setpoint.
INTEGRAL_DRAIN_ARM_SAG_TOLERANCES = 2.0
# Disarmed once the room has been above setpoint and is back this far (°C) below it.
# Not 0.1: sensors report in 0.1 steps and float error puts a 0.1 edge on the wrong side.
INTEGRAL_DRAIN_DISARM_BELOW = 0.15
# Disarmed when still armed this long (s) after the room first came within INTEGRAL_DRAIN_DISARM_BELOW of setpoint.
# A floor's overshoot crossing can come hours after arrival, so the hold has to outlast it.
INTEGRAL_DRAIN_ARRIVAL_HOLD = 10800
# The hold restarts only when the room falls back this far (°C) below setpoint: two sensor steps,
# so a one-step flicker while hovering just below setpoint does not keep the drain armed.
INTEGRAL_DRAIN_ARRIVAL_RESTART_BELOW = 0.25

# Undershoot detection thresholds by heating type
# Unified configuration for both real-time mode (debt accumulation) and cycle mode (approach failure)
# Slower systems (high thermal mass) get longer time thresholds and higher debt thresholds
UNDERSHOOT_THRESHOLDS: dict[HeatingType, dict[str, float]] = {
    HeatingType.FLOOR_HYDRONIC: {
        # Real-time mode
        "time_threshold_hours": 4.0,  # Hours below setpoint before triggering
        "debt_threshold": 2.0,  # Temperature debt (°C·h) threshold
        # Cycle mode
        "min_consecutive_cycles": 4,  # Minimum consecutive approach failures
        "undershoot_threshold": 0.4,  # Temperature gap threshold (°C)
        "min_cycle_duration": 60.0,  # Minimum cycle duration (minutes)
        # Shared
        "ki_multiplier": 1.20,  # Ki boost per detection (20% increase)
        "cooldown_hours": 24.0,  # Hours between adjustments
    },
    HeatingType.RADIATOR: {
        # Real-time mode
        "time_threshold_hours": 2.0,
        "debt_threshold": 1.0,
        # Cycle mode
        "min_consecutive_cycles": 3,
        "undershoot_threshold": 0.35,
        "min_cycle_duration": 30.0,
        # Shared
        "ki_multiplier": 1.25,
        "cooldown_hours": 8.0,
    },
    HeatingType.CONVECTOR: {
        # Real-time mode
        "time_threshold_hours": 1.5,
        "debt_threshold": 0.75,
        # Cycle mode
        "min_consecutive_cycles": 3,
        "undershoot_threshold": 0.30,
        "min_cycle_duration": 20.0,
        # Shared
        "ki_multiplier": 1.30,
        "cooldown_hours": 4.0,
    },
    HeatingType.FORCED_AIR: {
        # Real-time mode
        "time_threshold_hours": 0.75,
        "debt_threshold": 0.5,
        # Cycle mode
        "min_consecutive_cycles": 2,
        "undershoot_threshold": 0.25,
        "min_cycle_duration": 10.0,
        # Shared
        "ki_multiplier": 1.35,
        "cooldown_hours": 2.0,
    },
}

# Undershoot boosts may not raise Ki past this multiple of the physics baseline Ki (safety cap)
MAX_UNDERSHOOT_KI_MULTIPLIER = 3.0

# Output at or above this fraction of its maximum is saturated: more Ki cannot help
UNDERSHOOT_SATURATION_FRACTION = 0.95
# A cycle saturated for at least this share of its samples is not judged for approach failure
UNDERSHOOT_SATURATED_CYCLE_SHARE = 0.5

# Severe undershoot multiplier - thermal debt must exceed this multiple of threshold
# for persistent undershoot detection to stay active beyond bootstrap phase
SEVERE_UNDERSHOOT_MULTIPLIER = 2.0

# Decay time constants for _time_below_target and _thermal_debt in real-time undershoot mode
# Controls how quickly stale under-target accumulation decays during within-tolerance operation
# Larger thermal mass = longer decay window (floor needs 4h to forget stale debt, forced_air 30min)
UNDERSHOOT_TBT_DECAY_TAU: dict[HeatingType, float] = {
    HeatingType.FLOOR_HYDRONIC: 4 * 3600,  # 4 hours
    HeatingType.RADIATOR: 2 * 3600,  # 2 hours
    HeatingType.CONVECTOR: 1 * 3600,  # 1 hour
    HeatingType.FORCED_AIR: 30 * 60,  # 30 min
}

# Auto-apply PID constants
# Maximum auto-applies per season (90 days) to prevent runaway tuning
MAX_AUTO_APPLIES_PER_SEASON = 5
# Maximum lifetime auto-applies before requiring manual review
MAX_AUTO_APPLIES_LIFETIME = 20
# Maximum cumulative drift from physics baseline (50% = 1.5x original values)
MAX_CUMULATIVE_DRIFT_PCT = 50
# Number of PID snapshots to retain for history/rollback
PID_HISTORY_SIZE = 10
# Number of cycles in validation window after auto-apply
VALIDATION_CYCLE_COUNT = 5
# Multiplier for min_cycles after first auto-apply (subsequent learning requires more data)
SUBSEQUENT_LEARNING_CYCLE_MULTIPLIER = 2.0
# Performance degradation threshold for validation failure (30% worse)
VALIDATION_DEGRADATION_THRESHOLD = 0.30
# Days to block auto-apply after seasonal shift detected
SEASONAL_SHIFT_BLOCK_DAYS = 7

# Heating-type-specific auto-apply thresholds
# Slow systems (high thermal mass) require longer cooldowns to ensure stability
# before automatic PID changes are applied.
#
# Keys:
#   min_cycles: Minimum cycles before auto-apply can trigger
#   cooldown_hours: Minimum hours between auto-applies
#   cooldown_cycles: Minimum cycles between auto-applies
#
# Note: Confidence thresholds are determined by learning status tiers
# (see LEARNING_STATUS_THRESHOLDS), not per-apply thresholds.
AUTO_APPLY_THRESHOLDS = {
    HeatingType.FLOOR_HYDRONIC: {
        "min_cycles": 8,  # More cycles needed due to long cycle times
        "cooldown_hours": 96,  # 4 days between applies
        "cooldown_cycles": 15,  # ~1 week of normal operation
    },
    HeatingType.RADIATOR: {
        "min_cycles": 7,  # Moderate cycle requirement
        "cooldown_hours": 72,  # 3 days between applies
        "cooldown_cycles": 12,  # ~5 days of normal operation
    },
    HeatingType.CONVECTOR: {
        "min_cycles": 6,  # Standard cycle requirement
        "cooldown_hours": 48,  # 2 days between applies
        "cooldown_cycles": 10,  # ~3-4 days of normal operation
    },
    HeatingType.FORCED_AIR: {
        "min_cycles": 6,  # Standard cycle requirement
        "cooldown_hours": 36,  # 1.5 days between applies
        "cooldown_cycles": 8,  # ~2 days of normal operation
    },
}

# Entity attribute constants for auto-apply status
ATTR_AUTO_APPLY_ENABLED = "auto_apply_pid_enabled"
ATTR_AUTO_APPLY_COUNT = "auto_apply_count"
ATTR_VALIDATION_MODE = "validation_mode"
ATTR_PID_HISTORY = "pid_history"
ATTR_PENDING_RECOMMENDATION = "pending_recommendation"

# Floor heating construction configuration
CONF_FLOOR_CONSTRUCTION = "floor_construction"
CONF_PIPE_SPACING_MM = "pipe_spacing_mm"

# Top floor material thermal properties
# Properties: conductivity (W/(m·K)), density (kg/m³), specific_heat (J/(kg·K))
TOP_FLOOR_MATERIALS = {
    "ceramic_tile": {"conductivity": 1.3, "density": 2300, "specific_heat": 840},
    "porcelain": {"conductivity": 1.5, "density": 2400, "specific_heat": 880},
    "natural_stone": {"conductivity": 2.8, "density": 2700, "specific_heat": 900},
    "terrazzo": {"conductivity": 1.8, "density": 2200, "specific_heat": 850},
    "polished_concrete": {"conductivity": 1.4, "density": 2100, "specific_heat": 880},
    "hardwood": {"conductivity": 0.15, "density": 700, "specific_heat": 1600},
    "engineered_wood": {"conductivity": 0.13, "density": 650, "specific_heat": 1600},
    "laminate": {"conductivity": 0.17, "density": 800, "specific_heat": 1500},
    "vinyl": {"conductivity": 0.19, "density": 1200, "specific_heat": 1400},
    "carpet": {"conductivity": 0.06, "density": 200, "specific_heat": 1300},
    "cork": {"conductivity": 0.04, "density": 200, "specific_heat": 1800},
}

# Screed material thermal properties
# Properties: conductivity (W/(m·K)), density (kg/m³), specific_heat (J/(kg·K))
SCREED_MATERIALS = {
    "cement": {"conductivity": 1.4, "density": 2100, "specific_heat": 840},
    "anhydrite": {"conductivity": 1.2, "density": 2000, "specific_heat": 1000},
    "lightweight": {"conductivity": 0.47, "density": 1000, "specific_heat": 1000},
    "mastic_asphalt": {"conductivity": 0.7, "density": 2100, "specific_heat": 920},
    "synthetic": {"conductivity": 0.3, "density": 1200, "specific_heat": 1200},
    "self_leveling": {"conductivity": 1.3, "density": 1900, "specific_heat": 900},
    "dry_screed": {"conductivity": 0.2, "density": 800, "specific_heat": 1000},
}

# Pipe spacing efficiency factors
# Maps pipe spacing (mm) to heat distribution efficiency (0-1)
PIPE_SPACING_EFFICIENCY = {
    100: 0.92,
    150: 0.87,
    200: 0.80,
    300: 0.68,
}

# Floor construction thickness limits (mm)
# Used for validation of user-provided thickness values
FLOOR_THICKNESS_LIMITS = {
    "top_floor": (5, 25),
    "screed": (30, 100),
}

# Manifold transport delay
CONF_MANIFOLDS = "manifolds"
CONF_PIPE_VOLUME = "pipe_volume"
MANIFOLD_COOLDOWN_MINUTES = 5

CONF_MANIFOLD_ZONE_ENTITY = "entity"
CONF_MANIFOLD_ZONE_FLOW = "flow"

# Zone timing
CONF_ZONE_TIMING = "zone_timing"
CONF_MAX_FLOW = "max_flow"

# Pump flow control
CONF_PUMP_FLOW_CONTROL = "pump_flow_control"
CONF_PUMP_FLOW_TARGET_ENTITY = "target_entity"
CONF_PUMP_FLOW_MIN_FLOW = "min_flow"
CONF_PUMP_FLOW_MIN_WRITE_INTERVAL = "min_write_interval"
DEFAULT_PUMP_FLOW_MIN_WRITE_INTERVAL = 300  # seconds a decrease must persist before it is written
PUMP_FLOW_DEBOUNCE_SECONDS = 30
PUMP_FLOW_STARTUP_DELAY_SECONDS = 30
PUMP_FLOW_UPDATE_INTERVAL_SECONDS = 300
PUMP_FLOW_WARN_INTERVAL_SECONDS = 3600
PUMP_FLOW_DEFAULT_STEP = 0.1  # L/min, when the target entity exposes no step
PUMP_FLOW_BINDING_ENTITY_LIMIT = "entity_limit"

# Preheat learning constants
PREHEAT_OBSERVATION_WINDOW_DAYS = 90  # Rolling window for observations
PREHEAT_MAX_OBSERVATIONS_PER_BIN = 100  # Limit observations per bin to prevent unbounded growth
PREHEAT_MIN_OBSERVATIONS_FOR_LEARNING = 3  # Minimum observations before using learned rates

# Setpoint boost configuration
CONF_SETPOINT_BOOST = "setpoint_boost"
CONF_SETPOINT_BOOST_FACTOR = "setpoint_boost_factor"
CONF_SETPOINT_DEBOUNCE = "setpoint_debounce"

# Setpoint boost defaults
DEFAULT_SETPOINT_DEBOUNCE = 5  # seconds

# Heating type boost factors
# Maps heating type to (boost_factor, decay_rate) tuples
# boost_factor: Percentage multiplier applied to control output during boost
# decay_rate: Exponential decay rate per minute for returning to normal setpoint
HEATING_TYPE_BOOST_FACTORS: dict[HeatingType, tuple[float, float]] = {
    HeatingType.FLOOR_HYDRONIC: (25.0, 0.15),  # (boost_factor, decay_rate)
    HeatingType.RADIATOR: (18.0, 0.20),
    HeatingType.CONVECTOR: (12.0, 0.25),
    HeatingType.FORCED_AIR: (8.0, 0.30),
}

# Auto mode switching
CONF_AUTO_MODE_SWITCHING = "auto_mode_switching"
CONF_AUTO_MODE_THRESHOLD = "threshold"
CONF_MIN_SWITCH_INTERVAL = "min_switch_interval"
CONF_FORECAST_DAYS = "forecast_days"
CONF_SEASON_THRESHOLDS = "season_thresholds"
CONF_WINTER_BELOW = "winter_below"
CONF_SUMMER_ABOVE = "summer_above"

# Auto mode switching defaults
DEFAULT_AUTO_MODE_THRESHOLD = 2.0
DEFAULT_MIN_SWITCH_INTERVAL = 3600  # seconds (1 hour)
DEFAULT_FORECAST_DAYS = 3
DEFAULT_WINTER_BELOW = 12.0  # °C
DEFAULT_SUMMER_ABOVE = 18.0  # °C

# Cooling supply temperature (for floor cooling with limited supply temp)
CONF_COOLING_SUPPLY_TEMP = "cooling_supply_temp"
CONF_COOLING_SUPPLY_MARGIN = "cooling_supply_margin"
DEFAULT_COOLING_SUPPLY_MARGIN = 1.5  # °C above supply temp

# PWM cycle tracking
# Output below this threshold (%) is treated as a maintenance/low-output cycle.
# When control_output stays below this for 2×PWM period, SETTLING_STARTED is emitted
# to close the heating session (replaces v0.28 async_turn_off emission).
MIN_OUTPUT_THRESHOLD = 2  # percent

# ─────────────────────────────────────────────────────────────────────────────
# Water temperature control (dew-point cooling + startup ramps)
# ─────────────────────────────────────────────────────────────────────────────

# Domain-level config keys
CONF_WATER_TEMP_CONTROL = "water_temp_control"
CONF_WATER_TEMP_IDLE_DAYS = "idle_days"
CONF_WATER_TEMP_MIN_WRITE_INTERVAL = "min_write_interval"
CONF_WATER_TEMP_CONDENSATION_SENSOR = "condensation_sensor"
CONF_WATER_TEMP_COOLING = "cooling"
CONF_WATER_TEMP_HEATING = "heating"

# Per-mode config keys
CONF_WATER_TEMP_TARGET_ENTITY = "target_entity"
CONF_WATER_TEMP_MIN_SUPPLY_TEMP = "min_supply_temp"
CONF_WATER_TEMP_DEW_POINT_MARGIN = "dew_point_margin"
CONF_WATER_TEMP_FALLBACK_HUMIDITY = "fallback_humidity"
CONF_WATER_TEMP_RAMP_START = "ramp_start"
CONF_WATER_TEMP_RAMP_RATE = "ramp_rate"
CONF_WATER_TEMP_EXTRA_SENSORS = "extra_sensors"
CONF_WATER_TEMP_TARGET = "target"
CONF_WATER_TEMP_EXTRA_HUMIDITY = "humidity"
CONF_WATER_TEMP_EXTRA_TEMPERATURE = "temperature"

# Entity-level config key
CONF_EXCLUDE_FROM_DEW_POINT = "exclude_from_dew_point"

# Internal mode keys (also the persistence keys and diagnostic sensor values)
WATER_TEMP_MODE_COOLING = "cooling"
WATER_TEMP_MODE_HEATING = "heating"

# Defaults (spec-approved values — do not change without a spec amendment)
DEFAULT_WATER_TEMP_IDLE_DAYS = 7
DEFAULT_WATER_TEMP_MIN_WRITE_INTERVAL = 1800  # seconds
DEFAULT_WATER_TEMP_MIN_SUPPLY_TEMP = 18.0  # °C
DEFAULT_WATER_TEMP_DEW_POINT_MARGIN = 2.0  # °C above dew point
DEFAULT_WATER_TEMP_FALLBACK_HUMIDITY = 65.0  # % RH
DEFAULT_WATER_TEMP_COOLING_RAMP_START = 22.0  # °C
DEFAULT_WATER_TEMP_COOLING_RAMP_RATE = 1.0  # °C/day downward
DEFAULT_WATER_TEMP_HEATING_RAMP_START = 25.0  # °C
DEFAULT_WATER_TEMP_HEATING_RAMP_RATE = 2.0  # °C/day upward

# Heating target validation bounds (narrower than SUPPLY_TEMP_MIN/MAX, which
# also govern physics-based PID init).
WATER_TEMP_HEATING_TARGET_MIN = 20.0
WATER_TEMP_HEATING_TARGET_MAX = 45.0

# Write policy
DEFAULT_WATER_TEMP_STEP = 0.5  # fallback when the target entity exposes no step
WATER_TEMP_UPDATE_INTERVAL_SECONDS = 300  # recompute every 5 min
WATER_TEMP_STARTUP_DELAY_SECONDS = 30  # after HA start, let zones register + state restore

# Source scanning
WATER_TEMP_EMA_WINDOW_MINUTES = 20.0  # per-source RH smoothing time constant
WATER_TEMP_STALE_MINUTES = 60.0  # state.last_updated older than this = stale
WATER_TEMP_RH_MIN = 15.0  # % — below this RH reading is implausible
WATER_TEMP_RH_MAX = 100.0  # %
WATER_TEMP_AIR_TEMP_MIN = 5.0  # °C — below this air temp reading is implausible
WATER_TEMP_AIR_TEMP_MAX = 40.0  # °C
WATER_TEMP_BLIND_MIN_SUPPLY = 20.0  # °C floor when no source has a real reading
WATER_TEMP_WARN_INTERVAL_SECONDS = 3600  # rate limit for implausible/stale warnings

# Interlocks and learning gate
WATER_TEMP_INTERLOCK_STABILIZATION_SECONDS = 1800  # 30 min hold after interlock clears
WATER_TEMP_SETTLING_MINUTES = 60  # slowest heating type's settling window
WATER_TEMP_GATE_WRITE_DELTA = 1.0  # °C write change that (re)opens the learning gate

# Diagnostic sensor binding_constraint values
WATER_TEMP_BINDING_DEW_POINT = "dew_point"
WATER_TEMP_BINDING_MIN_SUPPLY = "min_supply"
WATER_TEMP_BINDING_RAMP = "ramp"
WATER_TEMP_BINDING_TARGET = "target"
WATER_TEMP_BINDING_INTERLOCK = "interlock"
WATER_TEMP_BINDING_BLIND = "blind"
WATER_TEMP_BINDING_ENTITY_LIMIT = "entity_limit"

SIGNAL_VACATION_CHANGED = "adaptive_climate_vacation_changed"
