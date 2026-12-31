"""Lights Simulator engine: decides when to turn lights on and off."""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, SUN_EVENT_SUNRISE, SUN_EVENT_SUNSET
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from . import logic
from .config import normalize_settings
from .const import (
    BOUNDARY_LUX,
    ALARM_UNDECIDED,
    SWITCH_DOMAINS,
    TRIGGER_ALARM,
    TRIGGER_EITHER,
    TRIGGER_PEOPLE,
    DOMAIN,
    BACKUP_FORMAT,
    HISTORY_HOURS,
    LOG_MAX,
    DAY_NAMES,
    MODE_OFF,
    MODE_AUTO,
    MODE_FORCED,
    BACKUPS_MAX,
    IF_LIT_ACTION,
    IF_LIT_ANYWAY,
    PERIOD_OFF,
    SIGNAL_UPDATE,
    VERSION,
)

_LOGGER = logging.getLogger(__name__)

UNAVAILABLE = ("unknown", "unavailable", "", None)
INTERVAL = timedelta(seconds=30)


class Engine:
    """State and logic of a Lights Simulator instance."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.rng = random.Random()
        self.lock = asyncio.Lock()
        self._unsubscribers: list = []
        self._timers: dict[str, Any] = {}

        # Persistent state
        self.mode: str = MODE_AUTO
        self.active_lights: dict[str, float] = {}
        self.failures: dict[str, float] = {}
        self.ends: dict[str, float] = {}
        self.morning_offsets: dict[str, int] = {}
        self.lux_evening: dict[str, float] = {}
        self.lux_morning: dict[str, float] = {}
        self.lux_below_since: float | None = None
        self.log: list[dict] = []
        self.runs: dict[str, list[list[float | None]]] = {}  # light entity -> [[on, off or None], …]
        self.started_at: float | None = None
        self.plan: dict[str, dict] = {}  # light entity -> {"key": period, "at": next turn, "end": period end}
        self.empty: bool = False
        self.away_since: float | None = None
        self.active: bool = False
        self.backups: list[dict] = []

        # Computed state
        self.in_window: bool = False
        self.session_end: datetime | None = None
        self.session_type: str | None = None
        self.session_day: date | None = None
        self._lit_noted: set[str] = set()

    # ------------------------------------------------------------------ settings

    @property
    def settings(self) -> dict:
        """Full settings (entry options completed with the defaults, lights and profiles included)."""
        return normalize_settings(dict(self.entry.options))

    @staticmethod
    def _profiles(settings: dict) -> dict[int, dict]:
        return {p["id"]: p for p in settings["profiles"]}

    def light(self, light_id: str) -> dict | None:
        """Settings of a light by its ID."""
        return next((l for l in self.settings["lights"] if l["id"] == light_id), None)

    def light_by_entity(self, entity_id: str) -> dict | None:
        """Settings of a light by its light entity."""
        return next((l for l in self.settings["lights"] if l["entity_id"] == entity_id), None)

    async def async_update_settings(self, new: dict, reload: bool = False) -> None:
        """Save new settings; reload the integration if the lights change."""
        old = self.settings
        tracked_before = self._tracked_entities()
        self.hass.config_entries.async_update_entry(self.entry, options=new)
        reload = reload or self._tracked_entities() != tracked_before
        if (old["evening"].get("end"), old["evening"].get("variation")) != (
            new.get("evening", {}).get("end"),
            new.get("evening", {}).get("variation"),
        ):
            self._forget_future_ends()
        if old["morning"].get("variation") != new.get("morning", {}).get("variation"):
            self._forget_morning_offsets()
        self._forget_changed_plans(old)
        if reload:
            await self._save_now()
            self.hass.async_create_task(self.hass.config_entries.async_reload(self.entry.entry_id))
            return
        await self.async_evaluate()

    def _forget_future_ends(self) -> None:
        """After a change of end or variation, drop draws that have not started yet."""
        now = dt_util.now().timestamp()
        current = self.session_day.isoformat() if self.session_day and self.session_type == "evening" else None
        self.ends = {j: t for j, t in self.ends.items() if t <= now or j == current}

    def _forget_changed_plans(self, old: dict) -> None:
        """Plan the next turn again for lights whose profile was changed."""
        def by_entity(settings: dict) -> dict[str, dict]:
            profiles = self._profiles(settings)
            return {l["entity_id"]: {**profiles[l["profile"]], "name": ""} for l in settings["lights"]}

        before, after = by_entity(old), by_entity(self.settings)
        self.plan = {e: p for e, p in self.plan.items() if e in after and before.get(e) == after[e]}

    def _forget_morning_offsets(self) -> None:
        """After a change of the morning variation, draw again, except for a morning in progress."""
        today = dt_util.now().date().isoformat() if self.session_type == "morning" else None
        self.morning_offsets = {j: m for j, m in self.morning_offsets.items() if j == today}

    # ---------------------------------------------------------------- startup

    async def async_start(self) -> None:
        """Load the saved state and attach the listeners."""
        data = await self.store.async_load() or {}
        self.mode = data.get("mode", MODE_AUTO)
        self.active_lights = data.get("active_lights", {})
        self.failures = data.get("failures", {})
        self.ends = data.get("ends", {})
        self.morning_offsets = data.get("morning_offsets", {})
        self.lux_evening = data.get("lux_evening", {})
        self.lux_morning = data.get("lux_morning", {})
        self.lux_below_since = data.get("lux_below_since")
        self.log = data.get("log", [])
        self.runs = data.get("runs", {})
        self.started_at = data.get("started_at")
        self.plan = data.get("plan", {})
        self.empty = data.get("empty", False)
        self.away_since = data.get("away_since")
        self.active = data.get("active", False)
        self.backups = data.get("backups", [])

        for entity_id, end in list(self.active_lights.items()):
            self._schedule_turn_off(entity_id, end)

        self._unsubscribers.append(
            async_track_time_interval(self.hass, self._on_interval, INTERVAL)
        )
        to_track = self._tracked_entities()
        if to_track:
            self._unsubscribers.append(
                async_track_state_change_event(self.hass, to_track, self._on_change)
            )

        if self.hass.state is CoreState.running:
            self.hass.async_create_task(self.async_evaluate())
        else:
            self._unsubscribers.append(
                self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, self._on_ha_started)
            )

    async def async_stop(self) -> None:
        """Detach the listeners (unload or restart) without touching the lights."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()
        await self._save_now()

    async def async_delete(self) -> None:
        """Removal of the integration: turn off the simulator's lights and delete the state."""
        for entity_id in list(self.active_lights):
            await self._call_service("light", "turn_off", {"entity_id": entity_id})
        self.active_lights.clear()
        await self.store.async_remove()

    def _tracked_entities(self) -> list[str]:
        r = self.settings
        ids = [r.get("alarm"), r["evening"].get("lux_sensor"), r["morning"].get("lux_sensor")]
        ids += [l.get("sensor") for l in r["lights"]]
        ids += list(r.get("people") or [])
        return sorted({i for i in ids if i})

    @callback
    def _on_ha_started(self, _event: Event) -> None:
        self.hass.async_create_task(self.async_evaluate())

    async def _on_interval(self, _now: datetime) -> None:
        await self.async_evaluate()

    @callback
    def _on_change(self, _event: Event) -> None:
        self.hass.async_create_task(self.async_evaluate())

    # --------------------------------------------------------------- evaluation

    async def async_evaluate(self) -> None:
        """Recompute the state and act if needed."""
        async with self.lock:
            now = dt_util.now()
            self._update_empty(now)
            self._update_lux(now)
            self.in_window, self.session_end, self.session_type, self.session_day = self._session(now)
            active = self.in_window and (
                self.mode == MODE_FORCED or (self.mode == MODE_AUTO and self.empty)
            )
            starting = active and not self.active
            if starting:
                self.started_at = now.timestamp()
                self.plan.clear()
                self._record("Simulation started")
            elif not active and self.active:
                await self._stop_simulation()
            self.active = active

            ts = now.timestamp()
            self.failures = {e: t for e, t in self.failures.items() if t > ts}

            if active:
                if starting:
                    self._take_over_lights(now)
                await self._turn_off_lit_rooms()
                await self._run_lights(now, starting)
            self._save()
        self._notify()

    def _alarm_away(self) -> bool | None:
        """Does the alarm (or the switch used in its place) say "away"? None if it cannot tell."""
        r = self.settings
        alarm = r.get("alarm")
        state = self.hass.states.get(alarm) if alarm else None
        if state is None or state.state in UNAVAILABLE:
            return None
        if state.domain in SWITCH_DOMAINS:
            return state.state == r.get("switch_away", "on")
        if state.state in ALARM_UNDECIDED:
            return None
        return state.state in (r.get("away_states") or [])

    def _people_away(self) -> bool | None:
        """Is every selected person away? None if one does not respond."""
        people = self.settings.get("people") or []
        if not people:
            return None
        states = [self.hass.states.get(p) for p in people]
        if any(e is None or e.state in UNAVAILABLE for e in states):
            return None
        return all(e.state != "home" for e in states)

    def _update_empty(self, now: datetime) -> None:
        r = self.settings
        trigger = r.get("trigger", TRIGGER_ALARM)
        alarm = self._alarm_away() if trigger in (TRIGGER_ALARM, TRIGGER_EITHER) else None
        people = self._people_away() if trigger in (TRIGGER_PEOPLE, TRIGGER_EITHER) else None
        if trigger == TRIGGER_EITHER:
            if alarm or people:
                away = True
            elif alarm is False and people is False:
                away = False
            else:
                # One of the two sources does not respond (Home Assistant restart,
                # alarm "unknown") and the other does not say "away": we cannot
                # conclude that someone is back, so keep the previous state.
                return
        else:
            away = alarm if trigger == TRIGGER_ALARM else people
            if away is None:
                return  # the source does not respond: keep the previous state
        if away:
            if self.away_since is None:
                self.away_since = now.timestamp()
            delay = int(r.get("empty_delay", 5) or 0) * 60
            self.empty = now.timestamp() - self.away_since >= delay
        else:
            self.away_since = None
            self.empty = False

    def auto_condition(self) -> str:
        """What triggers Auto mode, in plain words."""
        r = self.settings
        alarm = "alarm is armed"
        entity_id = r.get("alarm") or ""
        if entity_id.split(".", 1)[0] in SWITCH_DOMAINS:
            state = self.hass.states.get(entity_id)
            alarm = f"{state.name if state else entity_id} is {r.get('switch_away', 'on')}"
        return {
            TRIGGER_PEOPLE: "if everyone is away",
            TRIGGER_EITHER: f"if {alarm} or everyone is away",
        }.get(r.get("trigger", TRIGGER_ALARM), f"if {alarm}")

    def _lux_value(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in UNAVAILABLE:
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    def _update_lux(self, now: datetime) -> None:
        r = self.settings
        tz = dt_util.get_default_time_zone()
        today = now.date()
        key = today.isoformat()

        evening = r["evening"]
        if evening.get("start_mode") == BOUNDARY_LUX:
            v = self._lux_value(evening.get("lux_sensor"))
            not_before = logic.at_time(today, evening.get("lux_not_before"), tz, "16:00")
            end = self._evening_end(today)
            if v is None or key in self.lux_evening or not (not_before <= now < end):
                self.lux_below_since = None if v is None or key in self.lux_evening else self.lux_below_since
            elif v < float(evening.get("lux_threshold", 30)):
                if self.lux_below_since is None:
                    self.lux_below_since = now.timestamp()
                elif now.timestamp() - self.lux_below_since >= int(evening.get("lux_duration", 5)) * 60:
                    self.lux_evening[key] = now.timestamp()
                    self.lux_below_since = None
            else:
                self.lux_below_since = None

        morning = r["morning"]
        if morning.get("active") and morning.get("end_mode") == BOUNDARY_LUX and key not in self.lux_morning:
            v = self._lux_value(morning.get("lux_sensor"))
            start = self.morning_start(today)
            if v is not None and now >= start and v > float(morning.get("lux_threshold", 30)):
                self.lux_morning[key] = now.timestamp()

        limit = (today - timedelta(days=3)).isoformat()
        for registry in (self.lux_evening, self.lux_morning, self.ends, self.morning_offsets):
            for day in [j for j in registry if j < limit]:
                del registry[day]

    # ----------------------------------------------------------------- sessions

    def sun(self, event: str, day: date) -> datetime | None:
        """Exact local time of sunrise or sunset for a given day."""
        moment = get_astral_event_date(self.hass, event, day)
        return dt_util.as_local(moment) if moment else None

    def _evening_end(self, day: date) -> datetime:
        key = day.isoformat()
        if key not in self.ends:
            evening = self.settings["evening"]
            end = logic.draw_evening_end(
                day, evening.get("end", "23:30"), evening.get("variation", 0),
                dt_util.get_default_time_zone(), self.rng,
            )
            self.ends[key] = end.timestamp()
        return dt_util.as_local(dt_util.utc_from_timestamp(self.ends[key]))

    def morning_start(self, day: date) -> datetime:
        """Morning start of a day, with the random shift drawn once for that day."""
        morning = self.settings["morning"]
        key = day.isoformat()
        if key not in self.morning_offsets and int(morning.get("variation") or 0) > 0:
            self.morning_offsets[key] = logic.draw_offset(morning["variation"], self.rng)
        return logic.morning_start(morning, day, dt_util.get_default_time_zone(), self.morning_offsets.get(key, 0))

    def evening_start(self, day: date) -> tuple[datetime | None, str]:
        """Evening start of a day (None if not known yet in brightness mode)."""
        evening = self.settings["evening"]
        latch = self.lux_evening.get(day.isoformat())
        available = self._lux_value(evening.get("lux_sensor")) is not None
        return logic.evening_start(
            evening, day, dt_util.get_default_time_zone(),
            self.sun(SUN_EVENT_SUNSET, day),
            dt_util.as_local(dt_util.utc_from_timestamp(latch)) if latch else None,
            available,
        )

    def morning_end(self, day: date) -> tuple[datetime | None, str]:
        """End of a day's morning window."""
        morning = self.settings["morning"]
        latch = self.lux_morning.get(day.isoformat())
        available = self._lux_value(morning.get("lux_sensor")) is not None
        return logic.morning_end(
            morning, day, dt_util.get_default_time_zone(),
            self.sun(SUN_EVENT_SUNRISE, day),
            dt_util.as_local(dt_util.utc_from_timestamp(latch)) if latch else None,
            available,
        )

    def _window(self, kind: str, day: date, r: dict) -> tuple[datetime | None, datetime] | None:
        """Evening or morning window of a day, None if there is none. Start None: not known yet (brightness)."""
        if not logic.day_selected(r[kind].get("days"), day):
            return None
        if kind == "evening":
            start, _ = self.evening_start(day)
            end = self._evening_end(day)
        else:
            if not r["morning"].get("active"):
                return None
            start = self.morning_start(day)
            end, _ = self.morning_end(day)
        if end is None or (start is not None and start >= end):
            return None
        return start, end

    def _period(self, profile: dict, kind: str, day: date, r: dict) -> tuple[datetime | None, datetime] | None:
        """Period of a profile within a window of a day."""
        window = self._window(kind, day, r)
        if window is None:
            return None
        return logic.profile_period(
            profile[kind], *window, day, dt_util.get_default_time_zone(), evening=kind == "evening"
        )

    @staticmethod
    def _used_profiles(r: dict) -> list[dict]:
        used = {l["profile"] for l in r["lights"] if l.get("enabled")}
        return [p for p in r["profiles"] if p["id"] in used]

    @staticmethod
    def _current_days(now: datetime) -> list[tuple[str, date]]:
        """Windows that can be open now (an evening can last past midnight)."""
        today = now.date()
        return [("evening", today), ("evening", today - timedelta(days=1)), ("morning", today)]

    def _session(self, now: datetime) -> tuple[bool, datetime | None, str | None, date | None]:
        """Is a window or the period of a used profile open? Ends with the last one of them."""
        r = self.settings
        ends: list[tuple[datetime, str, date]] = []
        for kind, day in self._current_days(now):
            periods = [self._window(kind, day, r)] + [self._period(p, kind, day, r) for p in self._used_profiles(r)]
            ends += [(p[1], kind, day) for p in periods if p and p[0] is not None and p[0] <= now < p[1]]
        if not ends:
            return False, None, None, None
        return True, max(e[0] for e in ends), ends[0][1], ends[0][2]

    # ---------------------------------------------------------------- lights

    def _open_periods(self, now: datetime, r: dict) -> dict[int, tuple[str, datetime]]:
        """Profiles whose period is open now: profile ID -> (key of the period, its end)."""
        periods: dict[int, tuple[str, datetime]] = {}
        for profile in self._used_profiles(r):
            for kind, day in self._current_days(now):
                period = self._period(profile, kind, day, r)
                if period and period[0] is not None and period[0] <= now < period[1]:
                    periods[profile["id"]] = (f"{kind}:{day.isoformat()}", period[1])
                    break
        return periods

    @staticmethod
    def _minimum(r: dict) -> int:
        """Minimum number of lights on at the same time, never above the maximum."""
        return min(int(r["rhythm"].get("min_simultaneous") or 0), int(r["rhythm"].get("max_simultaneous", 1)))

    def _is_on(self, entity_id: str) -> bool:
        state = self.hass.states.get(entity_id)
        return state is not None and state.state == "on"

    def _number_on(self, r: dict) -> int:
        """All lights of the simulator that are really on, whoever turned them on."""
        return sum(1 for l in r["lights"] if l.get("enabled") and self._is_on(l["entity_id"]))

    def _substitutes(self, now: datetime, r: dict) -> list[tuple[dict, int]]:
        """Lights that can be turned on right now to reach the minimum, with their on time.

        The light whose next turn is closest comes first.
        """
        periods, profiles = self._open_periods(now, r), self._profiles(r)
        found = []
        for light in r["lights"]:
            entity_id = light["entity_id"]
            if not light.get("enabled") or light["profile"] not in periods:
                continue
            state = self.hass.states.get(entity_id)
            if state is None or state.state != "off" or entity_id in self.failures or entity_id in self.active_lights:
                continue
            lux = self._lux_value(light.get("sensor"))
            if lux is not None and lux >= float(light.get("threshold", 50)) and light.get("if_lit") != IF_LIT_ANYWAY:
                continue
            profile = profiles[light["profile"]]
            duration = logic.draw_between(profile["on_min"], profile["on_max"], self.rng)
            duration = logic.cap_duration(duration, periods[light["profile"]][1], now, self.rng)
            if duration >= min(5, profile["on_min"], profile["on_max"]):
                found.append((light, duration))
        return sorted(found, key=lambda f: self.plan.get(f[0]["entity_id"], {}).get("at", 0))

    async def _turn_on_substitute(self, substitutes: list[tuple[dict, int]]) -> bool:
        """Turn on the first light of the list that responds."""
        for light, duration in substitutes:
            await self._turn_on(light, duration)
            if light["entity_id"] in self.active_lights:
                return True
        return False

    def _keep_on(self, light: dict, now: datetime, r: dict) -> bool:
        """Leave a light on longer because no other can take over. False at the end of its period."""
        period = self._open_periods(now, r).get(light["profile"])
        if period is None or not light.get("enabled"):
            return False
        profile = self._profiles(r)[light["profile"]]
        duration = logic.draw_between(profile["on_min"], profile["on_max"], self.rng)
        duration = logic.cap_duration(duration, period[1], now, self.rng)
        if duration < 1:
            return False
        end = now.timestamp() + duration * 60
        self.active_lights[light["entity_id"]] = end
        self._schedule_turn_off(light["entity_id"], end)
        self._record(f"{light['name']}: stays on for {duration} min more (minimum number of lights)")
        return True

    def _take_over_lights(self, now: datetime) -> None:
        """At the start of a simulation, control the lights that are already on (if this is wanted).

        They stay on for an on time of their profile. Lights beyond the maximum, and lights
        whose profile does not apply now, go off after a few minutes.
        """
        r = self.settings
        if not r["rhythm"].get("take_over"):
            return
        periods, profiles = self._open_periods(now, r), self._profiles(r)
        lit = [
            l for l in r["lights"]
            if l.get("enabled") and self._is_on(l["entity_id"]) and l["entity_id"] not in self.active_lights
        ]
        self.rng.shuffle(lit)
        free = int(r["rhythm"].get("max_simultaneous", 1)) - sum(
            1 for l in r["lights"] if l["entity_id"] in self.active_lights and profiles[l["profile"]]["counts"]
        )
        for light in lit:
            entity_id = light["entity_id"]
            profile = profiles[light["profile"]]
            period = periods.get(light["profile"])
            keep = period is not None and (not profile["counts"] or free > 0)
            if keep:
                free -= 1 if profile["counts"] else 0
                duration = logic.draw_between(profile["on_min"], profile["on_max"], self.rng)
                duration = max(1, logic.cap_duration(duration, period[1], now, self.rng))
            else:
                duration = self.rng.randint(1, 10)
            end = now.timestamp() + duration * 60
            self.active_lights[entity_id] = end
            self._run_started(entity_id)
            self._schedule_turn_off(entity_id, end)
            self._record(f"{light['name']}: already on, " + ("stays on" if keep else "goes off") + f" {'for' if keep else 'in'} {duration} min")

    async def _run_lights(self, now: datetime, starting: bool) -> None:
        """Every light follows its own profile: on, pause, on… Turns on at most one light per call."""
        r = self.settings
        ts = now.timestamp()
        periods = self._open_periods(now, r)
        profiles = self._profiles(r)

        due, new = [], []
        for light in r["lights"]:
            entity_id = light["entity_id"]
            period = periods.get(light["profile"]) if light.get("enabled") else None
            if period is None:
                self.plan.pop(entity_id, None)
                continue
            key, end = period
            profile = profiles[light["profile"]]
            plan = self.plan.get(entity_id)
            if plan is None or plan["key"] != key:
                left = int((end - now).total_seconds() // 60)
                plan = {"key": key, "at": ts + logic.first_wait(profile["pause_max"], left, self.rng) * 60}
                self.plan[entity_id] = plan
                new.append(entity_id)
            plan["end"] = end.timestamp()
            if entity_id in self.active_lights:
                continue
            state = self.hass.states.get(entity_id)
            if state is not None and state.state == "on" and plan["at"] <= ts:
                self._plan_pause(light)  # turned on by someone else: leave it alone
            elif state is not None and state.state == "off" and entity_id not in self.failures:
                due.append((light, profile, end))
        if starting and not self.active_lights:
            # The first light comes on soon, the others follow one after the other.
            waiting = [l["entity_id"] for l, _, _ in due if l["entity_id"] in new]
            if waiting:
                first = min(waiting, key=lambda e: self.plan[e]["at"])
                self.plan[first]["at"] = min(self.plan[first]["at"], ts + 60)

        if self._number_on(r) < self._minimum(r) and await self._turn_on_substitute(self._substitutes(now, r)):
            return

        for light, profile, end in sorted(due, key=lambda d: self.plan[d[0]["entity_id"]]["at"]):
            entity_id = light["entity_id"]
            plan = self.plan[entity_id]
            if plan["at"] > ts:
                break
            if profile["counts"] and self._counted_lights(r) >= int(r["rhythm"].get("max_simultaneous", 1)):
                plan["at"] = ts + self.rng.randint(1, 4) * 60
                continue
            lux = self._lux_value(light.get("sensor"))
            threshold = float(light.get("threshold", 50))
            if lux is not None and lux >= threshold and light.get("if_lit") != IF_LIT_ANYWAY:
                text = f"{light['name']}: room already lit ({lux:.0f} lx ≥ {threshold:.0f} lx)"
                self._plan_pause(light)
                if light.get("if_lit") == IF_LIT_ACTION:
                    await self._run_action(light.get("lit_action"))
                    self._record(text + ", action run instead")
                elif entity_id not in self._lit_noted:
                    self._lit_noted.add(entity_id)
                    self._record(text + ", left off")
                continue
            duration = logic.draw_between(profile["on_min"], profile["on_max"], self.rng)
            duration = logic.cap_duration(duration, end, now, self.rng)
            if duration < min(5, profile["on_min"], profile["on_max"]):
                plan["at"] = plan["end"]  # too close to the end of the period
                continue
            await self._turn_on(light, duration)
            return

    def _plan_pause(self, light: dict) -> None:
        """Next turn of a light: now + a pause of its profile."""
        plan = self.plan.get(light["entity_id"])
        profile = self._profiles(self.settings).get(light["profile"])
        if plan and profile:
            pause = logic.draw_between(profile["pause_min"], profile["pause_max"], self.rng)
            plan["at"] = dt_util.now().timestamp() + pause * 60

    def _counted_lights(self, r: dict) -> int:
        """Lights that are on and count toward the maximum."""
        counts = {p["id"] for p in r["profiles"] if p["counts"]}
        ignored = {l["entity_id"] for l in r["lights"] if l["profile"] not in counts}
        return len(self._lights_really_on() - ignored)

    def _lights_really_on(self) -> set[str]:
        """Simulator lights that are on: those it turned on and those that are on
        without it (turned on manually, switch left on after a restart)."""
        active_lights = set(self.active_lights)
        for light in self.settings["lights"]:
            if not light.get("enabled"):
                continue
            state = self.hass.states.get(light["entity_id"])
            if state is not None and state.state == "on":
                active_lights.add(light["entity_id"])
        return active_lights

    def _draw_brightness(self, light: dict) -> int | None:
        """Random brightness in percent, None if not wanted or if the light cannot be dimmed."""
        if not light.get("random_brightness"):
            return None
        state = self.hass.states.get(light["entity_id"])
        modes = state.attributes.get("supported_color_modes") if state else None
        if not set(modes or []) - {"onoff", "unknown"}:
            return None
        return logic.draw_between(light["brightness_min"], light["brightness_max"], self.rng)

    async def _turn_on(self, light: dict, duration: int) -> None:
        rhythm_cfg = self.settings["rhythm"]
        entity_id = light["entity_id"]
        brightness = self._draw_brightness(light)
        data = {"entity_id": entity_id}
        if brightness is not None:
            data["brightness_pct"] = brightness
        await self._call_service("light", "turn_on", data)
        wait_s = int(rhythm_cfg.get("confirmation_s", 15))
        for _ in range(wait_s * 2):
            state = self.hass.states.get(entity_id)
            if state is not None and state.state == "on":
                break
            await asyncio.sleep(0.5)
        else:
            gap = int(rhythm_cfg.get("cooldown_min", 30))
            self.failures[entity_id] = dt_util.now().timestamp() + gap * 60
            if entity_id in self.plan:
                self.plan[entity_id]["at"] = self.failures[entity_id]
            self._record(f"{light['name']}: no response, light set aside for {gap} min")
            return
        end = dt_util.now().timestamp() + duration * 60
        self.active_lights[entity_id] = end
        self._run_started(entity_id)
        self._lit_noted.discard(entity_id)
        self._schedule_turn_off(entity_id, end)
        await self._run_action(light.get("on_action"))
        level = f" at {brightness} %" if brightness is not None else ""
        self._record(f"{light['name']}: on for {duration} min{level}")

    def _run_started(self, entity_id: str) -> None:
        """Remember since when the simulator has this light on (History tab)."""
        runs = self.runs.setdefault(entity_id, [])
        if not runs or runs[-1][1] is not None:
            runs.append([dt_util.now().timestamp(), None])

    def _run_ended(self, entity_id: str) -> None:
        now = dt_util.now().timestamp()
        runs = self.runs.get(entity_id)
        if runs and runs[-1][1] is None:
            runs[-1][1] = now
        oldest = now - (HISTORY_HOURS + 1) * 3600
        kept = {e: [r for r in rs if r[1] is None or r[1] >= oldest] for e, rs in self.runs.items()}
        self.runs = {e: rs for e, rs in kept.items() if rs}

    async def _turn_off(self, entity_id: str, record: bool = True) -> None:
        self.active_lights.pop(entity_id, None)
        if cancel := self._timers.pop(entity_id, None):
            cancel()
        light = self.light_by_entity(entity_id)
        await self._call_service("light", "turn_off", {"entity_id": entity_id})
        self._run_ended(entity_id)
        if light:
            await self._run_action(light.get("off_action"))
            self._plan_pause(light)
        if record:
            self._record(f"{light['name'] if light else entity_id}: turned off")

    async def _turn_off_lit_rooms(self) -> None:
        for entity_id in list(self.active_lights):
            light = self.light_by_entity(entity_id)
            if not light or not light.get("turn_off_if_lit"):
                continue
            lux = self._lux_value(light.get("sensor"))
            if lux is not None and lux >= float(light.get("threshold", 50)):
                await self._turn_off(entity_id, record=False)
                self._record(f"{light['name']}: turned off early, room lit ({lux:.0f} lx)")

    def _schedule_turn_off(self, entity_id: str, end: float) -> None:
        if cancel := self._timers.pop(entity_id, None):
            cancel()

        @callback
        def _on_due(_now: datetime) -> None:
            self._timers.pop(entity_id, None)
            self.hass.async_create_task(self._light_due(entity_id))

        self._timers[entity_id] = async_track_point_in_utc_time(
            self.hass, _on_due, dt_util.utc_from_timestamp(end)
        )

    async def _light_due(self, entity_id: str) -> None:
        async with self.lock:
            if entity_id in self.active_lights:
                await self._turn_off_or_replace(entity_id)
                self._save()
        self._notify()

    async def _turn_off_or_replace(self, entity_id: str) -> None:
        """The on time of a light is over: make sure that the minimum number of lights stays on."""
        r = self.settings
        now = dt_util.now()
        light = self.light_by_entity(entity_id)
        others = self._number_on(r) - (1 if light and light.get("enabled") and self._is_on(entity_id) else 0)
        if not self.active or not light or others >= self._minimum(r):
            await self._turn_off(entity_id)
            return
        substitutes = self._substitutes(now, r)
        if substitutes and self._counted_lights(r) >= int(r["rhythm"].get("max_simultaneous", 1)):
            # The maximum is reached: make room first
            await self._turn_off(entity_id)
            await self._turn_on_substitute([s for s in substitutes if s[0]["entity_id"] != entity_id])
        elif (substitutes and await self._turn_on_substitute(substitutes)) or not self._keep_on(light, now, r):
            await self._turn_off(entity_id)

    async def _stop_simulation(self) -> None:
        returning = self.mode == MODE_AUTO and not self.empty
        night = (state := self.hass.states.get("sun.sun")) is not None and state.state == "below_horizon"
        kept = []
        for entity_id in list(self.active_lights):
            light = self.light_by_entity(entity_id)
            if returning and night and light and light.get("keep_on_return"):
                self.active_lights.pop(entity_id, None)
                if cancel := self._timers.pop(entity_id, None):
                    cancel()
                self._run_ended(entity_id)
                kept.append(light["name"])
            else:
                await self._turn_off(entity_id, record=False)
        self.plan.clear()
        self._lit_noted.clear()
        if returning:
            text = "Back home: simulator lights turned off"
            if kept:
                text += " except " + ", ".join(kept)
        else:
            text = "Simulation stopped"
        self._record(text)

    async def _run_action(self, entity_id: str | None) -> None:
        if not entity_id:
            return
        domain = entity_id.split(".", 1)[0]
        service = "trigger" if domain == "automation" else "turn_on"
        await self._call_service(domain, service, {"entity_id": entity_id})

    async def _call_service(self, domain: str, service: str, data: dict) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001 — a faulty light must not block the engine
            _LOGGER.warning("Lights Simulator: %s.%s %s failed: %s", domain, service, data, err)

    # ------------------------------------------------------------ mode, log

    async def async_change_mode(self, mode: str) -> None:
        """Change the mode (Off, Auto, Forced)."""
        self.mode = mode
        await self.async_evaluate()

    async def async_test_light(self, light_id: str) -> None:
        """Turn a light on for 2 minutes to check that it responds (Test button of the panel)."""
        light = self.light(light_id)
        if not light:
            return
        async with self.lock:
            await self._turn_on(light, 2)
            self._save()
        self._notify()

    def _record(self, text: str) -> None:
        self.log.insert(0, {"t": dt_util.now().isoformat(), "text": text})
        del self.log[LOG_MAX:]

    # ------------------------------------------------------------- backups

    def export(self) -> dict:
        """Full configuration, ready to download."""
        return {
            "format": BACKUP_FORMAT,
            "integration": DOMAIN,
            "version": VERSION,
            "date": dt_util.now().isoformat(),
            "settings": self.settings,
        }

    async def async_create_backup(self, name: str | None = None) -> dict:
        """Keep a copy of the current settings in Home Assistant."""
        now = dt_util.now()
        backup = {
            "id": now.strftime("%Y%m%d%H%M%S%f"),
            "name": (name or "").strip() or f"Backup of {now.strftime('%d/%m/%Y %H:%M')}",
            "date": now.isoformat(),
            "version": VERSION,
            "settings": self.settings,
        }
        self.backups.insert(0, backup)
        del self.backups[BACKUPS_MAX:]
        await self._save_now()
        self._notify()
        return backup

    async def async_delete_backup(self, backup_id: str) -> None:
        """Delete a backup."""
        self.backups = [s for s in self.backups if s["id"] != backup_id]
        await self._save_now()
        self._notify()

    async def async_restore(self, settings: dict, origin: str) -> None:
        """Replace the configuration (backup or imported file) after making a safety copy."""
        await self.async_create_backup(f"Before {origin}")
        clean = normalize_settings(settings)
        # The entities of lights that disappear are removed.
        kept = {l["id"] for l in clean.get("lights", [])}
        registry = er.async_get(self.hass)
        prefix = f"{self.entry.entry_id}_light_"
        for reg_entry in er.async_entries_for_config_entry(registry, self.entry.entry_id):
            if reg_entry.unique_id.startswith(prefix):
                light_id = reg_entry.unique_id[len(prefix):].rsplit("_", 1)[0]
                if light_id not in kept:
                    registry.async_remove(reg_entry.entity_id)
        self._record(f"Configuration restored ({origin})")
        await self.async_update_settings(clean, reload=True)

    # ------------------------------------------------------------- persistence

    def _data(self) -> dict:
        return {
            "mode": self.mode,
            "active_lights": self.active_lights,
            "failures": self.failures,
            "ends": self.ends,
            "morning_offsets": self.morning_offsets,
            "lux_evening": self.lux_evening,
            "lux_morning": self.lux_morning,
            "lux_below_since": self.lux_below_since,
            "log": self.log,
            "runs": self.runs,
            "started_at": self.started_at,
            "plan": self.plan,
            "empty": self.empty,
            "away_since": self.away_since,
            "active": self.active,
            "backups": self.backups,
        }

    def _save(self) -> None:
        self.store.async_delay_save(self._data, 5)

    async def _save_now(self) -> None:
        await self.store.async_save(self._data())

    def _notify(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(self.entry.entry_id))

    # ------------------------------------------------------------ display

    def state_text(self) -> str:
        """Readable state."""
        if self.mode == MODE_OFF:
            return "Off"
        if self.active:
            return "Running"
        if self.mode == MODE_AUTO and self.in_window and not self.empty:
            return "Standby (house occupied)"
        return "Waiting for time window"

    def start_text(self) -> str:
        """Actual or planned start time."""
        if self.mode == MODE_OFF:
            return "Simulator off"
        if self.active and self.started_at:
            return "Started at " + dt_util.as_local(dt_util.utc_from_timestamp(self.started_at)).strftime("%H:%M")
        if self.in_window:
            return "As soon as the house is empty"
        next_at = self.next_start()
        if next_at is None:
            return "No start planned"
        moment, morning, lux_text = next_at
        suffix = " " + self.auto_condition() if self.mode == MODE_AUTO else ""
        day = self._day_label(moment.date())
        if lux_text:
            return f"Planned {day}{lux_text}{suffix}".replace("  ", " ")
        return f"Planned {day}at {moment.strftime('%H:%M')}{' (morning)' if morning else ''}{suffix}"

    @staticmethod
    def _day_label(day: date) -> str:
        """Empty for today, otherwise "tomorrow " or the name of the day."""
        gap = (day - dt_util.now().date()).days
        return "" if gap == 0 else ("tomorrow " if gap == 1 else DAY_NAMES[day.weekday()] + " ")

    def next_morning_text(self) -> str | None:
        """Next drawn morning start, for example "tomorrow 06:52"."""
        morning = self.settings["morning"]
        if not morning.get("active"):
            return None
        now = dt_util.now()
        for d in range(8):
            day = now.date() + timedelta(days=d)
            if logic.day_selected(morning.get("days"), day) and (start := self.morning_start(day)) > now:
                return self._day_label(day) + start.strftime("%H:%M")
        return None

    def next_start(self) -> tuple[datetime, bool, str | None] | None:
        """Next session start: (moment, is_morning, text if it depends on brightness)."""
        r = self.settings
        now = dt_util.now()
        candidates: list[tuple[datetime, bool, str | None]] = []
        for kind in ("evening", "morning"):
            for d in range(8):
                day = now.date() + timedelta(days=d)
                window = self._window(kind, day, r)
                if window is None:
                    continue
                found: list[tuple[datetime, bool, str | None]] = []
                if window[0] is None and now < window[1] and self.evening_start(day)[1] == BOUNDARY_LUX:
                    not_before = logic.at_time(
                        day, r["evening"].get("lux_not_before"), dt_util.get_default_time_zone(), "16:00"
                    )
                    threshold = r["evening"].get("lux_threshold", 30)
                    found.append((max(not_before, now), False,
                                  f"as soon as brightness drops below {threshold} lx (not before {not_before.strftime('%H:%M')})"))
                for period in [window] + [self._period(p, kind, day, r) for p in self._used_profiles(r)]:
                    if period and period[0] is not None and now < period[1]:
                        found.append((max(period[0], now), kind == "morning", None))
                if found:
                    candidates += found
                    break
        return min(candidates, key=lambda c: c[0]) if candidates else None

    def next_action_text(self) -> str | None:
        """Time of the next planned switching, on or off."""
        if not self.active:
            return None
        now = dt_util.now().timestamp()
        times = list(self.active_lights.values())
        times += [
            p["at"] for e, p in self.plan.items()
            if e not in self.active_lights and p["at"] < p.get("end", 0)
        ]
        if not times:
            return None
        return dt_util.as_local(dt_util.utc_from_timestamp(max(now, min(times)))).strftime("%H:%M")

    def profile_preview(self, profile: dict) -> dict[str, str]:
        """Current or next period of a profile in the evening and in the morning, in plain words."""
        r = self.settings
        now = dt_util.now()
        res = {}
        for kind in ("evening", "morning"):
            if profile[kind]["mode"] == PERIOD_OFF:
                res[kind] = "Off"
                continue
            res[kind] = f"No {kind} window"
            for d in range(-1, 8):
                day = now.date() + timedelta(days=d)
                window = self._window(kind, day, r)
                if window is None:
                    continue
                period = self._period(profile, kind, day, r)
                if (period or window)[1] <= now:
                    continue
                label = "Today" if d == 0 else (self._day_label(day).strip() or "Today").capitalize()
                if period is None:
                    res[kind] = f"{label}: not active (start is after end)"
                elif period[0] is None:
                    res[kind] = f"{label}: from sufficient darkness until {period[1].strftime('%H:%M')}"
                else:
                    res[kind] = f"{label} {period[0].strftime('%H:%M')}–{period[1].strftime('%H:%M')}"
                break
        return res

    def lit_lights(self) -> list[dict]:
        """Lights turned on by the simulator, with the remaining time."""
        now = dt_util.now().timestamp()
        res = []
        for entity_id, end in sorted(self.active_lights.items(), key=lambda x: x[1]):
            light = self.light_by_entity(entity_id)
            res.append({
                "entity_id": entity_id,
                "name": light["name"] if light else entity_id,
                "remaining": max(0, int((end - now + 59) // 60)),
                "end": dt_util.utc_from_timestamp(end).isoformat(),
            })
        return res

    def lights_text(self) -> str:
        """For example "Kitchen · 20 min, Living room · 41 min" or "None"."""
        lights = self.lit_lights()
        return ", ".join(f"{l['name']} · {l['remaining']} min" for l in lights) if lights else "None"

    def sun_text(self, event: str) -> str:
        """Today's sunrise or sunset time, and tomorrow's once it has passed."""
        now = dt_util.now()
        today = self.sun(event, now.date())
        tomorrow = self.sun(event, now.date() + timedelta(days=1))
        if today is None:
            return "—"
        text = today.strftime("%H:%M")
        if now >= today and tomorrow is not None:
            text += " · tomorrow " + tomorrow.strftime("%H:%M")
        return text

    def snapshot(self) -> dict:
        """Everything the panel and the card display."""
        now = dt_util.now()
        evening_end = self._displayed_evening_end(now)
        return {
            "version": VERSION,
            "mode": self.mode,
            "active": self.active,
            "in_window": self.in_window,
            "empty": self.empty,
            "state": self.state_text(),
            "start": self.start_text(),
            "end_tonight": evening_end.strftime("%H:%M") if evening_end else None,
            "next_morning": self.next_morning_text(),
            "next_at": self.next_action_text(),
            "profiles": {str(p["id"]): self.profile_preview(p) for p in self.settings["profiles"]},
            "sunrise": self.sun_text(SUN_EVENT_SUNRISE),
            "sunset": self.sun_text(SUN_EVENT_SUNSET),
            "lit_lights": self.lit_lights(),
            "log": self.log,
            "failures": {e: dt_util.utc_from_timestamp(t).isoformat() for e, t in self.failures.items()},
        }

    def _displayed_evening_end(self, now: datetime) -> datetime | None:
        if self.session_type == "evening" and self.session_day:
            return self._evening_end(self.session_day)
        today = now.date()
        end = self._evening_end(today)
        return end if end > now else self._evening_end(today + timedelta(days=1))
