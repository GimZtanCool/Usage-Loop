"""OpenAI Codex CLI provider adapter."""

from __future__ import annotations

from pathlib import Path

from windowshift.config import CodexProviderConfig
from windowshift.providers.base import (
    DoctorReport,
    PingResult,
    probe_command,
    resolve_binary,
    run_isolated_ping,
)


class CodexProvider:
    name = "codex"

    def __init__(self, config: CodexProviderConfig) -> None:
        self.config = config
        self.enabled = config.enabled

    def build_command(self, *, prompt: str, timeout_seconds: int, workdir: Path) -> list[str]:
        _ = timeout_seconds
        cmd = [
            self.config.binary,
            "exec",
            "--cd",
            str(workdir),
            "--skip-git-repo-check",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--ignore-rules",
            "--color",
            "never",
        ]
        if self.config.ignore_user_config:
            cmd.append("--ignore-user-config")
        if self.config.model:
            cmd.extend(["-m", self.config.model])
        if self.config.reasoning_effort:
            cmd.extend(["-c", f'model_reasoning_effort="{self.config.reasoning_effort}"'])
        if self.config.extra_args:
            cmd.extend(self.config.extra_args)
        cmd.append(prompt)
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
                notes=("Install Codex CLI via `npm install -g @openai/codex`",),
            )

        rc_ver, out_ver, err_ver = probe_command([binary_path, "--version"])
        version = (out_ver or err_ver).splitlines()[0].strip() if (out_ver or err_ver) else None

        rc_auth, out_auth, err_auth = probe_command([binary_path, "login", "status"])
        auth_line = (out_auth or err_auth).splitlines()[-1].strip() if (out_auth or err_auth) else "unknown"
        if rc_auth != 0:
            notes = ("Run `codex login --device-auth` (headless) or `codex login` (local).",)
        else:
            notes = ()

        return DoctorReport(
            provider=self.name,
            enabled=self.enabled,
            binary=self.config.binary,
            binary_path=binary_path,
            version=version if rc_ver == 0 else None,
            auth_status=auth_line,
            ok=(rc_ver == 0 and rc_auth == 0) if self.enabled else True,
            notes=notes,
        )
