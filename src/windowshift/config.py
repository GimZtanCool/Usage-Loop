"""Configuration loading, validation, and TOML rendering (stdlib only)."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VALID_DAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_TO_WEEKDAY: dict[str, int] = {day: idx for idx, day in enumerate(VALID_DAYS)}
VALID_MODES: tuple[str, ...] = ("rolling", "fixed")
VALID_AGY_EFFORTS: tuple[str, ...] = ("", "low", "medium", "high")
VALID_NOTIFICATION_KINDS: tuple[str, ...] = ("ntfy", "discord", "telegram", "generic")
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

DEFAULT_CONFIG_PATH = Path("config.toml")
DEFAULT_STATE_PATH = "~/.local/state/windowshift/state.json"


class ConfigError(ValueError):
    """Raised when configuration is missing or fails validation."""


@dataclass(frozen=True)
class ScheduleConfig:
    timezone: str = "UTC"
    mode: str = "rolling"
    start_at: str = "06:00"
    quiet_start: str = "21:00"
    window_hours: int = 5
    buffer_minutes: int = 5
    fixed_times: tuple[str, ...] = ("06:00", "11:05", "16:10")
    days: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri")
    grace_minutes: int = 10
    min_interval_minutes: int = 290


@dataclass(frozen=True)
class RuntimeConfig:
    state_file: str = DEFAULT_STATE_PATH
    timeout_seconds: int = 90
    prompt: str = "Reply with OK."

    @property
    def resolved_state_path(self) -> Path:
        return Path(self.state_file).expanduser().resolve()


@dataclass(frozen=True)
class AgyProviderConfig:
    enabled: bool = True
    binary: str = "agy"
    model: str = ""
    effort: str = "low"
    extra_args: tuple[str, ...] = ()


@dataclass(frozen=True)
class CodexProviderConfig:
    enabled: bool = True
    binary: str = "codex"
    model: str = ""
    reasoning_effort: str = "low"
    ignore_user_config: bool = True
    extra_args: tuple[str, ...] = ()


@dataclass(frozen=True)
class NotificationConfig:
    enabled: bool = False
    kind: str = "ntfy"
    url: str = ""
    telegram_chat_id: str = ""
    notify_on_success: bool = False
    notify_on_failure: bool = True


@dataclass(frozen=True)
class AppConfig:
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    agy: AgyProviderConfig = field(default_factory=AgyProviderConfig)
    codex: CodexProviderConfig = field(default_factory=CodexProviderConfig)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)
    source_path: Path | None = None


def detect_local_timezone() -> str:
    """Best-effort detection of the host's IANA timezone name."""
    tz_env = os.environ.get("TZ", "").strip()
    if tz_env:
        candidate = tz_env.lstrip(":")
        if _is_valid_timezone(candidate):
            return candidate

    etc_timezone = Path("/etc/timezone")
    if etc_timezone.is_file():
        candidate = etc_timezone.read_text(encoding="utf-8").strip()
        if _is_valid_timezone(candidate):
            return candidate

    localtime = Path("/etc/localtime")
    if localtime.is_symlink():
        target = os.readlink(localtime)
        marker = "zoneinfo/"
        if marker in target:
            candidate = target.split(marker, 1)[1].strip()
            if _is_valid_timezone(candidate):
                return candidate

    return "UTC"


def _is_valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return False


def validate_hhmm(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not HHMM_RE.match(value):
        raise ConfigError(f"{field_name} must be in 24-hour HH:MM format (got {value!r}).")
    return value


def validate_config(config: AppConfig) -> AppConfig:
    """Validate all config fields and raise ConfigError on invalid values."""
    sched = config.schedule
    if not _is_valid_timezone(sched.timezone):
        raise ConfigError(
            f"schedule.timezone must be a valid IANA timezone (got {sched.timezone!r})."
        )
    if sched.mode not in VALID_MODES:
        raise ConfigError(
            f"schedule.mode must be one of {VALID_MODES} (got {sched.mode!r})."
        )

    validate_hhmm(sched.start_at, "schedule.start_at")
    validate_hhmm(sched.quiet_start, "schedule.quiet_start")

    if not isinstance(sched.window_hours, int) or sched.window_hours < 1 or sched.window_hours > 24:
        raise ConfigError(
            f"schedule.window_hours must be an integer between 1 and 24 (got {sched.window_hours!r})."
        )
    if not isinstance(sched.buffer_minutes, int) or sched.buffer_minutes < 0 or sched.buffer_minutes > 180:
        raise ConfigError(
            f"schedule.buffer_minutes must be an integer between 0 and 180 (got {sched.buffer_minutes!r})."
        )
    if not isinstance(sched.grace_minutes, int) or sched.grace_minutes < 0 or sched.grace_minutes > 120:
        raise ConfigError(
            f"schedule.grace_minutes must be an integer between 0 and 120 (got {sched.grace_minutes!r})."
        )
    if not isinstance(sched.min_interval_minutes, int) or sched.min_interval_minutes < 0:
        raise ConfigError(
            f"schedule.min_interval_minutes must be >= 0 (got {sched.min_interval_minutes!r})."
        )

    if sched.mode == "fixed":
        if not sched.fixed_times:
            raise ConfigError("schedule.fixed_times must not be empty when mode = 'fixed'.")
        for idx, item in enumerate(sched.fixed_times):
            validate_hhmm(item, f"schedule.fixed_times[{idx}]")
    else:
        for idx, item in enumerate(sched.fixed_times):
            validate_hhmm(item, f"schedule.fixed_times[{idx}]")

    if not sched.days:
        raise ConfigError("schedule.days must contain at least one weekday.")
    invalid_days = [d for d in sched.days if d not in DAY_TO_WEEKDAY]
    if invalid_days:
        raise ConfigError(
            f"schedule.days contains invalid entries {invalid_days}; allowed: {VALID_DAYS}."
        )

    rt = config.runtime
    if not isinstance(rt.timeout_seconds, int) or rt.timeout_seconds < 5:
        raise ConfigError(
            f"runtime.timeout_seconds must be an integer >= 5 (got {rt.timeout_seconds!r})."
        )
    if not isinstance(rt.prompt, str) or not rt.prompt.strip():
        raise ConfigError("runtime.prompt must be a non-empty string.")
    if not isinstance(rt.state_file, str) or not rt.state_file.strip():
        raise ConfigError("runtime.state_file must be a non-empty path string.")

    if config.agy.effort not in VALID_AGY_EFFORTS:
        raise ConfigError(
            f"providers.agy.effort must be one of {VALID_AGY_EFFORTS} (got {config.agy.effort!r})."
        )
    if not config.agy.binary.strip():
        raise ConfigError("providers.agy.binary must not be empty.")
    if not config.codex.binary.strip():
        raise ConfigError("providers.codex.binary must not be empty.")

    notif = config.notifications
    if notif.kind not in VALID_NOTIFICATION_KINDS:
        raise ConfigError(
            f"notifications.kind must be one of {VALID_NOTIFICATION_KINDS} (got {notif.kind!r})."
        )
    if notif.enabled and not notif.url.strip():
        raise ConfigError("notifications.url is required when notifications.enabled = true.")
    if notif.enabled and notif.kind == "telegram" and not notif.telegram_chat_id.strip():
        raise ConfigError(
            "notifications.telegram_chat_id is required when notifications.kind = 'telegram'."
        )

    return config


def _as_str_tuple(raw: Any, field_name: str, lowercase: bool = False) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ConfigError(f"{field_name} must be a list of strings.")
    if lowercase:
        return tuple(x.strip().lower() for x in raw)
    return tuple(raw)


def load_config(path: Path | str) -> AppConfig:
    """Load and validate an AppConfig from a TOML file."""
    config_path = Path(path).expanduser()
    if not config_path.is_file():
        raise ConfigError(
            f"Config file not found: {config_path}. Run `windowshift init` to create one."
        )

    try:
        with config_path.open("rb") as fh:
            data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Failed to parse TOML in {config_path}: {exc}") from exc

    sched_raw = data.get("schedule", {})
    rt_raw = data.get("runtime", {})
    providers_raw = data.get("providers", {})
    agy_raw = providers_raw.get("agy", {})
    codex_raw = providers_raw.get("codex", {})
    notif_raw = data.get("notifications", {})

    schedule = ScheduleConfig(
        timezone=str(sched_raw.get("timezone", "UTC")),
        mode=str(sched_raw.get("mode", "rolling")).strip().lower(),
        start_at=str(sched_raw.get("start_at", "06:00")),
        quiet_start=str(sched_raw.get("quiet_start", "21:00")),
        window_hours=sched_raw.get("window_hours", 5),
        buffer_minutes=sched_raw.get("buffer_minutes", 5),
        fixed_times=_as_str_tuple(
            sched_raw.get("fixed_times", ["06:00", "11:05", "16:10"]),
            "schedule.fixed_times",
        ),
        days=_as_str_tuple(
            sched_raw.get("days", ["mon", "tue", "wed", "thu", "fri"]),
            "schedule.days",
            lowercase=True,
        ),
        grace_minutes=sched_raw.get("grace_minutes", 10),
        min_interval_minutes=sched_raw.get("min_interval_minutes", 290),
    )

    runtime = RuntimeConfig(
        state_file=str(rt_raw.get("state_file", DEFAULT_STATE_PATH)),
        timeout_seconds=rt_raw.get("timeout_seconds", 90),
        prompt=str(rt_raw.get("prompt", "Reply with OK.")),
    )

    agy = AgyProviderConfig(
        enabled=bool(agy_raw.get("enabled", True)),
        binary=str(agy_raw.get("binary", "agy")),
        model=str(agy_raw.get("model", "")),
        effort=str(agy_raw.get("effort", "low")).strip().lower(),
        extra_args=_as_str_tuple(agy_raw.get("extra_args", []), "providers.agy.extra_args"),
    )

    codex = CodexProviderConfig(
        enabled=bool(codex_raw.get("enabled", True)),
        binary=str(codex_raw.get("binary", "codex")),
        model=str(codex_raw.get("model", "")),
        reasoning_effort=str(codex_raw.get("reasoning_effort", "low")).strip().lower(),
        ignore_user_config=bool(codex_raw.get("ignore_user_config", True)),
        extra_args=_as_str_tuple(codex_raw.get("extra_args", []), "providers.codex.extra_args"),
    )

    notifications = NotificationConfig(
        enabled=bool(notif_raw.get("enabled", False)),
        kind=str(notif_raw.get("kind", "ntfy")).strip().lower(),
        url=str(notif_raw.get("url", "")),
        telegram_chat_id=str(notif_raw.get("telegram_chat_id", "")),
        notify_on_success=bool(notif_raw.get("notify_on_success", False)),
        notify_on_failure=bool(notif_raw.get("notify_on_failure", True)),
    )

    return validate_config(
        AppConfig(
            schedule=schedule,
            runtime=runtime,
            agy=agy,
            codex=codex,
            notifications=notifications,
            source_path=config_path.resolve(),
        )
    )


def _toml_str(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _toml_str_list(values: tuple[str, ...]) -> str:
    return "[" + ", ".join(_toml_str(v) for v in values) + "]"


def _toml_bool(value: bool) -> str:
    return "true" if value else "false"


def render_toml(config: AppConfig) -> str:
    """Serialize an AppConfig into clean, human-readable TOML."""
    validate_config(config)
    s = config.schedule
    r = config.runtime
    a = config.agy
    c = config.codex
    n = config.notifications

    lines = [
        "# windowshift configuration",
        "# Edit directly or run `windowshift schedule ...` to update timings.",
        "",
        "[schedule]",
        f"timezone = {_toml_str(s.timezone)}",
        f"mode = {_toml_str(s.mode)}",
        f"start_at = {_toml_str(s.start_at)}",
        f"quiet_start = {_toml_str(s.quiet_start)}",
        f"window_hours = {s.window_hours}",
        f"buffer_minutes = {s.buffer_minutes}",
        f"fixed_times = {_toml_str_list(s.fixed_times)}",
        f"days = {_toml_str_list(s.days)}",
        f"grace_minutes = {s.grace_minutes}",
        f"min_interval_minutes = {s.min_interval_minutes}",
        "",
        "[runtime]",
        f"state_file = {_toml_str(r.state_file)}",
        f"timeout_seconds = {r.timeout_seconds}",
        f"prompt = {_toml_str(r.prompt)}",
        "",
        "[providers.agy]",
        f"enabled = {_toml_bool(a.enabled)}",
        f"binary = {_toml_str(a.binary)}",
        f"model = {_toml_str(a.model)}",
        f"effort = {_toml_str(a.effort)}",
        f"extra_args = {_toml_str_list(a.extra_args)}",
        "",
        "[providers.codex]",
        f"enabled = {_toml_bool(c.enabled)}",
        f"binary = {_toml_str(c.binary)}",
        f"model = {_toml_str(c.model)}",
        f"reasoning_effort = {_toml_str(c.reasoning_effort)}",
        f"ignore_user_config = {_toml_bool(c.ignore_user_config)}",
        f"extra_args = {_toml_str_list(c.extra_args)}",
        "",
        "[notifications]",
        f"enabled = {_toml_bool(n.enabled)}",
        f"kind = {_toml_str(n.kind)}",
        f"url = {_toml_str(n.url)}",
        f"telegram_chat_id = {_toml_str(n.telegram_chat_id)}",
        f"notify_on_success = {_toml_bool(n.notify_on_success)}",
        f"notify_on_failure = {_toml_bool(n.notify_on_failure)}",
        "",
    ]
    return "\n".join(lines)


def write_config(config: AppConfig, path: Path | str) -> Path:
    """Atomically write TOML config to disk."""
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    rendered = render_toml(config)
    tmp_path = target.with_suffix(target.suffix + ".tmp")
    tmp_path.write_text(rendered, encoding="utf-8")
    os.replace(tmp_path, target)
    return target.resolve()
