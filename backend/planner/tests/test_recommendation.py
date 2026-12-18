from planner.domain.recommendation import RouteRiskSummary, recommend
from planner.domain.risk import RiskLevel


def summary(rid, *, nt=0.0, severe=0.0, high=0.0, avg=0.0, hours=10.0, total=500.0):
    return RouteRiskSummary(
        route_id=rid,
        miles_by_level={RiskLevel.NO_TRAVEL: nt, RiskLevel.SEVERE: severe, RiskLevel.HIGH: high},
        total_miles=total,
        avg_risk=avg,
        duration_s=hours * 3600,
    )


def test_fewest_severe_miles_beats_everything_below_it():
    rec = recommend(
        [
            summary("A", severe=20, high=0, avg=0.2, hours=8),
            summary("B", severe=10, high=200, avg=1.5, hours=14),
        ]
    )
    assert rec.recommended_id == "B"
    assert rec.deciding_criterion == "severe_miles"
    assert "10.0 mi vs 20.0 mi" in rec.comparisons[0].message


def test_high_miles_then_avg_risk_then_time():
    rec = recommend(
        [
            summary("A", high=30, avg=0.1, hours=8),
            summary("B", high=10, avg=0.9, hours=12),
        ]
    )
    assert rec.recommended_id == "B" and rec.deciding_criterion == "high_miles"

    rec = recommend([summary("A", avg=0.6, hours=8), summary("B", avg=0.3, hours=12)])
    assert rec.recommended_id == "B" and rec.deciding_criterion == "avg_risk"

    rec = recommend([summary("A", hours=12), summary("B", hours=9), summary("C", hours=10)])
    assert rec.ranking == ["B", "C", "A"] and rec.deciding_criterion == "duration"


def test_no_travel_miles_rank_ahead_of_severe_miles():
    rec = recommend([summary("A", nt=5, severe=0), summary("B", nt=0, severe=300)])
    assert rec.recommended_id == "B"
    assert rec.deciding_criterion == "no_travel_miles"
    assert not rec.all_routes_blocked


def test_all_routes_blocked_is_flagged():
    rec = recommend([summary("A", nt=50), summary("B", nt=20)])
    assert rec.recommended_id == "B" and rec.all_routes_blocked
    assert "No Travel" in rec.headline


def test_float_noise_does_not_decide():
    # 0.001 mi of Severe is noise below the 0.1 mi quantum -> falls through to time.
    rec = recommend([summary("A", severe=0.001, hours=9), summary("B", severe=0.0, hours=10)])
    assert rec.recommended_id == "A" and rec.deciding_criterion == "duration"


def test_exact_tie_keeps_provider_order():
    rec = recommend([summary("A"), summary("B")])
    assert rec.recommended_id == "A"
    assert rec.comparisons[0].criterion is None
