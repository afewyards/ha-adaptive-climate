"""Shared period clock for zones that share equipment. Times are monotonic seconds, passed in."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from ..const import ZoneTiming
from .zone_timing_planner import PlanZone, plan

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Member:
    handover: float
    area_m2: float


@dataclass(frozen=True)
class _Report:
    mode: str
    on_time: float
    at: float


class ZoneTimingSet:
    """Zones whose pulses are timed against one another, planned once per period and HVAC mode."""

    def __init__(
        self,
        name: str,
        strategy: ZoneTiming,
        period: float,
        flows: dict[str, float],
        max_flow: float | None = None,
    ) -> None:
        if strategy == ZoneTiming.INDEPENDENT:
            raise ValueError("Independent zones are not timed in a set")
        if period <= 0:
            raise ValueError(f"Zone timing period must be positive, got {period}")
        self.name = name
        self.strategy = strategy
        self.period = period
        self._flows = flows
        self._max_flow = max_flow
        self._max_flow_warned = False
        self._members: dict[str, _Member] = {}
        self._reports: dict[str, _Report] = {}
        self._period_start: float | None = None
        self._started: set[str] = set()
        self._offsets: dict[str, dict[str, float]] = {}  # mode -> zone -> offset
        self._chain_end: dict[str, float] = {}  # mode -> unwrapped end of the last pulse

    def add_member(self, zone_id: str, handover: float, area_m2: float) -> None:
        self._members[zone_id] = _Member(handover, area_m2)

    def report(self, zone_id: str, mode: str, on_time: float, now: float) -> None:
        """Record the zone's demand; an ``on_time`` of 0 means none."""
        self._roll_over(now)
        self._reports[zone_id] = _Report(mode, on_time, now)

    def may_start(self, zone_id: str, now: float, due_at: float) -> bool:
        """Whether the zone may start its pulse; ``due_at`` is when its own off-timer is or was due."""
        position = now - self._roll_over(now)
        if len(self._members) < 2:
            return now >= due_at
        if zone_id in self._started:
            return False
        if now - due_at >= self.period:
            return True

        report = self._reports.get(zone_id)
        mode = report.mode if report else "heat"
        offsets = self._offsets.setdefault(mode, {})
        if zone_id in offsets:
            return position >= offsets[zone_id]
        if self.strategy == ZoneTiming.SIMULTANEOUS:
            return True
        chain_end = self._chain_end.get(mode, 0.0)
        offset = position
        if chain_end <= self.period:
            offset = max(position, chain_end - self._members[zone_id].handover)
        # without demand there is no pulse to chain behind: claim the slot only once there is
        if report and report.on_time > 0:
            offsets[zone_id] = offset
            self._chain_end[mode] = max(chain_end, offset + report.on_time)
        return position >= offset

    def mark_started(self, zone_id: str, now: float) -> None:
        # a start decided before a rollover belongs to the period that has ended
        if now >= self._roll_over(now):
            self._started.add(zone_id)

    def _roll_over(self, now: float) -> float:
        """Advance the clock, replanning on a new period, and return the current period start."""
        if self._period_start is None:
            self._period_start = now
        elif now - self._period_start >= self.period:
            self._period_start += (now - self._period_start) // self.period * self.period
            self._started.clear()
            self._reports = {zid: r for zid, r in self._reports.items() if now - r.at <= self.period}
            self._plan()
        return self._period_start

    def _plan(self) -> None:
        self._offsets = {}
        self._chain_end = {}
        demand = {zid: r for zid, r in self._reports.items() if r.on_time > 0 and zid in self._members}
        if not demand:
            return
        weights, max_load = self._weights()
        for mode in sorted({r.mode for r in demand.values()}):
            zones = [
                PlanZone(zid, r.on_time, weights[zid], self._members[zid].handover)
                for zid, r in demand.items()
                if r.mode == mode
            ]
            result = plan(zones, self.period, self.strategy, max_load)
            self._offsets[mode] = dict(result.offsets)
            self._chain_end[mode] = result.chain_end
            _LOGGER.info(
                "Zone timing %s (%s): offsets %s, over_limit %s", self.name, mode, result.offsets, result.over_limit
            )

    def _weights(self) -> tuple[dict[str, float], float | None]:
        """Weight per member and the load limit, which only means something when weights are flows."""
        if all(zid in self._flows for zid in self._members):
            return {zid: self._flows[zid] for zid in self._members}, self._max_flow
        if self._max_flow is not None and not self._max_flow_warned:
            self._max_flow_warned = True
            _LOGGER.warning("Zone timing %s: max_flow ignored, not every zone has a flow", self.name)
        if all(m.area_m2 > 0 for m in self._members.values()):
            return {zid: m.area_m2 for zid, m in self._members.items()}, None
        return dict.fromkeys(self._members, 1.0), None


class ZoneTimingManager:
    """Hand each zone the set it is timed in."""

    def __init__(self, house: ZoneTimingSet | None, by_zone: dict[str, ZoneTimingSet | None]) -> None:
        self._house = house
        self._by_zone = by_zone  # a None value: the zone's manifold opted out
        self._logged: set[str] = set()

    def join(self, zone_id: str, pwm_seconds: float, handover: float, area_m2: float) -> ZoneTimingSet | None:
        timing_set = self._by_zone.get(zone_id, self._house)
        if timing_set is None:
            self._log_independent(zone_id, "no zone timing configured")
            return None
        if pwm_seconds != timing_set.period:
            self._log_independent(
                zone_id, f"PWM period {pwm_seconds}s differs from {timing_set.name}'s {timing_set.period}s"
            )
            return None
        timing_set.add_member(zone_id, handover, area_m2)
        return timing_set

    def _log_independent(self, zone_id: str, reason: str) -> None:
        if zone_id not in self._logged:
            self._logged.add(zone_id)
            _LOGGER.info("%s: timed on its own, %s", zone_id, reason)
