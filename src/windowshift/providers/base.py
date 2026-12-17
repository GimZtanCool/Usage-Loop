"""Provider adapter protocol and isolated subprocess runner."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class PingResult:
    provider: str
    ok: bool
    exit_code: int
    duration_ms: int
    command: tuple[str, ...]
    output: str = ""
    error: str = ""
    dry_run: bool = False


@dataclass(frozen=True)
class DoctorReport:
    provider: str
    enabled: bool
    binary: str
    binary_path: str | None
    version: str | None
    auth_status: str
    ok: bool
    notes: tuple[str, ...] = field(default_factory=tuple)


class ProviderAdapter(Protocol):
    name: str
    enabled: bool

    def build_command(self, *, prompt: str, timeout_seconds: int, workdir: Path) -> list[str]:
        """Construct the isolated minimal-token CLI command."""

    def ping(
        self,
        *,
        prompt: str,
        timeout_seconds: int,
        dry_run: bool = False,
    ) -> PingResult:
        """Execute (or dry-run) a minimal-token wake-up ping."""

    def doctor(self) -> DoctorReport:
        """Inspect binary installation, version, and read-only auth health."""


def resolve_binary(binary: str) -> str | None:
    """Locate a configured executable on PATH or by explicit filesystem path."""
    path_candidate = Path(binary).expanduser()
    if path_candidate.is_file():
        return str(path_candidate)
    return shutil.which(binary)


def probe_command(cmd: list[str], timeout_seconds: int = 10) -> tuple[int, str, str]:
    """Run a quick read-only probe command (such as --version or login status)."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)


def run_isolated_ping(
    *,
    provider: str,
    build_cmd: callable,
    prompt: str,
    timeout_seconds: int,
    dry_run: bool = False,
) -> PingResult:
    """Execute a provider CLI inside a freshly created empty temp directory."""
    if dry_run:
        preview_cmd = tuple(
            build_cmd(
                prompt=prompt,
                timeout_seconds=timeout_seconds,
                workdir=Path("/tmp/windowshift-isolated"),
            )
        )
        return PingResult(
            provider=provider,
            ok=True,
            exit_code=0,
            duration_ms=0,
            command=preview_cmd,
            output="[dry-run] skipped execution",
            dry_run=True,
        )

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"windowshift-{provider}-") as tmpdir:
        workdir = Path(tmpdir)
        cmd = build_cmd(prompt=prompt, timeout_seconds=timeout_seconds, workdir=workdir)
        try:
            proc = subprocess.run(
                cmd,
                cwd=workdir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                shell=False,
                check=False,
            )
            duration_ms = int((time.monotonic() - started) * 1000)
            stdout = proc.stdout.strip()
            stderr = proc.stderr.strip()
            ok = proc.returncode == 0
            raw_error = stderr or stdout or f"Exited with code {proc.returncode}"
            # Keep the tail of stderr/stdout on failure so startup banners do not hide the root cause.
            error_preview = "" if ok else raw_error[-360:]
            return PingResult(
                provider=provider,
                ok=ok,
                exit_code=proc.returncode,
                duration_ms=duration_ms,
                command=tuple(cmd),
                output=stdout[:240],
                error=error_preview,
            )
        except FileNotFoundError:
            duration_ms = int((time.monotonic() - started) * 1000)
            return PingResult(
                provider=provider,
                ok=False,
                exit_code=127,
                duration_ms=duration_ms,
                command=tuple(cmd),
                error=f"Binary not found: {cmd[0]}",
            )
        except subprocess.TimeoutExpired:
            duration_ms = int((time.monotonic() - started) * 1000)
            return PingResult(
                provider=provider,
                ok=False,
                exit_code=124,
                duration_ms=duration_ms,
                command=tuple(cmd),
                error=f"Timed out after {timeout_seconds}s",
            )
        except OSError as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            return PingResult(
                provider=provider,
                ok=False,
                exit_code=1,
                duration_ms=duration_ms,
                command=tuple(cmd),
                error=str(exc)[:300],
            )
