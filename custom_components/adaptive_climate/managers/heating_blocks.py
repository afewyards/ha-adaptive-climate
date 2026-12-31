"""Log of recent valve-open blocks for a PWM zone."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.climate.const import HVACMode
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from ..climate import SmartThermostat

MAX_BLOCKS = 8
KEEP_PERIODS = 3


class BlockLog:
    def __init__(self, period: float) -> None:
        self._period = period
        self._blocks: deque[list[datetime | None]] = deque(maxlen=MAX_BLOCKS)

    def record(self, is_open: bool, now: datetime) -> None:
        if is_open and not self.is_open:
            self._blocks.append([now, None])
        elif not is_open and self.is_open:
            self._blocks[-1][1] = now

    @property
    def is_open(self) -> bool:
        return bool(self._blocks) and self._blocks[-1][1] is None

    def recent(self, now: datetime) -> list[list[str | None]]:
        cutoff = now - timedelta(seconds=KEEP_PERIODS * self._period)
        return [
            [start.isoformat() if start else None, end.isoformat() if end else None]
            for start, end in self._blocks
            if start and (end is None or start >= cutoff)
        ]


def build_heating_blocks(thermostat: SmartThermostat) -> dict[str, Any] | None:
    log: BlockLog | None = thermostat._block_log
    if not thermostat._pwm or log is None:
        return None
    now = dt_util.utcnow()
    open_until = next_open_at = None
    pwm = thermostat._heater_controller.pwm_controller if thermostat._heater_controller else None
    if pwm and thermostat.hvac_mode != HVACMode.OFF:
        open_until = pwm.closes_at if log.is_open else None
        next_open_at = pwm.next_open_at
        # an open valve's next_open_at before its close is the due time from before the switch
        if log.is_open and next_open_at is not None and next_open_at < max(open_until or 0.0, time.monotonic()):
            next_open_at = None
    return {
        "period": int(thermostat._pwm),
        "open_until": _wall_clock(open_until, now),
        "next_open_at": _wall_clock(next_open_at, now),
        "recent": log.recent(now),
    }


def _wall_clock(monotonic_at: float | None, now: datetime) -> str | None:
    if monotonic_at is None:
        return None
    return (now + timedelta(seconds=monotonic_at - time.monotonic())).isoformat()
