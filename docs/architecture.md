# Architecture

`windowshift` is designed around four principles: **auditability**, **minimal quota impact**, **schedule precision**, and **provider extensibility**.

## High-Level Flow

```text
  systemd timer / cron (every 1 minute)
                │
                ▼
      ┌───────────────────┐
      │ windowshift tick  │
      └─────────┬─────────┘
                │ 1. Acquire POSIX lockfile (fcntl)
                │ 2. Load config.toml & state.json
                │ 3. Check paused flag + active days
                │ 4. Compute today's slots in IANA timezone
                │ 5. Match due slot within grace_minutes
                │ 6. Skip if slot already fired or min_interval not elapsed
                ▼
      ┌───────────────────┐
      │ Provider Adapters │  (executed inside fresh empty /tmp dir)
      ├─────────┬─────────┤
      │   agy   │  codex  │
      └────┬────┴────┬────┘
           │         │
           ▼         ▼
    Atomic state.json update + optional webhook alert
```

## Why a 1-Minute Tick Instead of Rewriting Crontab?

Rewriting system crontabs whenever you change a start time is brittle and timezone-prone. Instead, `systemd` (or `cron`) calls `windowshift tick` once per minute:

- CPU overhead per idle tick is a few milliseconds.
- Editing `config.toml` or running `windowshift schedule --start 05:30` takes effect immediately with zero service reloads.
- Daylight Saving Time (DST) transitions are handled automatically via Python's `zoneinfo.ZoneInfo`.
- Each scheduled slot gets a deterministic key (`YYYY-MM-DDTHH:MM:<provider>`). Once fired, it is persisted atomically in `state.json` so retries, container restarts, or clock jitter never double-ping.

## Empty-Directory Context Isolation

AI coding agents (`agy`, `codex`) frequently index workspace files or read repository configs (`AGENTS.md`, git status, `.rules`) on the first prompt of a session, which can burn **3–5%** of a 5-hour quota on a single message ("first-message drain").

To prevent this, every `ProviderAdapter.ping()` creates a brand-new `tempfile.TemporaryDirectory(prefix="windowshift-")`, passes it as `cwd`, and applies minimal-overhead flags:

- **Antigravity (`agy`):**
  ```text
  agy -p "Reply with OK." --effort low --disable-slash-commands --sandbox --output-format text --print-timeout <N>s
  ```
- **Codex (`codex`):**
  ```text
  codex exec --cd <empty_dir> --skip-git-repo-check --ephemeral --sandbox read-only --ignore-rules --color never -c model_reasoning_effort="low" "Reply with OK."
  ```

Key benefits:
1. Near-zero input/output tokens.
2. Zero persistent session clutter (`--ephemeral` on Codex).
3. Zero access to your real code repositories (`read-only` / `--sandbox` in an empty directory).

## Guardrails

1. **Idempotent Slot Deduplication:** Each slot fires at most once per provider per day.
2. **Minimum Interval Guard (`min_interval_minutes`, default `290`):** Even if you manually edit `fixed_times` to place two slots 10 minutes apart, `windowshift` refuses to double-ping an already active 5-hour window (unless `--force` is passed to `ping`).
3. **Grace Window (`grace_minutes`, default `10`):** If a host briefly reboots at `06:00` and comes back at `06:04`, the `06:00` slot still fires cleanly. If the host was down for 3 hours, it skips the stale slot instead of shifting your afternoon schedule unexpectedly.
4. **Pause Switch:** `windowshift pause` writes `paused = true` into `state.json` so you don't burn weekly quota while on vacation.
