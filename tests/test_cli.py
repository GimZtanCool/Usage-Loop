"""End-to-end CLI tests (with all provider executions mocked)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from windowshift.cli import main
from windowshift.providers.base import PingResult


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


class CliTests(unittest.TestCase):
    def test_init_schedule_status_pause_resume_and_tick_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / "config.toml"
            state_path = Path(tmpdir) / "state.json"

            # 1. Init
            code, out = _run_cli(
                [
                    "init",
                    "--config",
                    str(cfg_path),
                    "--tz",
                    "America/Lima",
                    "--start",
                    "06:00",
                    "--quiet-start",
                    "21:00",
                    "--days",
                    "mon,tue,wed,thu,fri",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue(cfg_path.is_file())
            self.assertIn("America/Lima", out)

            # Point state_file inside tmpdir so test doesn't touch ~/.local
            text = cfg_path.read_text(encoding="utf-8").replace(
                "~/.local/state/windowshift/state.json",
                str(state_path),
            )
            cfg_path.write_text(text, encoding="utf-8")

            # 2. Update schedule start time
            code, out = _run_cli(
                ["schedule", "--config", str(cfg_path), "--start", "05:30"]
            )
            self.assertEqual(code, 0)
            self.assertIn("05:30", out)

            # 3. Status JSON
            code, out = _run_cli(
                [
                    "status",
                    "--config",
                    str(cfg_path),
                    "--now",
                    "2026-12-17T05:32:00-05:00",
                    "--json",
                ]
            )
            self.assertEqual(code, 0)
            parsed = json.loads(out)
            self.assertEqual(parsed["today_slots"][0], "2026-12-17T05:30-05:00")
            self.assertEqual(parsed["due_slot"], "2026-12-17T05:30-05:00")

            # 4. Tick with mocked providers fires once, then deduplicates on 2nd tick
            fake_agy = PingResult("agy", True, 0, 120, ("agy",), output="OK")
            fake_codex = PingResult("codex", True, 0, 180, ("codex",), output="OK")

            with (
                patch("windowshift.providers.agy.AgyProvider.ping", return_value=fake_agy) as m_agy,
                patch("windowshift.providers.codex.CodexProvider.ping", return_value=fake_codex) as m_codex,
            ):
                code1, out1 = _run_cli(
                    ["tick", "--config", str(cfg_path), "--now", "2026-12-17T05:32:00-05:00"]
                )
                self.assertEqual(code1, 0)
                self.assertIn("agy: OK", out1)
                self.assertIn("codex: OK", out1)
                self.assertEqual(m_agy.call_count, 1)
                self.assertEqual(m_codex.call_count, 1)

                # Second tick 2 minutes later for the exact same slot must NOT re-fire
                code2, out2 = _run_cli(
                    [
                        "tick",
                        "--config",
                        str(cfg_path),
                        "--now",
                        "2026-12-17T05:34:00-05:00",
                        "--verbose",
                    ]
                )
                self.assertEqual(code2, 0)
                self.assertIn("slot already fired", out2)
                self.assertEqual(m_agy.call_count, 1)
                self.assertEqual(m_codex.call_count, 1)

            # 5. Pause & Resume
            code, _ = _run_cli(["pause", "--config", str(cfg_path)])
            self.assertEqual(code, 0)
            code, out = _run_cli(["status", "--config", str(cfg_path), "--json"])
            self.assertTrue(json.loads(out)["paused"])

            code, _ = _run_cli(["resume", "--config", str(cfg_path)])
            self.assertEqual(code, 0)
            code, out = _run_cli(["status", "--config", str(cfg_path), "--json"])
            self.assertFalse(json.loads(out)["paused"])

            # 6. Manual ping dry-run
            code, out = _run_cli(["ping", "--all", "--config", str(cfg_path), "--dry-run"])
            self.assertEqual(code, 0)
            self.assertIn("DRY-RUN", out)


if __name__ == "__main__":
    unittest.main()
