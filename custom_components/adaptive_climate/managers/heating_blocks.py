"""Log of recent valve-open blocks for a PWM zone."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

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
        currently_open = bool(self._blocks) and self._blocks[-1][1] is None
        if is_open and not currently_open:
            self._blocks.append([now, None])
        elif not is_open and currently_open:
            self._blocks[-1][1] = now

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
    pwm = thermostat._heater_controller.pwm_controller if thermostat._heater_controller else None
    return {
        "period": int(thermostat._pwm),
        "open_until": _wall_clock(pwm.closes_at, now) if pwm else None,
        "next_open_at": _wall_clock(pwm.next_open_at, now) if pwm else None,
        "recent": log.recent(now),
    }


def _wall_clock(monotonic_at: float | None, now: datetime) -> str | None:
    if monotonic_at is None:
        return None
    return (now + timedelta(seconds=monotonic_at - time.monotonic())).isoformat()
