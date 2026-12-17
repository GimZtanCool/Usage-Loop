"""Pure timezone-aware scheduling logic for fixed and rolling 5-hour windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from windowshift.config import DAY_TO_WEEKDAY, ScheduleConfig
from windowshift.state import StateData


@dataclass(frozen=True)
class TriggerDecision:
    should_fire: bool
    reason: str
    slot: datetime | None = None
    slot_key: str | None = None


def parse_hhmm(value: str) -> time:
    hour_str, minute_str = value.split(":", 1)
    return time(hour=int(hour_str), minute=int(minute_str))


def slot_key(slot_dt: datetime, provider: str) -> str:
    """Create a deterministic deduplication key for a scheduled slot and provider."""
    return f"{slot_dt.isoformat(timespec='minutes')}|{provider}"


def compute_daily_slots(schedule: ScheduleConfig, day: date) -> list[datetime]:
    """Compute all trigger slots that start on `day` in the configured timezone."""
    allowed_weekdays = {DAY_TO_WEEKDAY[d] for d in schedule.days}
    if day.weekday() not in allowed_weekdays:
        return []

    tz = ZoneInfo(schedule.timezone)

    if schedule.mode == "fixed":
        slots: list[datetime] = []
        seen: set[datetime] = set()
        for raw_time in schedule.fixed_times:
            t = parse_hhmm(raw_time)
            dt = datetime.combine(day, t, tzinfo=tz)
            if dt not in seen:
                seen.add(dt)
                slots.append(dt)
        return sorted(slots)

    # Rolling mode: start at `start_at` and advance by `window_hours + buffer_minutes`
    # until `quiet_start` (supporting overnight quiet windows when quiet_start <= start_at).
    start_t = parse_hhmm(schedule.start_at)
    quiet_t = parse_hhmm(schedule.quiet_start)

    start_dt = datetime.combine(day, start_t, tzinfo=tz)
    quiet_day = day if quiet_t > start_t else day + timedelta(days=1)
    quiet_dt = datetime.combine(quiet_day, quiet_t, tzinfo=tz)

    step = timedelta(hours=schedule.window_hours, minutes=schedule.buffer_minutes)
    if step <= timedelta(0):
        return [start_dt]

    # Advance in UTC to guarantee exact elapsed durations across DST transitions,
    # then convert back to the configured local timezone.
    slots = []
    current_utc = start_dt.astimezone(ZoneInfo("UTC"))
    quiet_utc = quiet_dt.astimezone(ZoneInfo("UTC"))
    max_slots = 48  # Safety guard against pathological configs.

    while current_utc < quiet_utc and len(slots) < max_slots:
        slots.append(current_utc.astimezone(tz))
        current_utc += step

    return slots


def find_due_slot(schedule: ScheduleConfig, now: datetime) -> datetime | None:
    """Return the most recent slot where `slot <= now <= slot + grace_minutes`."""
    tz = ZoneInfo(schedule.timezone)
    local_now = now.astimezone(tz)
    grace = timedelta(minutes=schedule.grace_minutes)

    candidates: list[datetime] = []
    for day_offset in (-1, 0):
        target_day = local_now.date() + timedelta(days=day_offset)
        candidates.extend(compute_daily_slots(schedule, target_day))

    due = [s for s in candidates if s <= local_now <= (s + grace)]
    if not due:
        return None
    return max(due)


def next_scheduled_slot(schedule: ScheduleConfig, now: datetime) -> datetime | None:
    """Return the earliest future scheduled slot strictly after `now`."""
    tz = ZoneInfo(schedule.timezone)
    local_now = now.astimezone(tz)

    future: list[datetime] = []
    for day_offset in range(-1, 9):
        target_day = local_now.date() + timedelta(days=day_offset)
        for slot in compute_daily_slots(schedule, target_day):
            if slot > local_now:
                future.append(slot)
        if future:
            break

    return min(future) if future else None


def evaluate_trigger(
    schedule: ScheduleConfig,
    now: datetime,
    provider: str,
    state: StateData,
    due_slot: datetime | None = None,
) -> TriggerDecision:
    """Decide whether `provider` should fire right now given schedule and state."""
    tz = ZoneInfo(schedule.timezone)
    local_now = now.astimezone(tz)

    if state.paused:
        return TriggerDecision(should_fire=False, reason="scheduler is paused")

    slot = due_slot if due_slot is not None else find_due_slot(schedule, local_now)
    if slot is None:
        return TriggerDecision(should_fire=False, reason="no slot due")

    key = slot_key(slot, provider)
    if key in state.fired_slots:
        return TriggerDecision(
            should_fire=False,
            reason=f"slot already fired ({slot.strftime('%H:%M')})",
            slot=slot,
            slot_key=key,
        )

    p_state = state.providers.get(provider)
    if p_state and p_state.last_success_at and schedule.min_interval_minutes > 0:
        try:
            last_ok_dt = datetime.fromisoformat(p_state.last_success_at)
        except ValueError:
            last_ok_dt = None
        if last_ok_dt is not None:
            elapsed = local_now - last_ok_dt.astimezone(tz)
            min_gap = timedelta(minutes=schedule.min_interval_minutes)
            if elapsed < min_gap:
                remaining_mins = int((min_gap - elapsed).total_seconds() // 60) + 1
                return TriggerDecision(
                    should_fire=False,
                    reason=(
                        f"min_interval guard active ({remaining_mins}m remaining before next ping)"
                    ),
                    slot=slot,
                    slot_key=key,
                )

    return TriggerDecision(should_fire=True, reason="due", slot=slot, slot_key=key)
