"""Start offsets for zones that share equipment. Times are in seconds."""

from __future__ import annotations

from dataclasses import dataclass

# float noise: "end - handover + handover" must not count as overlap, nor 4.2 + 2.1 exceed 6.3
_EPSILON = 1e-6


@dataclass(frozen=True)
class PlanZone:
    """One zone with demand in the coming period."""

    zone_id: str
    on_time: float
    weight: float
    handover: float


@dataclass(frozen=True)
class Plan:
    """Start offsets for one period."""

    offsets: dict[str, float]  # seconds into the period, 0 <= offset < period
    chain_end: float  # unwrapped end of the last pulse; may exceed period
    over_limit: bool = False


def plan(zones: list[PlanZone], period: float, strategy: str, max_load: float | None = None) -> Plan:
    """Give each zone a start offset within the period.

    ``max_load`` applies to ``sequential`` only and is exceeded rather than holding a zone back.
    """
    by_weight = sorted(zones, key=lambda zone: (-zone.weight, zone.zone_id))
    over_limit = False
    if strategy == "simultaneous":
        starts = _waves(by_weight, period)
    elif strategy != "sequential":
        raise ValueError(f"Unknown zone timing strategy: {strategy}")
    elif max_load is None:
        starts = _chain(by_weight)
    else:
        starts, over_limit = _chain_under_load(by_weight, period, max_load)

    return Plan(
        offsets={zone.zone_id: start % period for zone, start in starts},
        chain_end=max((start + zone.on_time for zone, start in starts), default=0.0),
        over_limit=over_limit,
    )


def _chain(by_weight: list[PlanZone]) -> list[tuple[PlanZone, float]]:
    """Chain the zones end to start, alternating heavy and light."""
    rest = list(by_weight)
    order = [rest.pop(-(i % 2)) for i in range(len(rest))]
    starts: list[tuple[PlanZone, float]] = []
    for zone in order:
        start = 0.0
        if starts:
            prev, prev_start = starts[-1]
            start = max(prev_start, prev_start + prev.on_time - zone.handover)
        starts.append((zone, start))
    return starts


def _chain_under_load(
    by_weight: list[PlanZone], period: float, max_load: float
) -> tuple[list[tuple[PlanZone, float]], bool]:
    """Place heaviest first, at the first slot that keeps the weight open at once within ``max_load``."""
    starts: list[tuple[PlanZone, float]] = []
    over_limit = False
    for zone in by_weight:
        ends = [start + other.on_time for other, start in starts]
        candidates = [max(0.0, end - zone.handover) for end in [max(ends), *ends, 0.0]] if ends else [0.0]
        peaks = [_peak(zone, candidate, starts, period) for candidate in candidates]
        best = next((i for i, peak in enumerate(peaks) if peak <= max_load + _EPSILON), None)
        if best is None:
            best = peaks.index(min(peaks))
            over_limit = True
        starts.append((zone, candidates[best]))
    return starts, over_limit


def _peak(zone: PlanZone, start: float, placed: list[tuple[PlanZone, float]], period: float) -> float:
    """Highest weight open at once while ``zone``, started at ``start``, is flowing."""
    spans = [(other.weight, *_flow(other, at, period)) for other, at in placed]
    begin, length = _flow(zone, start, period)
    points = [begin, *(at for _, at, _ in spans if _is_open(at, begin, length, period))]
    return zone.weight + max(
        sum(weight for weight, at, span in spans if _is_open(point, at, span, period)) for point in points
    )


def _flow(zone: PlanZone, start: float, period: float) -> tuple[float, float]:
    """Begin and length of the part of a pulse that counts towards the load: the handover does not."""
    length = period if zone.on_time >= period else max(0.0, zone.on_time - zone.handover)
    return start + zone.handover, length


def _is_open(point: float, begin: float, length: float, period: float) -> bool:
    return (point - begin + _EPSILON) % period < length


def _waves(by_weight: list[PlanZone], period: float) -> list[tuple[PlanZone, float]]:
    """Start all zones together, or in two waves when the two cover the period."""
    wave_a, wave_b = by_weight[0::2], by_weight[1::2]
    offset_b = 0.0
    if wave_b:
        longest_a = max(zone.on_time for zone in wave_a)
        longest_b = max(zone.on_time for zone in wave_b)
        handover = max(zone.handover for zone in wave_b)
        if longest_a + longest_b - handover >= period:
            offset_b = max(0.0, longest_a - handover)
    return [(zone, 0.0) for zone in wave_a] + [(zone, offset_b) for zone in wave_b]
