"""Tests for AGY and Codex provider adapters and webhook notifications."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from windowshift.config import AgyProviderConfig, CodexProviderConfig, NotificationConfig
from windowshift.notify import send_notification
from windowshift.providers.agy import AgyProvider
from windowshift.providers.codex import CodexProvider


class ProviderTests(unittest.TestCase):
    def test_agy_command_flags(self) -> None:
        provider = AgyProvider(
            AgyProviderConfig(
                enabled=True,
                binary="agy",
                model="gemini-flash",
                effort="low",
                extra_args=("--no-color",),
            )
        )
        cmd = provider.build_command(
            prompt="Reply with OK.",
            timeout_seconds=45,
            workdir=Path("/tmp/empty"),
        )
        self.assertEqual(cmd[:3], ["agy", "-p", "Reply with OK."])
        self.assertIn("--disable-slash-commands", cmd)
        self.assertIn("--sandbox", cmd)
        self.assertIn("--effort", cmd)
        self.assertIn("low", cmd)
        self.assertIn("--model", cmd)
        self.assertIn("gemini-flash", cmd)
        self.assertIn("45s", cmd)
        self.assertEqual(cmd[-1], "--no-color")

    def test_codex_command_flags(self) -> None:
        provider = CodexProvider(
            CodexProviderConfig(
                enabled=True,
                binary="codex",
                model="o4-mini",
                reasoning_effort="low",
            )
        )
        cmd = provider.build_command(
            prompt="Reply with OK.",
            timeout_seconds=45,
            workdir=Path("/tmp/empty"),
        )
        self.assertEqual(cmd[:2], ["codex", "exec"])
        self.assertIn("--cd", cmd)
        self.assertIn("/tmp/empty", cmd)
        self.assertIn("--skip-git-repo-check", cmd)
        self.assertIn("--ephemeral", cmd)
        self.assertIn("--ignore-user-config", cmd)
        self.assertIn("--sandbox", cmd)
        self.assertIn("read-only", cmd)
        self.assertIn("-m", cmd)
        self.assertIn("o4-mini", cmd)
        self.assertIn('model_reasoning_effort="low"', cmd)
        self.assertEqual(cmd[-1], "Reply with OK.")

    @patch("windowshift.providers.base.subprocess.run")
    def test_dry_run_never_spawns_subprocess(self, mock_run: MagicMock) -> None:
        provider = AgyProvider(AgyProviderConfig())
        res = provider.ping(prompt="OK", timeout_seconds=30, dry_run=True)
        self.assertTrue(res.ok)
        self.assertTrue(res.dry_run)
        mock_run.assert_not_called()

    @patch("windowshift.providers.base.subprocess.run")
    def test_ping_runs_in_isolated_empty_dir(self, mock_run: MagicMock) -> None:
        observed_cwd: list[Path] = []

        def fake_run(cmd, **kwargs):
            cwd = Path(kwargs["cwd"])
            observed_cwd.append(cwd)
            self.assertTrue(cwd.is_dir())
            self.assertEqual(list(cwd.iterdir()), [])
            self.assertFalse(kwargs["shell"])
            return subprocess.CompletedProcess(cmd, 0, stdout="OK\n", stderr="")

        mock_run.side_effect = fake_run
        provider = CodexProvider(CodexProviderConfig())
        res = provider.ping(prompt="Reply with OK.", timeout_seconds=30)
        self.assertTrue(res.ok)
        self.assertEqual(res.output, "OK")
        # Isolated temp directory must be cleaned up after ping finishes
        self.assertFalse(observed_cwd[0].exists())

    @patch("windowshift.providers.base.subprocess.run")
    def test_ping_handles_timeout_and_failure(self, mock_run: MagicMock) -> None:
        mock_run.side_effect = subprocess.TimeoutExpired(cmd=["agy"], timeout=10)
        provider = AgyProvider(AgyProviderConfig())
        res = provider.ping(prompt="OK", timeout_seconds=10)
        self.assertFalse(res.ok)
        self.assertEqual(res.exit_code, 124)
        self.assertIn("Timed out", res.error)

    @patch("windowshift.notify.urllib.request.urlopen")
    def test_notifications_respect_policy_and_send(self, mock_urlopen: MagicMock) -> None:
        resp = MagicMock()
        resp.status = 200
        mock_urlopen.return_value.__enter__.return_value = resp

        cfg = NotificationConfig(
            enabled=True,
            kind="ntfy",
            url="https://ntfy.sh/example-topic",
            notify_on_success=False,
            notify_on_failure=True,
        )
        ok_skip, reason = send_notification(cfg, title="t", message="m", ok=True)
        self.assertTrue(ok_skip)
        self.assertIn("disabled", reason)
        mock_urlopen.assert_not_called()

        ok_sent, reason_fail = send_notification(cfg, title="t", message="m", ok=False)
        self.assertTrue(ok_sent)
        self.assertIn("200", reason_fail)
        mock_urlopen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
