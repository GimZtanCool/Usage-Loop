"""Google Antigravity (agy) provider adapter."""

from __future__ import annotations

from pathlib import Path

from windowshift.config import AgyProviderConfig
from windowshift.providers.base import (
    DoctorReport,
    PingResult,
    probe_command,
    resolve_binary,
    run_isolated_ping,
)


class AgyProvider:
    name = "agy"

    def __init__(self, config: AgyProviderConfig) -> None:
        self.config = config
        self.enabled = config.enabled

    def build_command(self, *, prompt: str, timeout_seconds: int, workdir: Path) -> list[str]:
        # `workdir` is passed as `cwd` by `run_isolated_ping` so AGY opens an empty workspace
        # instead of scanning or indexing a real codebase.
        _ = workdir
        cmd = [
            self.config.binary,
            "-p",
            prompt,
            "--disable-slash-commands",
            "--sandbox",
            "--output-format",
            "text",
            "--print-timeout",
            f"{timeout_seconds}s",
        ]
        if self.config.effort:
            cmd.extend(["--effort", self.config.effort])
        if self.config.model:
            cmd.extend(["--model", self.config.model])
        if self.config.extra_args:
            cmd.extend(self.config.extra_args)
        return cmd

    def ping(
        self,
        *,
        prompt: str,
        timeout_seconds: int,
        dry_run: bool = False,
    ) -> PingResult:
        return run_isolated_ping(
            provider=self.name,
            build_cmd=self.build_command,
            prompt=prompt,
            timeout_seconds=timeout_seconds,
            dry_run=dry_run,
        )

    def doctor(self) -> DoctorReport:
        binary_path = resolve_binary(self.config.binary)
        if not binary_path:
            return DoctorReport(
                provider=self.name,
                enabled=self.enabled,
                binary=self.config.binary,
                binary_path=None,
                version=None,
                auth_status="missing binary",
                ok=not self.enabled,
                notes=("Install Antigravity CLI from https://antigravity.google/cli/install.sh",),
            )

        rc, out, err = probe_command([binary_path, "--version"])
        version = (out or err).splitlines()[0].strip() if (out or err) else None
        notes = (
            "Run `windowshift ping --provider agy` once to verify live OAuth session.",
        )
        return DoctorReport(
            provider=self.name,
            enabled=self.enabled,
            binary=self.config.binary,
            binary_path=binary_path,
            version=version if rc == 0 else None,
            auth_status="verified on live ping (no non-interactive status flag)",
            ok=rc == 0,
            notes=notes,
        )
