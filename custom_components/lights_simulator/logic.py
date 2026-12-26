"""Simulator calculations without Home Assistant dependencies (testable on their own)."""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta, tzinfo

from .const import BOUNDARY_FIXED, BOUNDARY_LUX, BOUNDARY_SUN


def parse_time(value: str | None, default: str = "00:00") -> time:
    """Convert "HH:MM" or "HH:MM:SS" to a time."""
    try:
        return time.fromisoformat((value or default)[:8])
    except ValueError:
        return time.fromisoformat(default)


def at_time(day: date, clock_time: str | None, tz: tzinfo, default: str = "00:00") -> datetime:
    """Date + local time."""
    return datetime.combine(day, parse_time(clock_time, default), tzinfo=tz)


def day_selected(days: list[int], day: date) -> bool:
    """Is this day of the week selected?"""
    return day.weekday() in (days or [])


def end_day_offset(end: str | None) -> int:
    """0 if the evening ends on the same day, 1 if it passes midnight (before noon)."""
    return 1 if parse_time(end, "23:30") < time(12, 0) else 0


def draw_evening_end(day: date, end: str, variation: int, tz: tzinfo, rng: random.Random) -> datetime:
    """End time of the given day's evening: average end ± variation, drawn at random."""
    base = at_time(day + timedelta(days=end_day_offset(end)), end, tz, "23:30")
    v = max(0, int(variation or 0))
    return base + timedelta(minutes=rng.randint(-v, v))


def evening_start(
    cfg: dict,
    day: date,
    tz: tzinfo,
    sunset: datetime | None,
    lux_start: datetime | None,
    lux_available: bool,
) -> tuple[datetime | None, str]:
    """Evening start of the day.

    Returns (time, origin). In brightness mode the time is only known once
    the threshold is crossed (None before); if the sensor does not respond, the sun is used.
    """
    mode = cfg.get("start_mode", BOUNDARY_SUN)
    sun = (
        sunset + timedelta(minutes=int(cfg.get("sunset_offset", 0) or 0))
        if sunset is not None
        else None
    )
    if mode == BOUNDARY_FIXED:
        return at_time(day, cfg.get("start_time"), tz, "17:30"), BOUNDARY_FIXED
    if mode == BOUNDARY_LUX:
        if lux_start is not None:
            return lux_start, BOUNDARY_LUX  # already started: a sensor failure does not stop it
        if not lux_available:
            return sun, BOUNDARY_SUN
        return None, BOUNDARY_LUX
    return sun, BOUNDARY_SUN


def morning_end(
    cfg: dict,
    day: date,
    tz: tzinfo,
    sunrise: datetime | None,
    lux_end: datetime | None,
    lux_available: bool,
) -> tuple[datetime | None, str]:
    """End of the day's morning window (returns (time, origin))."""
    mode = cfg.get("end_mode", BOUNDARY_SUN)
    sun = (
        sunrise + timedelta(minutes=int(cfg.get("sunrise_offset", 0) or 0))
        if sunrise is not None
        else None
    )
    if mode == BOUNDARY_FIXED:
        return at_time(day, cfg.get("end_time"), tz, "07:45"), BOUNDARY_FIXED
    if mode == BOUNDARY_LUX:
        limit = at_time(day, cfg.get("lux_latest"), tz, "08:30")
        if lux_end is not None:
            return min(lux_end, limit), BOUNDARY_LUX
        if not lux_available:
            return (min(sun, limit) if sun else limit), BOUNDARY_SUN
        return limit, BOUNDARY_LUX
    return sun, BOUNDARY_SUN


def draw_offset(variation: int, rng: random.Random) -> int:
    """Random shift in minutes between -variation and +variation."""
    v = max(0, int(variation or 0))
    return rng.randint(-v, v) if v else 0


def morning_start(cfg: dict, day: date, tz: tzinfo, offset: int = 0) -> datetime:
    """Start of the morning window: average time shifted by the drawn offset, never before midnight."""
    start = at_time(day, cfg.get("start"), tz, "06:45") + timedelta(minutes=offset)
    return max(start, at_time(day, "00:00", tz))


def weighted_draw(candidates: list[tuple[str, int]], rng: random.Random) -> str | None:
    """Draw an ID according to its weight (weight 0 = never)."""
    urn = [cid for cid, weight in candidates for _ in range(max(0, int(weight)))]
    return rng.choice(urn) if urn else None


def duration_bounds(weight: int, dmin: int, dmax: int) -> tuple[int, int]:
    """Duration bounds by weight: upper half if ≥ 4, lower half if ≤ 2, full range if 3."""
    low, high = sorted((int(dmin), int(dmax)))
    middle = (low + high) // 2
    lo = middle if weight >= 4 else low
    hi = middle if weight <= 2 else high
    return lo, hi


def draw_duration(weight: int, dmin: int, dmax: int, rng: random.Random) -> int:
    """On time in minutes."""
    lo, hi = duration_bounds(weight, dmin, dmax)
    return rng.randint(lo, hi)


def draw_pause(pmin: int, pmax: int, rng: random.Random) -> int:
    """Pause in minutes before the next attempt."""
    low, high = sorted((int(pmin), int(pmax)))
    return rng.randint(low, high)


def cap_duration(duration: int, session_end: datetime, now: datetime, rng: random.Random) -> int:
    """Cap the duration so the light turns off 1 to 5 min before the session ends."""
    remaining = int((session_end - now).total_seconds() // 60)
    return min(duration, remaining - rng.randint(1, 5))
