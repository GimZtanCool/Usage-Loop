"""Atomic JSON state store with POSIX file locking (stdlib only)."""

from __future__ import annotations

import fcntl
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

MAX_HISTORY_ITEMS = 100
FIRED_SLOT_RETENTION_DAYS = 30


@dataclass
class ProviderState:
    last_success_at: str | None = None
    estimated_reset_at: str | None = None
    last_attempt_at: str | None = None
    last_ok: bool | None = None
    last_error: str | None = None
    consecutive_failures: int = 0


@dataclass
class RunRecord:
    timestamp: str
    provider: str
    slot: str | None
    ok: bool
    duration_ms: int
    exit_code: int
    output_preview: str = ""
    error: str = ""
    dry_run: bool = False


@dataclass
class StateData:
    paused: bool = False
    paused_at: str | None = None
    fired_slots: dict[str, str] = field(default_factory=dict)
    providers: dict[str, ProviderState] = field(default_factory=dict)
    history: list[RunRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "paused": self.paused,
            "paused_at": self.paused_at,
            "fired_slots": dict(self.fired_slots),
            "providers": {k: asdict(v) for k, v in self.providers.items()},
            "history": [asdict(item) for item in self.history],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> StateData:
        providers: dict[str, ProviderState] = {}
        for name, p_raw in raw.get("providers", {}).items():
            if isinstance(p_raw, dict):
                providers[name] = ProviderState(
                    last_success_at=p_raw.get("last_success_at"),
                    estimated_reset_at=p_raw.get("estimated_reset_at"),
                    last_attempt_at=p_raw.get("last_attempt_at"),
                    last_ok=p_raw.get("last_ok"),
                    last_error=p_raw.get("last_error"),
                    consecutive_failures=int(p_raw.get("consecutive_failures", 0)),
                )

        history: list[RunRecord] = []
        for item in raw.get("history", []):
            if isinstance(item, dict):
                history.append(
                    RunRecord(
                        timestamp=str(item.get("timestamp", "")),
                        provider=str(item.get("provider", "")),
                        slot=item.get("slot"),
                        ok=bool(item.get("ok", False)),
                        duration_ms=int(item.get("duration_ms", 0)),
                        exit_code=int(item.get("exit_code", 0)),
                        output_preview=str(item.get("output_preview", "")),
                        error=str(item.get("error", "")),
                        dry_run=bool(item.get("dry_run", False)),
                    )
                )

        fired_raw = raw.get("fired_slots", {})
        fired_slots = (
            {str(k): str(v) for k, v in fired_raw.items()}
            if isinstance(fired_raw, dict)
            else {}
        )

        return cls(
            paused=bool(raw.get("paused", False)),
            paused_at=raw.get("paused_at"),
            fired_slots=fired_slots,
            providers=providers,
            history=history,
        )

    def record_run(
        self,
        *,
        provider: str,
        now: datetime,
        ok: bool,
        duration_ms: int,
        exit_code: int,
        window_hours: int,
        slot_id: str | None = None,
        output_preview: str = "",
        error: str = "",
        dry_run: bool = False,
    ) -> None:
        iso_now = now.isoformat(timespec="seconds")
        record = RunRecord(
            timestamp=iso_now,
            provider=provider,
            slot=slot_id,
            ok=ok,
            duration_ms=duration_ms,
            exit_code=exit_code,
            output_preview=output_preview[:160],
            error=error[:240],
            dry_run=dry_run,
        )
        self.history.append(record)
        if len(self.history) > MAX_HISTORY_ITEMS:
            self.history = self.history[-MAX_HISTORY_ITEMS:]

        if dry_run:
            return

        p_state = self.providers.setdefault(provider, ProviderState())
        p_state.last_attempt_at = iso_now
        p_state.last_ok = ok
        if ok:
            p_state.last_success_at = iso_now
            p_state.estimated_reset_at = (now + timedelta(hours=window_hours)).isoformat(
                timespec="seconds"
            )
            p_state.last_error = None
            p_state.consecutive_failures = 0
            if slot_id:
                self.fired_slots[slot_id] = iso_now
        else:
            p_state.last_error = error[:240] or f"exit_code={exit_code}"
            p_state.consecutive_failures += 1

        self.prune(now)

    def prune(self, now: datetime) -> None:
        cutoff = now.astimezone(UTC) - timedelta(days=FIRED_SLOT_RETENTION_DAYS)
        kept: dict[str, str] = {}
        for key, fired_at in self.fired_slots.items():
            try:
                dt = datetime.fromisoformat(fired_at).astimezone(UTC)
            except ValueError:
                continue
            if dt >= cutoff:
                kept[key] = fired_at
        self.fired_slots = kept


class StateStore:
    """Manages locked, atomic reads and writes for StateData."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock_path = path.with_suffix(path.suffix + ".lock")

    def _ensure_dir(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass

    @contextmanager
    def locked(self) -> Iterator[None]:
        self._ensure_dir()
        with self.lock_path.open("a+", encoding="utf-8") as lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def load(self) -> StateData:
        if not self.path.is_file():
            return StateData()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return StateData()
        if not isinstance(raw, dict):
            return StateData()
        return StateData.from_dict(raw)

    def save(self, state: StateData) -> None:
        self._ensure_dir()
        tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        payload = json.dumps(state.to_dict(), indent=2, sort_keys=True) + "\n"
        tmp_path.write_text(payload, encoding="utf-8")
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, self.path)
