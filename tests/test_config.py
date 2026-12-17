"""Tests for configuration loading, validation, and TOML serialization."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from windowshift.config import (
    AppConfig,
    ConfigError,
    NotificationConfig,
    ScheduleConfig,
    load_config,
    render_toml,
    validate_config,
    write_config,
)


class ConfigTests(unittest.TestCase):
    def test_roundtrip_render_and_load(self) -> None:
        cfg = AppConfig(
            schedule=ScheduleConfig(
                timezone="America/Lima",
                mode="rolling",
                start_at="06:15",
                quiet_start="20:30",
                window_hours=5,
                buffer_minutes=10,
                fixed_times=("06:00", "11:10"),
                days=("mon", "wed", "fri"),
                grace_minutes=15,
                min_interval_minutes=280,
            )
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "config.toml"
            write_config(cfg, path)
            loaded = load_config(path)

        self.assertEqual(loaded.schedule, cfg.schedule)
        self.assertEqual(loaded.runtime, cfg.runtime)
        self.assertEqual(loaded.agy, cfg.agy)
        self.assertEqual(loaded.codex, cfg.codex)
        self.assertEqual(loaded.notifications, cfg.notifications)

    def test_invalid_timezone_raises(self) -> None:
        cfg = AppConfig(schedule=ScheduleConfig(timezone="Mars/Olympus"))
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_invalid_hhmm_raises(self) -> None:
        cfg = AppConfig(schedule=ScheduleConfig(start_at="25:00"))
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_invalid_weekday_raises(self) -> None:
        cfg = AppConfig(schedule=ScheduleConfig(days=("mon", "funday")))
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_fixed_mode_requires_times(self) -> None:
        cfg = AppConfig(schedule=ScheduleConfig(mode="fixed", fixed_times=()))
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_telegram_requires_chat_id(self) -> None:
        cfg = AppConfig(
            notifications=NotificationConfig(
                enabled=True,
                kind="telegram",
                url="https://api.telegram.org/botTOKEN/sendMessage",
                telegram_chat_id="",
            )
        )
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_missing_file_raises_config_error(self) -> None:
        with self.assertRaises(ConfigError):
            load_config("/nonexistent/windowshift/config.toml")

    def test_example_config_is_valid(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        loaded = load_config(repo_root / "config.example.toml")
        self.assertEqual(loaded.schedule.timezone, "America/Lima")
        self.assertEqual(loaded.schedule.mode, "rolling")
        self.assertTrue(loaded.agy.enabled)
        self.assertTrue(loaded.codex.enabled)

    def test_render_toml_escapes_quotes(self) -> None:
        cfg = AppConfig()
        cfg = replace(cfg, runtime=replace(cfg.runtime, prompt='Say "OK"'))
        text = render_toml(cfg)
        self.assertIn(r'prompt = "Say \"OK\""', text)


if __name__ == "__main__":
    unittest.main()
