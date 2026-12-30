"""When a positive integral above setpoint may drain fast in heating."""

from __future__ import annotations

try:
    from ..const import (
        INTEGRAL_DRAIN_ARM_SAG_TOLERANCES,
        INTEGRAL_DRAIN_ARRIVAL_HOLD,
        INTEGRAL_DRAIN_ARRIVAL_RESTART_BELOW,
        INTEGRAL_DRAIN_DISARM_BELOW,
    )
except ImportError:  # tests import pid_controller as a top-level package, with const.py beside it on sys.path
    from const import (
        INTEGRAL_DRAIN_ARM_SAG_TOLERANCES,
        INTEGRAL_DRAIN_ARRIVAL_HOLD,
        INTEGRAL_DRAIN_ARRIVAL_RESTART_BELOW,
        INTEGRAL_DRAIN_DISARM_BELOW,
    )


class IntegralDrainGate:
    """Armed by a setpoint change or a deep sag; disarmed after over-and-back or a calm arrival."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.armed = False
        self._seen_over = False
        self._arrived_at: float | None = None

    def update(self, error: float, setpoint_changed: bool, cold_tolerance: float, now: float) -> None:
        # Disarm before the sag check: below 0.075 cold_tolerance every sag that disarms is also a deep sag.
        if self._seen_over and not setpoint_changed and error >= INTEGRAL_DRAIN_DISARM_BELOW:
            self.reset()
        elif setpoint_changed or error > INTEGRAL_DRAIN_ARM_SAG_TOLERANCES * cold_tolerance:
            self.armed, self._seen_over, self._arrived_at = True, False, None
        elif not self.armed:
            return
        elif error >= INTEGRAL_DRAIN_ARRIVAL_RESTART_BELOW:
            self._arrived_at = None
        else:
            if error < INTEGRAL_DRAIN_DISARM_BELOW:
                self._seen_over = self._seen_over or error < 0
                if self._arrived_at is None:
                    self._arrived_at = now
            if self._arrived_at is not None and now - self._arrived_at >= INTEGRAL_DRAIN_ARRIVAL_HOLD:
                self.reset()
