"""FMCSA Hours-of-Service model, used to turn driving time into wall-clock ETAs.

Weather is sampled at the truck's *estimated arrival time* at each checkpoint, so on
multi-day trips the ETA has to include mandatory rest, or the forecast is read for
the wrong hours. Property-carrying driver rules applied (49 CFR 395.3):

* 30-minute break after 8 hours of cumulative driving
* 10 consecutive hours off duty after 11 hours of driving

Simplifications (documented in the README): the driver starts with fresh 11/14-hour
and 70-hour clocks, there are no pickup/drop-off/fuel on-duty periods (so the 14-hour
window never binds before the 11-hour limit), and rest is taken wherever the limit
is reached.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

HOUR = 3600.0


@dataclass(frozen=True)
class HosRules:
    drive_before_break_s: float = 8 * HOUR
    break_s: float = 0.5 * HOUR
    drive_per_shift_s: float = 11 * HOUR
    rest_s: float = 10 * HOUR


@dataclass(frozen=True)
class Stop:
    kind: str  # "break" | "rest"
    drive_offset_s: float  # cumulative driving time when the stop begins
    duration_s: float


class DutySchedule:
    """Maps cumulative driving time -> elapsed wall-clock time since departure."""

    def __init__(self, stops: list[Stop]):
        self.stops = stops
        self._offsets = [s.drive_offset_s for s in stops]
        self._cumulative_pause = []
        total = 0.0
        for stop in stops:
            total += stop.duration_s
            self._cumulative_pause.append(total)

    def wall_offset(self, drive_s: float) -> float:
        # A truck reaching the exact point where a stop begins has not rested yet.
        n = bisect.bisect_left(self._offsets, drive_s)
        return drive_s + (self._cumulative_pause[n - 1] if n else 0.0)

    def stop_wall_start(self, index: int) -> float:
        stop = self.stops[index]
        return stop.drive_offset_s + (self._cumulative_pause[index - 1] if index else 0.0)


def plan_stops(total_drive_s: float, rules: HosRules | None = None) -> DutySchedule:
    rules = rules or HosRules()
    stops: list[Stop] = []
    t = since_break = since_rest = 0.0
    while True:
        to_break = rules.drive_before_break_s - since_break
        to_rest = rules.drive_per_shift_s - since_rest
        step = min(to_break, to_rest)
        if t + step >= total_drive_s:  # arrives before the next limit; no stop needed
            break
        t += step
        if to_rest <= to_break:
            stops.append(Stop("rest", t, rules.rest_s))
            since_break = since_rest = 0.0
        else:
            stops.append(Stop("break", t, rules.break_s))
            since_break = 0.0
            since_rest += step
    return DutySchedule(stops)


def no_stops() -> DutySchedule:
    return DutySchedule([])
