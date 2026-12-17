"""Command-line interface for windowshift."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from windowshift import __version__
from windowshift.config import (
    DEFAULT_CONFIG_PATH,
    AgyProviderConfig,
    AppConfig,
    CodexProviderConfig,
    ConfigError,
    ScheduleConfig,
    detect_local_timezone,
    load_config,
    validate_config,
    write_config,
)
from windowshift.notify import send_notification
from windowshift.providers import (
    PROVIDER_NAMES,
    ProviderAdapter,
    get_all_providers,
    get_enabled_providers,
    get_provider,
)
from windowshift.scheduler import (
    compute_daily_slots,
    evaluate_trigger,
    find_due_slot,
    next_scheduled_slot,
)
from windowshift.state import StateStore


def _parse_csv(raw: str) -> tuple[str, ...]:
    return tuple(item.strip().lower() for item in raw.split(",") if item.strip())


def _parse_now(raw: str | None, tz_name: str) -> datetime:
    tz = ZoneInfo(tz_name)
    if not raw:
        return datetime.now(tz)
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def _format_slot_list(slots: list[datetime]) -> str:
    if not slots:
        return "(none)"
    return ", ".join(s.strftime("%H:%M") for s in slots)


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.config).expanduser()
    if target.exists() and not args.force:
        print(
            f"Error: {target} already exists. Pass --force to overwrite or use `windowshift schedule`.",
            file=sys.stderr,
        )
        return 1

    tz_name = args.tz or detect_local_timezone()
    providers = _parse_csv(args.providers) if args.providers else PROVIDER_NAMES
    unknown = [p for p in providers if p not in PROVIDER_NAMES]
    if unknown:
        print(f"Error: unknown provider(s): {', '.join(unknown)}", file=sys.stderr)
        return 1

    days = _parse_csv(args.days) if args.days else ("mon", "tue", "wed", "thu", "fri")
    fixed_times = (
        tuple(item.strip() for item in args.fixed_times.split(",") if item.strip())
        if args.fixed_times
        else ("06:00", "11:05", "16:10")
    )

    cfg = AppConfig(
        schedule=ScheduleConfig(
            timezone=tz_name,
            mode=args.mode,
            start_at=args.start,
            quiet_start=args.quiet_start,
            window_hours=args.window_hours,
            buffer_minutes=args.buffer_minutes,
            fixed_times=fixed_times,
            days=days,
        ),
        agy=AgyProviderConfig(enabled="agy" in providers),
        codex=CodexProviderConfig(enabled="codex" in providers),
    )
    validate_config(cfg)
    written = write_config(cfg, target)
    now = datetime.now(ZoneInfo(cfg.schedule.timezone))
    today_slots = compute_daily_slots(cfg.schedule, now.date())

    print(f"Created config: {written}")
    print(f"Timezone:       {cfg.schedule.timezone}")
    print(f"Mode:           {cfg.schedule.mode}")
    print(f"Active days:    {', '.join(cfg.schedule.days)}")
    print(f"Providers:      {', '.join(p.name for p in get_enabled_providers(cfg)) or '(none)'}")
    print(f"Today's slots:  {_format_slot_list(today_slots)}")
    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    sched = cfg.schedule

    updated_sched = replace(
        sched,
        timezone=args.tz or sched.timezone,
        mode=args.mode or sched.mode,
        start_at=args.start or sched.start_at,
        quiet_start=args.quiet_start or sched.quiet_start,
        window_hours=args.window_hours if args.window_hours is not None else sched.window_hours,
        buffer_minutes=args.buffer_minutes if args.buffer_minutes is not None else sched.buffer_minutes,
        fixed_times=(
            tuple(x.strip() for x in args.fixed_times.split(",") if x.strip())
            if args.fixed_times
            else sched.fixed_times
        ),
        days=_parse_csv(args.days) if args.days else sched.days,
    )
    updated = replace(cfg, schedule=updated_sched)
    validate_config(updated)
    written = write_config(updated, args.config)

    now = datetime.now(ZoneInfo(updated.schedule.timezone))
    today_slots = compute_daily_slots(updated.schedule, now.date())
    nxt = next_scheduled_slot(updated.schedule, now)
    print(f"Updated schedule in {written}")
    print(f"Mode:          {updated.schedule.mode} ({updated.schedule.timezone})")
    print(f"Active days:   {', '.join(updated.schedule.days)}")
    print(f"Today's slots: {_format_slot_list(today_slots)}")
    print(f"Next slot:     {nxt.isoformat(timespec='minutes') if nxt else '(none)'}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = StateStore(cfg.runtime.resolved_state_path)
    state = store.load()

    now = _parse_now(args.now, cfg.schedule.timezone)
    today_slots = compute_daily_slots(cfg.schedule, now.date())
    nxt = next_scheduled_slot(cfg.schedule, now)
    due = find_due_slot(cfg.schedule, now)

    enabled = [p.name for p in get_enabled_providers(cfg)]
    payload = {
        "now": now.isoformat(timespec="seconds"),
        "timezone": cfg.schedule.timezone,
        "mode": cfg.schedule.mode,
        "paused": state.paused,
        "paused_at": state.paused_at,
        "active_days": list(cfg.schedule.days),
        "today_slots": [s.isoformat(timespec="minutes") for s in today_slots],
        "due_slot": due.isoformat(timespec="minutes") if due else None,
        "next_slot": nxt.isoformat(timespec="minutes") if nxt else None,
        "enabled_providers": enabled,
        "providers": {
            name: {
                "last_success_at": state.providers[name].last_success_at,
                "estimated_reset_at": state.providers[name].estimated_reset_at,
                "last_ok": state.providers[name].last_ok,
                "last_error": state.providers[name].last_error,
                "consecutive_failures": state.providers[name].consecutive_failures,
            }
            if name in state.providers
            else None
            for name in PROVIDER_NAMES
        },
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    status_label = "PAUSED" if state.paused else "ACTIVE"
    print(f"windowshift {__version__} [{status_label}]")
    print(f"Current time:   {now.strftime('%Y-%m-%d %H:%M %Z')} ({cfg.schedule.timezone})")
    print(f"Schedule mode:  {cfg.schedule.mode} | days: {', '.join(cfg.schedule.days)}")
    if cfg.schedule.mode == "rolling":
        print(
            f"Rolling window: start={cfg.schedule.start_at}, "
            f"step={cfg.schedule.window_hours}h+{cfg.schedule.buffer_minutes}m, "
            f"quiet={cfg.schedule.quiet_start}"
        )
    print(f"Today's slots:  {_format_slot_list(today_slots)}")
    print(f"Next scheduled: {nxt.strftime('%Y-%m-%d %H:%M %Z') if nxt else '(none)'}")
    print(f"Enabled:        {', '.join(enabled) or '(none)'}")
    print("\nProviders:")
    for name in PROVIDER_NAMES:
        p_state = state.providers.get(name)
        is_enabled = name in enabled
        tag = "enabled" if is_enabled else "disabled"
        if not p_state or not p_state.last_attempt_at:
            print(f"  - {name} ({tag}): no runs recorded yet")
            continue
        outcome = "OK" if p_state.last_ok else f"FAIL ({p_state.last_error or 'error'})"
        reset_str = p_state.estimated_reset_at or "n/a"
        print(
            f"  - {name} ({tag}): last={outcome} | last_ok={p_state.last_success_at or 'never'} "
            f"| est_reset={reset_str}"
        )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    reports = [p.doctor() for p in get_all_providers(cfg)]

    state_dir = cfg.runtime.resolved_state_path.parent
    state_ok = True
    state_note = str(cfg.runtime.resolved_state_path)
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        state_ok = False
        state_note = f"cannot create state dir {state_dir}: {exc}"

    all_ok = state_ok and all(r.ok for r in reports)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": all_ok,
                    "config": str(cfg.source_path),
                    "state_file": {"ok": state_ok, "detail": state_note},
                    "providers": [
                        {
                            "provider": r.provider,
                            "enabled": r.enabled,
                            "binary": r.binary,
                            "binary_path": r.binary_path,
                            "version": r.version,
                            "auth_status": r.auth_status,
                            "ok": r.ok,
                            "notes": list(r.notes),
                        }
                        for r in reports
                    ],
                },
                indent=2,
            )
        )
        return 0 if all_ok else 1

    print(f"Config:     OK ({cfg.source_path})")
    print(f"State path: {'OK' if state_ok else 'ERROR'} ({state_note})")
    print("\nProviders:")
    for r in reports:
        status = "OK" if r.ok else "ISSUE"
        flag = "enabled" if r.enabled else "disabled"
        print(f"  - {r.provider} ({flag}) [{status}]")
        print(f"      binary:  {r.binary_path or 'NOT FOUND'} ({r.version or 'unknown version'})")
        print(f"      auth:    {r.auth_status}")
        for note in r.notes:
            print(f"      note:    {note}")
    return 0 if all_ok else 1


def _execute_provider_ping(
    *,
    cfg: AppConfig,
    provider: ProviderAdapter,
    store: StateStore,
    now: datetime,
    slot_id: str | None,
    dry_run: bool,
) -> bool:
    result = provider.ping(
        prompt=cfg.runtime.prompt,
        timeout_seconds=cfg.runtime.timeout_seconds,
        dry_run=dry_run,
    )
    state = store.load()
    state.record_run(
        provider=provider.name,
        now=now,
        ok=result.ok,
        duration_ms=result.duration_ms,
        exit_code=result.exit_code,
        window_hours=cfg.schedule.window_hours,
        slot_id=slot_id,
        output_preview=result.output,
        error=result.error,
        dry_run=dry_run,
    )
    if not dry_run:
        store.save(state)

    status_tag = "DRY-RUN" if dry_run else ("OK" if result.ok else "FAIL")
    detail = result.output if result.ok else result.error
    print(
        f"[{now.strftime('%Y-%m-%d %H:%M:%S %Z')}] "
        f"{provider.name}: {status_tag} ({result.duration_ms}ms) -> {detail}"
    )
    if dry_run:
        print(f"  command: {' '.join(result.command)}")

    if not dry_run:
        title = (
            f"windowshift: {provider.name} window started"
            if result.ok
            else f"windowshift: {provider.name} ping FAILED"
        )
        msg = (
            f"Started {cfg.schedule.window_hours}h window at {now.strftime('%H:%M %Z')}."
            if result.ok
            else f"Failed at {now.strftime('%H:%M %Z')} (exit={result.exit_code}): {result.error}"
        )
        send_notification(cfg.notifications, title=title, message=msg, ok=result.ok)

    return result.ok


def cmd_tick(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    now = _parse_now(args.now, cfg.schedule.timezone)
    providers = get_enabled_providers(cfg)
    if not providers:
        print("No providers enabled in config; nothing to do.")
        return 0

    store = StateStore(cfg.runtime.resolved_state_path)
    overall_ok = True

    def _run_tick_loop() -> None:
        nonlocal overall_ok
        state = store.load()
        due_slot = find_due_slot(cfg.schedule, now)
        for provider in providers:
            decision = evaluate_trigger(
                cfg.schedule,
                now,
                provider.name,
                state,
                due_slot=due_slot,
            )
            if not decision.should_fire:
                if args.verbose or args.dry_run:
                    print(
                        f"[{now.strftime('%Y-%m-%d %H:%M %Z')}] "
                        f"{provider.name}: skip ({decision.reason})"
                    )
                continue

            ok = _execute_provider_ping(
                cfg=cfg,
                provider=provider,
                store=store,
                now=now,
                slot_id=decision.slot_key,
                dry_run=args.dry_run,
            )
            if not ok:
                overall_ok = False
            if not args.dry_run:
                state = store.load()

    if args.dry_run:
        _run_tick_loop()
    else:
        with store.locked():
            _run_tick_loop()

    return 0 if overall_ok else 1


def cmd_ping(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    now = datetime.now(ZoneInfo(cfg.schedule.timezone))

    if args.all:
        targets = get_enabled_providers(cfg)
        if not targets:
            print("Error: no providers are enabled in config.", file=sys.stderr)
            return 1
    elif args.provider:
        targets = [get_provider(cfg, args.provider)]
    else:
        print("Error: specify `--provider agy|codex` or `--all`.", file=sys.stderr)
        return 1

    store = StateStore(cfg.runtime.resolved_state_path)
    overall_ok = True

    def _run_ping_loop() -> None:
        nonlocal overall_ok
        for provider in targets:
            if not args.force and not args.dry_run:
                state = store.load()
                if state.paused:
                    print(
                        f"{provider.name}: skipped because scheduler is paused (use --force to override)."
                    )
                    continue
            ok = _execute_provider_ping(
                cfg=cfg,
                provider=provider,
                store=store,
                now=now,
                slot_id=None,
                dry_run=args.dry_run,
            )
            if not ok:
                overall_ok = False

    if args.dry_run:
        _run_ping_loop()
    else:
        with store.locked():
            _run_ping_loop()

    return 0 if overall_ok else 1


def cmd_pause(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = StateStore(cfg.runtime.resolved_state_path)
    now = datetime.now(ZoneInfo(cfg.schedule.timezone))
    with store.locked():
        state = store.load()
        state.paused = True
        state.paused_at = now.isoformat(timespec="seconds")
        store.save(state)
    print(f"Paused windowshift at {state.paused_at}. Scheduled ticks will be skipped until resumed.")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = StateStore(cfg.runtime.resolved_state_path)
    with store.locked():
        state = store.load()
        state.paused = False
        state.paused_at = None
        store.save(state)
    print("Resumed windowshift. Scheduled ticks are now active.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="windowshift",
        description="Cloud-first 5-hour quota window scheduler for Antigravity (agy) and Codex.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", help="Create a starter config.toml")
    p_init.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to write config.toml")
    p_init.add_argument("--tz", help="IANA timezone (default: auto-detect host timezone)")
    p_init.add_argument("--mode", choices=("rolling", "fixed"), default="rolling")
    p_init.add_argument("--start", default="06:00", help="Rolling start time HH:MM")
    p_init.add_argument("--quiet-start", default="21:00", help="Rolling quiet hours start HH:MM")
    p_init.add_argument("--window-hours", type=int, default=5)
    p_init.add_argument("--buffer-minutes", type=int, default=5)
    p_init.add_argument("--fixed-times", help="Comma-separated HH:MM list for fixed mode")
    p_init.add_argument("--days", help="Comma-separated weekdays (e.g. mon,tue,wed,thu,fri)")
    p_init.add_argument("--providers", default="agy,codex", help="Comma-separated providers to enable")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing config file")
    p_init.set_defaults(func=cmd_init)

    # schedule
    p_sched = sub.add_parser("schedule", help="Update schedule settings in config.toml")
    p_sched.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_sched.add_argument("--tz", help="IANA timezone")
    p_sched.add_argument("--mode", choices=("rolling", "fixed"))
    p_sched.add_argument("--start", help="Rolling start time HH:MM")
    p_sched.add_argument("--quiet-start", help="Rolling quiet start time HH:MM")
    p_sched.add_argument("--window-hours", type=int)
    p_sched.add_argument("--buffer-minutes", type=int)
    p_sched.add_argument("--fixed-times", help="Comma-separated HH:MM list")
    p_sched.add_argument("--days", help="Comma-separated weekdays")
    p_sched.set_defaults(func=cmd_schedule)

    # status
    p_status = sub.add_parser("status", help="Show schedule, next slot, and recent window state")
    p_status.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_status.add_argument("--now", help="Override current ISO timestamp (for testing)")
    p_status.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    p_status.set_defaults(func=cmd_status)

    # doctor
    p_doc = sub.add_parser("doctor", help="Check config, CLIs, and state permissions")
    p_doc.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_doc.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    p_doc.set_defaults(func=cmd_doctor)

    # tick
    p_tick = sub.add_parser("tick", help="Evaluate schedule and trigger any due providers")
    p_tick.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_tick.add_argument("--dry-run", action="store_true", help="Preview without running provider CLIs")
    p_tick.add_argument("--verbose", action="store_true", help="Log skipped providers")
    p_tick.add_argument("--now", help="Override current ISO timestamp (for testing)")
    p_tick.set_defaults(func=cmd_tick)

    # ping
    p_ping = sub.add_parser("ping", help="Immediately trigger a minimal-token ping")
    p_ping.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_ping.add_argument("--provider", choices=PROVIDER_NAMES, help="Single provider to ping")
    p_ping.add_argument("--all", action="store_true", help="Ping all enabled providers")
    p_ping.add_argument("--dry-run", action="store_true", help="Preview command without executing")
    p_ping.add_argument("--force", action="store_true", help="Run even if scheduler is paused")
    p_ping.set_defaults(func=cmd_ping)

    # pause / resume
    p_pause = sub.add_parser("pause", help="Pause all scheduled pings")
    p_pause.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_pause.set_defaults(func=cmd_pause)

    p_resume = sub.add_parser("resume", help="Resume scheduled pings")
    p_resume.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_resume.set_defaults(func=cmd_resume)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConfigError, KeyError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
