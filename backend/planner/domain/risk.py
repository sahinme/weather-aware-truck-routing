"""Weather risk classification, a direct encoding of the assessment's risk/load rules.

This module is pure (no I/O, no Django) so the rules can be unit-tested in isolation
and reused by both the route checkpoints and the corridor heatmap.

Boundary interpretation of the spec table (documented in README):

    Wind  <25 | 25–34 | 35–44 | 45–54 | ≥55 mph    -> bands [25, 35, 45, 55), lower bound inclusive
    Rain  <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 in/hr
    Snow  <0.5  | 0.5–1.0   | 1.0–2.0   | 2.0–3.0   | >3.0  in/hr

The "No Travel" bound is inclusive for wind (≥55) and exclusive for rain/snow (>1.00, >3.0),
so exactly 1.00 in/hr of rain is Severe and exactly 3.0 in/hr of snow is Severe. Shared
inner boundaries (e.g. 0.25) belong to the higher band, the usual reading of
"<0.10 / 0.10–0.25" style tables.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def key(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


@dataclass(frozen=True)
class Threshold:
    """Lower bound of the next band. `inclusive` means value == bound enters that band."""

    value: float
    inclusive: bool = True

    def reached_by(self, measurement: float) -> bool:
        return measurement >= self.value if self.inclusive else measurement > self.value


@dataclass(frozen=True)
class Scale:
    """Four thresholds separating the five risk bands of one weather factor."""

    name: str
    unit: str
    thresholds: tuple[Threshold, Threshold, Threshold, Threshold]

    def classify(self, measurement: float) -> RiskLevel:
        level = 0
        for threshold in self.thresholds:
            if not threshold.reached_by(measurement):
                break
            level += 1
        return RiskLevel(level)

    def score(self, measurement: float) -> float:
        """Continuous 0–4 score: band index + position inside the band.

        Only used to render a smooth heatmap; classification always uses `classify`,
        and `floor(score) == classify(measurement)` holds for every input.
        """
        level = self.classify(measurement)
        if level == RiskLevel.NO_TRAVEL:
            return float(RiskLevel.NO_TRAVEL)
        lower = 0.0 if level == RiskLevel.LOW else self.thresholds[level - 1].value
        upper = self.thresholds[level].value
        fraction = (measurement - lower) / (upper - lower) if upper > lower else 0.0
        return level + min(max(fraction, 0.0), 0.999)


WIND = Scale(
    "wind",
    "mph",
    (Threshold(25), Threshold(35), Threshold(45), Threshold(55)),
)
RAIN = Scale(
    "rain",
    "in/hr",
    (Threshold(0.10), Threshold(0.25), Threshold(0.50), Threshold(1.00, inclusive=False)),
)
SNOW = Scale(
    "snow",
    "in/hr",
    (Threshold(0.5), Threshold(1.0), Threshold(2.0), Threshold(3.0, inclusive=False)),
)


@dataclass(frozen=True)
class LoadRule:
    """Escalates the wind risk for heavy loads: `wind_level` + load > `load_over_lb` -> `result`.

    Spec:  ≥55 mph -> No Travel for any load      (already covered by the WIND scale)
           45–54 mph + >30,000 lb -> No Travel
           35–44 mph + >40,000 lb -> Severe
    """

    wind_level: RiskLevel
    load_over_lb: float
    result: RiskLevel


LOAD_RULES: tuple[LoadRule, ...] = (
    LoadRule(RiskLevel.SEVERE, 30_000, RiskLevel.NO_TRAVEL),
    LoadRule(RiskLevel.HIGH, 40_000, RiskLevel.SEVERE),
)


@dataclass(frozen=True)
class Conditions:
    """Weather the truck is expected to meet at one place and time."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float
    temperature_f: float | None = None
    weather_code: int | None = None


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind_level: RiskLevel  # after load rules
    rain_level: RiskLevel
    snow_level: RiskLevel
    load_rule_applied: bool
    drivers: tuple[str, ...]  # factors that set the overall level: "wind" / "rain" / "snow"
    score: float  # continuous 0–4, for visualisation only
    reasons: tuple[str, ...]  # e.g. "Wind 38 mph (High) with a 42,000 lb load -> Severe"


def wind_level_for_load(wind_mph: float, load_lb: float) -> tuple[RiskLevel, bool]:
    """Wind band, escalated by the load rules. Returns (level, load_rule_applied)."""
    base = WIND.classify(wind_mph)
    for rule in LOAD_RULES:
        if base == rule.wind_level and load_lb > rule.load_over_lb:
            return max(base, rule.result), rule.result > base
    return base, False


def assess(conditions: Conditions, load_lb: float) -> RiskAssessment:
    wind_level, load_applied = wind_level_for_load(conditions.wind_mph, load_lb)
    rain_level = RAIN.classify(conditions.rain_in_hr)
    snow_level = SNOW.classify(conditions.snow_in_hr)
    overall = max(wind_level, rain_level, snow_level)

    factor_levels = {"wind": wind_level, "rain": rain_level, "snow": snow_level}
    drivers = (
        tuple(name for name, level in factor_levels.items() if level == overall)
        if overall > RiskLevel.LOW
        else ()
    )

    wind_score = max(WIND.score(conditions.wind_mph), float(wind_level))
    score = max(wind_score, RAIN.score(conditions.rain_in_hr), SNOW.score(conditions.snow_in_hr))

    return RiskAssessment(
        level=overall,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        load_rule_applied=load_applied,
        drivers=drivers,
        score=round(score, 3),
        reasons=_reasons(conditions, load_lb, wind_level, rain_level, snow_level, load_applied),
    )


def _reasons(
    c: Conditions,
    load_lb: float,
    wind_level: RiskLevel,
    rain_level: RiskLevel,
    snow_level: RiskLevel,
    load_applied: bool,
) -> tuple[str, ...]:
    reasons: list[str] = []
    if load_applied:
        reasons.append(
            f"Wind {c.wind_mph:.0f} mph ({WIND.classify(c.wind_mph).label}) with a "
            f"{load_lb:,.0f} lb load -> {wind_level.label}"
        )
    elif wind_level > RiskLevel.LOW:
        reasons.append(f"Wind {c.wind_mph:.0f} mph -> {wind_level.label}")
    if rain_level > RiskLevel.LOW:
        reasons.append(f"Rain {c.rain_in_hr:.2f} in/hr -> {rain_level.label}")
    if snow_level > RiskLevel.LOW:
        reasons.append(f"Snow {c.snow_in_hr:.2f} in/hr -> {snow_level.label}")
    return tuple(reasons)
