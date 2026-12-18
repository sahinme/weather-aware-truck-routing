import pytest

from planner.domain.hos import HOUR, no_stops, plan_stops


def test_short_trip_needs_no_stops():
    assert plan_stops(7.9 * HOUR).stops == []
    assert plan_stops(8 * HOUR).stops == []  # arrives exactly at the limit


def test_break_after_eight_hours_and_rest_after_eleven():
    schedule = plan_stops(30 * HOUR)
    kinds = [(s.kind, s.drive_offset_s / HOUR) for s in schedule.stops]
    assert kinds == [("break", 8), ("rest", 11), ("break", 19), ("rest", 22)]


@pytest.mark.parametrize(
    ("drive_h", "wall_h"),
    [
        (4, 4),
        (8, 8),  # reaching the break point: not yet rested
        (9, 9.5),  # + 30 min break
        (11, 11.5),
        (12, 22.5),  # + 10 h rest
        (19, 29.5),
        (20, 31.0),  # + second break
    ],
)
def test_wall_offset(drive_h, wall_h):
    schedule = plan_stops(30 * HOUR)
    assert schedule.wall_offset(drive_h * HOUR) == pytest.approx(wall_h * HOUR)


def test_stop_wall_start():
    schedule = plan_stops(30 * HOUR)
    assert schedule.stop_wall_start(0) == 8 * HOUR
    assert schedule.stop_wall_start(1) == 11.5 * HOUR


def test_hos_disabled_is_identity():
    assert no_stops().wall_offset(40 * HOUR) == 40 * HOUR
