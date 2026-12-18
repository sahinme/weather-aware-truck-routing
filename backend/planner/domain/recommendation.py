"""Route recommendation: a lexicographic ranking that follows the spec's priority list.

    Prefer: 1. fewest Severe miles  2. fewest High miles  3. lowest average risk
            4. shortest travel time

One addition: "No Travel" miles are ranked *ahead* of Severe miles. A route that crosses
No Travel conditions must never beat one that only crosses Severe conditions, and
counting No Travel as Severe would let a route with 10 No Travel miles beat one with
11 Severe miles.

Keys are quantised before comparing (0.1 mi, 0.01 average risk, 1 min) so float noise
never decides a recommendation and the ordering stays transitive.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .risk import RiskLevel


@dataclass(frozen=True)
class RouteRiskSummary:
    route_id: str
    miles_by_level: dict[RiskLevel, float]
    total_miles: float
    avg_risk: float  # distance-weighted mean of the 0–4 risk level
    duration_s: float  # wall-clock trip time incl. mandatory rest

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level.get(level, 0.0)


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    value: Callable[[RouteRiskSummary], float]
    quantum: float
    unit: str

    def quantised(self, summary: RouteRiskSummary) -> int:
        return round(self.value(summary) / self.quantum)

    def describe(self, summary: RouteRiskSummary) -> str:
        v = self.value(summary)
        if self.unit == "mi":
            return f"{v:,.1f} mi"
        if self.unit == "h":
            return f"{v / 3600:.1f} h"
        return f"{v:.2f}"


CRITERIA: tuple[Criterion, ...] = (
    Criterion(
        "no_travel_miles", "No Travel miles", lambda s: s.miles(RiskLevel.NO_TRAVEL), 0.1, "mi"
    ),
    Criterion("severe_miles", "Severe miles", lambda s: s.miles(RiskLevel.SEVERE), 0.1, "mi"),
    Criterion("high_miles", "High miles", lambda s: s.miles(RiskLevel.HIGH), 0.1, "mi"),
    Criterion("avg_risk", "average risk", lambda s: s.avg_risk, 0.01, "score"),
    Criterion("duration", "travel time", lambda s: s.duration_s, 60.0, "h"),
)


@dataclass(frozen=True)
class Comparison:
    """Why the recommended route beats one alternative."""

    route_id: str
    criterion: str | None  # None when the two routes tie on every criterion
    message: str


@dataclass(frozen=True)
class Recommendation:
    recommended_id: str
    ranking: list[str]
    deciding_criterion: str | None  # criterion that separated #1 from #2
    headline: str
    comparisons: list[Comparison] = field(default_factory=list)
    all_routes_blocked: bool = False


def sort_key(summary: RouteRiskSummary) -> tuple[int, ...]:
    return tuple(c.quantised(summary) for c in CRITERIA)


def recommend(summaries: Sequence[RouteRiskSummary]) -> Recommendation:
    if not summaries:
        raise ValueError("At least one route is required")

    ranked = sorted(summaries, key=sort_key)  # stable: provider order breaks exact ties
    best = ranked[0]
    comparisons = [_compare(best, other) for other in ranked[1:]]
    deciding = comparisons[0].criterion if comparisons else None
    blocked = best.miles(RiskLevel.NO_TRAVEL) > 0

    return Recommendation(
        recommended_id=best.route_id,
        ranking=[s.route_id for s in ranked],
        deciding_criterion=deciding,
        headline=_headline(best, comparisons, blocked),
        comparisons=comparisons,
        all_routes_blocked=blocked,
    )


def _compare(best: RouteRiskSummary, other: RouteRiskSummary) -> Comparison:
    for criterion in CRITERIA:
        a, b = criterion.quantised(best), criterion.quantised(other)
        if a != b:
            verb = (
                "shorter"
                if criterion.key == "duration"
                else ("lower" if criterion.key == "avg_risk" else "fewer")
            )
            return Comparison(
                route_id=other.route_id,
                criterion=criterion.key,
                message=(
                    f"{verb} {criterion.label}: {criterion.describe(best)} vs "
                    f"{criterion.describe(other)}"
                ),
            )
    return Comparison(other.route_id, None, "identical on every criterion")


def _headline(best: RouteRiskSummary, comparisons: list[Comparison], blocked: bool) -> str:
    if blocked:
        return (
            "Every route crosses No Travel conditions at this departure time. "
            "This is the least dangerous option; consider delaying departure."
        )
    if not comparisons:
        return "Only one route option is available."
    deciding = comparisons[0]
    if deciding.criterion is None:
        return "Routes are equivalent on risk and time."
    if deciding.criterion == "duration":
        return f"Equal weather risk, so the fastest route wins ({deciding.message})."
    return f"Safest option: {deciding.message}."
