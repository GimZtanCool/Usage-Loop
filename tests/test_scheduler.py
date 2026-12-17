"""Tests for timezone-aware fixed/rolling scheduling and guardrails."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from windowshift.config import ScheduleConfig
from windowshift.scheduler import (
    compute_daily_slots,
    evaluate_trigger,
    find_due_slot,
    next_scheduled_slot,
    slot_key,
)
from windowshift.state import ProviderState, StateData


class SchedulerTests(unittest.TestCase):
    def test_rolling_daytime_slots(self) -> None:
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="rolling",
            start_at="06:00",
            quiet_start="21:00",
            window_hours=5,
            buffer_minutes=5,
            days=("mon", "tue", "wed", "thu", "fri"),
        )
        # 2026-12-17 is a Thursday
        slots = compute_daily_slots(sched, date(2026, 12, 17))
        self.assertEqual([s.strftime("%H:%M") for s in slots], ["06:00", "11:05", "16:10"])

    def test_rolling_overnight_slots(self) -> None:
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="rolling",
            start_at="22:00",
            quiet_start="06:00",
            window_hours=5,
            buffer_minutes=5,
            days=("thu",),
        )
        slots = compute_daily_slots(sched, date(2026, 12, 17))
        self.assertEqual(
            [s.strftime("%Y-%m-%d %H:%M") for s in slots],
            ["2026-12-17 22:00", "2026-12-18 03:05"],
        )

    def test_fixed_mode_sorts_and_deduplicates(self) -> None:
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="fixed",
            fixed_times=("16:00", "06:00", "06:00", "11:05"),
            days=("thu",),
        )
        slots = compute_daily_slots(sched, date(2026, 12, 17))
        self.assertEqual([s.strftime("%H:%M") for s in slots], ["06:00", "11:05", "16:00"])

    def test_inactive_weekday_returns_empty(self) -> None:
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="rolling",
            days=("mon", "tue", "wed", "thu", "fri"),
        )
        # 2026-12-19 is a Saturday
        self.assertEqual(compute_daily_slots(sched, date(2026, 12, 19)), [])

    def test_dst_spring_forward_keeps_exact_five_hour_interval(self) -> None:
        # 2026-03-08 is US DST spring-forward day (02:00 -> 03:00 in America/New_York)
        sched = ScheduleConfig(
            timezone="America/New_York",
            mode="rolling",
            start_at="01:00",
            quiet_start="14:00",
            window_hours=5,
            buffer_minutes=5,
            days=("sun",),
        )
        slots = compute_daily_slots(sched, date(2026, 3, 8))
        # 01:00 EST + 5h05m = 07:05 EDT (skips missing 02:00 hour) + 5h05m = 12:10 EDT (< 14:00)
        self.assertEqual([s.strftime("%H:%M") for s in slots], ["01:00", "07:05", "12:10"])
        delta = slots[1].astimezone(ZoneInfo("UTC")) - slots[0].astimezone(ZoneInfo("UTC"))
        self.assertEqual(delta, timedelta(hours=5, minutes=5))

    def test_grace_window_handles_midnight_boundary(self) -> None:
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="fixed",
            fixed_times=("23:55",),
            days=("thu",),
            grace_minutes=10,
        )
        tz = ZoneInfo("America/Lima")
        # Friday 00:03 is 8 minutes after Thursday 23:55 -> still within 10m grace
        now = datetime(2026, 12, 18, 0, 3, tzinfo=tz)
        due = find_due_slot(sched, now)
        self.assertIsNotNone(due)
        assert due is not None
        self.assertEqual(due.strftime("%Y-%m-%d %H:%M"), "2026-12-17 23:55")

    def test_next_scheduled_slot_skips_weekend(self) -> None:
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="rolling",
            start_at="06:00",
            quiet_start="21:00",
            days=("mon", "tue", "wed", "thu", "fri"),
        )
        tz = ZoneInfo("America/Lima")
        friday_evening = datetime(2026, 12, 18, 22, 0, tzinfo=tz)
        nxt = next_scheduled_slot(sched, friday_evening)
        self.assertIsNotNone(nxt)
        assert nxt is not None
        self.assertEqual(nxt.strftime("%Y-%m-%d %H:%M"), "2026-12-21 06:00")

    def test_evaluate_trigger_guardrails(self) -> None:
        tz = ZoneInfo("America/Lima")
        sched = ScheduleConfig(
            timezone="America/Lima",
            mode="fixed",
            fixed_times=("06:00",),
            days=("thu",),
            grace_minutes=10,
            min_interval_minutes=290,
        )
        now = datetime(2026, 12, 17, 6, 2, tzinfo=tz)
        slot = datetime(2026, 12, 17, 6, 0, tzinfo=tz)

        # 1. Fresh state -> fires
        fresh = StateData()
        dec = evaluate_trigger(sched, now, "agy", fresh)
        self.assertTrue(dec.should_fire)
        self.assertEqual(dec.slot_key, slot_key(slot, "agy"))

        # 2. Paused -> skipped
        paused = StateData(paused=True)
        self.assertFalse(evaluate_trigger(sched, now, "agy", paused).should_fire)

        # 3. Already fired slot -> skipped
        fired = StateData(fired_slots={slot_key(slot, "agy"): now.isoformat()})
        dec_fired = evaluate_trigger(sched, now, "agy", fired)
        self.assertFalse(dec_fired.should_fire)
        self.assertIn("already fired", dec_fired.reason)

        # 4. Recent manual ping within min_interval_minutes -> skipped
        recent_ok = StateData(
            providers={
                "agy": ProviderState(
                    last_success_at=(now - timedelta(hours=2)).isoformat(),
                    last_ok=True,
                )
            }
        )
        dec_guard = evaluate_trigger(sched, now, "agy", recent_ok)
        self.assertFalse(dec_guard.should_fire)
        self.assertIn("min_interval", dec_guard.reason)


if __name__ == "__main__":
    unittest.main()
