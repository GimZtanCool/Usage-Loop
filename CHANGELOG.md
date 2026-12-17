# Changelog

All notable changes to `windowshift` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-17

### Added
- Pure-stdlib Python 3.11+ scheduler engine (`fixed` and `rolling` 5-hour window modes) with IANA timezone & DST support, active-day filtering, quiet hours, and idempotent slot deduplication.
- Provider adapters for **Google Antigravity (`agy`)** and **OpenAI Codex (`codex`)** with empty-directory context isolation, read-only/sandboxed execution, ephemeral sessions, and minimal-token prompts.
- Full CLI: `init`, `schedule`, `tick`, `ping`, `status`, `doctor`, `pause`, `resume`.
- Atomic JSON state ledger with POSIX file locking (`fcntl`) and optional webhook notifications (`ntfy`, `discord`, `telegram`, `generic`).
- Cloud deployment kits for **Google Cloud Always Free `e2-micro`** (`systemd` timer + bootstrap script), **Docker**, **GitHub Actions**, and **zero-VM native cloud automations** (Antigravity Web + ChatGPT Tasks).
- Comprehensive documentation (`README.md`, `AGENTS.md`, `SECURITY.md`, `docs/`) and unit test suite.
