"""Log of recent valve-open blocks for a PWM zone."""

from __future__ import annotations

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
            if start and start >= cutoff
        ]


def build_heating_blocks(thermostat: SmartThermostat) -> dict[str, Any] | None:
    log: BlockLog | None = thermostat._block_log
    if not thermostat._pwm or log is None:
        return None
    return {
        "period": int(thermostat._pwm),
        "open_until": None,
        "next_open_at": None,
        "recent": log.recent(dt_util.utcnow()),
    }
