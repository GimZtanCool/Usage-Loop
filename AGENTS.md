# AGENTS.md

Instructions for AI coding agents working in the `windowshift` repository.

## Project Overview

`windowshift` is a **cloud-first, zero-runtime-dependency** Python 3.11+ scheduler that triggers minimal-token wake-up pings for **Google Antigravity (`agy`)** and **OpenAI Codex (`codex`)** so rolling 5-hour usage windows start on your schedule—even when your local machine is powered off.

## Core Design Invariants (Do Not Break)

1. **Zero Third-Party Runtime Dependencies:**
   - Everything under `src/windowshift/` MUST use only the Python 3.11+ standard library (`tomllib`, `zoneinfo`, `subprocess`, `json`, `urllib`, `fcntl`, `tempfile`, `pathlib`, etc.).
   - This keeps the codebase completely auditable and immune to supply-chain bloat.
2. **Never Spend Live Quota in Automated Tests:**
   - Unit tests (`tests/`) MUST mock all subprocess calls and network webhooks.
   - Live provider invocations (`windowshift ping`) are strictly opt-in and manual.
3. **Empty-Directory Context Isolation:**
   - Every provider ping MUST execute inside a clean, empty temporary directory (`tempfile.TemporaryDirectory`)—never in the user's repo—so `agy` and `codex` do not index project files or drain quota on context ingestion.
4. **Strict Credential & Secret Hygiene:**
   - NEVER read, log, print, copy, or commit OAuth tokens (`~/.codex/auth.json`, `~/.gemini/*`, `.env`, webhook URLs with tokens).
   - Provider adapters delegate authentication strictly to the official `agy` and `codex` binaries.
5. **No Quota Bypassing or ToS Circumvention:**
   - `windowshift` only runs legitimate, minimal prompts via official CLIs on a user-defined schedule. Never add rate-limit spoofing, reverse-engineered private endpoints, or account-sharing logic.

## Repository Map

- `src/windowshift/config.py` — TOML loader, defaults, validation, and schedule serialization.
- `src/windowshift/scheduler.py` — Pure functions for fixed/rolling 5-hour slot calculation, active-day filtering, quiet hours, grace-window matching, and slot deduplication.
- `src/windowshift/state.py` — Atomic JSON state store (`state.json`) with POSIX file locking (`fcntl`) and run history cap.
- `src/windowshift/notify.py` — Optional webhook notifications (`ntfy`, `discord`, `telegram`, generic JSON) using `urllib.request`.
- `src/windowshift/providers/base.py` — `ProviderAdapter` protocol and `PingResult` / `DoctorReport` dataclasses.
- `src/windowshift/providers/agy.py` — Antigravity CLI adapter (`agy -p`, `--effort low`, `--disable-slash-commands`, `--sandbox`).
- `src/windowshift/providers/codex.py` — Codex CLI adapter (`codex exec`, `--ephemeral`, `--skip-git-repo-check`, `--sandbox read-only`).
- `src/windowshift/cli.py` — CLI commands: `init`, `schedule`, `tick`, `ping`, `status`, `doctor`, `pause`, `resume`.
- `deploy/` — Cloud deployment assets (`systemd`, GCP Always Free `e2-micro` bootstrap, Docker, GitHub Actions, and zero-VM native guides).
- `docs/` — Architecture, cloud deployment, and security documentation.
- `tests/` — Unit tests runnable via `python3 -m unittest discover -s tests -v`.

## Standard Verification Commands

```bash
# Run full unit test suite (no external deps required)
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Dry-run CLI verification (never hits network or spends quota)
PYTHONPATH=src python3 -m windowshift doctor --config config.example.toml
PYTHONPATH=src python3 -m windowshift status --config config.example.toml
PYTHONPATH=src python3 -m windowshift tick --config config.example.toml --dry-run
```

## Adding a New Provider

1. Create `src/windowshift/providers/<name>.py` implementing `ProviderAdapter`.
2. Enforce isolated empty `cwd`, minimal prompt, strict timeout, and read-only/sandboxed execution.
3. Register the provider in `src/windowshift/providers/__init__.py`.
4. Add schema support in `src/windowshift/config.py` and full unit tests in `tests/test_providers.py`.
