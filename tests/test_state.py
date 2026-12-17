"""Tests for atomic state storage, history capping, and pruning."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from windowshift.state import MAX_HISTORY_ITEMS, StateData, StateStore


class StateStoreTests(unittest.TestCase):
    def test_save_load_and_record_run(self) -> None:
        tz = ZoneInfo("America/Lima")
        now = datetime(2026, 12, 17, 6, 0, tzinfo=tz)

        with tempfile.TemporaryDirectory() as tmpdir:
            store = StateStore(Path(tmpdir) / "nested" / "state.json")
            with store.locked():
                state = store.load()
                state.record_run(
                    provider="agy",
                    now=now,
                    ok=True,
                    duration_ms=420,
                    exit_code=0,
                    window_hours=5,
                    slot_id="2026-12-17T06:00-05:00|agy",
                    output_preview="OK",
                )
                store.save(state)

            reloaded = store.load()
            self.assertIn("2026-12-17T06:00-05:00|agy", reloaded.fired_slots)
            p = reloaded.providers["agy"]
            self.assertTrue(p.last_ok)
            self.assertEqual(p.consecutive_failures, 0)
            self.assertEqual(p.estimated_reset_at, (now + timedelta(hours=5)).isoformat(timespec="seconds"))

    def test_dry_run_does_not_mark_slot_fired(self) -> None:
        tz = ZoneInfo("UTC")
        now = datetime(2026, 12, 17, 6, 0, tzinfo=tz)
        state = StateData()
        state.record_run(
            provider="codex",
            now=now,
            ok=True,
            duration_ms=0,
            exit_code=0,
            window_hours=5,
            slot_id="slot-1",
            dry_run=True,
        )
        self.assertEqual(state.fired_slots, {})
        self.assertEqual(state.providers, {})
        self.assertEqual(len(state.history), 1)

    def test_failure_increments_consecutive_counter_and_prunes_old_slots(self) -> None:
        tz = ZoneInfo("UTC")
        now = datetime(2026, 12, 17, 6, 0, tzinfo=tz)
        old_ts = (now - timedelta(days=45)).isoformat()
        state = StateData(fired_slots={"old-slot": old_ts, "recent-slot": now.isoformat()})

        for _ in range(MAX_HISTORY_ITEMS + 10):
            state.record_run(
                provider="codex",
                now=now,
                ok=False,
                duration_ms=100,
                exit_code=1,
                window_hours=5,
                error="auth expired",
            )

        self.assertEqual(len(state.history), MAX_HISTORY_ITEMS)
        self.assertEqual(state.providers["codex"].consecutive_failures, MAX_HISTORY_ITEMS + 10)
        self.assertNotIn("old-slot", state.fired_slots)
        self.assertIn("recent-slot", state.fired_slots)


if __name__ == "__main__":
    unittest.main()
