# windowshift

**Cloud-first, zero-dependency 5-hour quota window scheduler for Google Antigravity (`agy`) and OpenAI Codex (`codex`).**

[![CI](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

## Why `windowshift`?

AI coding plans like **Google Antigravity (Pro/Ultra)** and **OpenAI Codex (Plus/Business)** enforce **rolling 5-hour usage windows** that only start ticking when you send your first request after the previous window expires.

If you start coding at `09:00`, your window resets at `14:00`—meaning an intense morning sprint can lock you out until afternoon. If `windowshift` sends a tiny wake-up ping at **`06:00`** while you are asleep, you start work at `09:00` with ~100% of your 5-hour quota **and** a fresh reset just 2 hours later at `11:00`.

### Why build this instead of using third-party tray apps (like UsageLoop)?

| Feature | UsageLoop | `windowshift` |
| :--- | :--- | :--- |
| **Trust & Auditability** | Third-party desktop binary | Pure Python 3.11+ stdlib (**0 external runtime dependencies**) |
| **Runs with Laptop Off** | No (local desktop/tray app) | **Yes** — built for cloud (`GCP Always Free e2-micro`, Docker, Native Cloud, GH Actions) |
| **Providers** | Codex only | **Antigravity (`agy`) + Codex (`codex`)** (+ clean adapter protocol) |
| **Token Overhead** | Standard prompt | **Empty-dir isolated workspace** + `--effort low` + `--ephemeral` + `--disable-slash-commands` |
| **Quota Tracker Bloat** | Bundles desktop/tray tracker | **None** — delegates tracking to native `agy /usage` & `codex /status` |

## Quick Start

```bash
# 1. Clone & install editable (no external dependencies required)
git clone https://github.com/GimZtanCool/Usage-Loop.git windowshift
cd windowshift
pip install -e .
# Or run directly without pip install:
# PYTHONPATH=src python3 -m windowshift --help

# 2. Generate your config (auto-detects your timezone)
windowshift init --start 06:00 --quiet-start 21:00 --mode rolling --providers agy,codex

# 3. Verify CLIs and config
windowshift doctor

# 4. Preview scheduled slots & dry-run without spending any quota
windowshift status
windowshift tick --dry-run

# 5. Send a single minimal-token live ping to verify end-to-end
windowshift ping --provider agy
windowshift ping --provider codex
```

## Cloud Deployment (Laptop Off)

Because API keys do **not** trigger subscription 5-hour windows, cloud runs must use your subscription OAuth sessions or vendor-managed cloud tasks. Choose the deployment mode that fits you best (full walkthrough in [`docs/cloud-deployment.md`](docs/cloud-deployment.md)):

1. **Google Cloud Always Free `e2-micro` VM (Recommended, \$0/mo):** Persistent disk keeps `agy` and `codex` OAuth refresh tokens healthy forever, `systemd` timer fires to the exact minute, and Google does not reap idle VMs. Bootstrap in one command with [`deploy/gcp/bootstrap-e2-micro.sh`](deploy/gcp/bootstrap-e2-micro.sh).
2. **Zero-VM Subscription-Native Automations (\$0):** Use your existing Google AI Pro/Ultra (**Antigravity Web Remote Agents**) and ChatGPT Plus/Pro (**ChatGPT Scheduled Tasks**) with zero servers — see [`deploy/native/`](deploy/native/).
3. **Docker / Any Always-On Linux Host:** See [`deploy/docker/`](deploy/docker/) and [`deploy/systemd/`](deploy/systemd/).
4. **GitHub Actions (Private Repo, \$0):** Ready template in [`.github/workflows/schedule.yml`](.github/workflows/schedule.yml) (note cron jitter & token rotation caveats documented in [`docs/cloud-deployment.md`](docs/cloud-deployment.md)).

## Schedule Modes

- **Rolling Mode (`mode = "rolling"`):** Set `start_at = "06:00"`, `quiet_start = "21:00"`, `window_hours = 5`, `buffer_minutes = 5`. Automatically schedules `06:00`, `11:05`, `16:10` and pauses overnight.
- **Fixed Mode (`mode = "fixed"`):** Explicitly list exact trigger times such as `fixed_times = ["06:00", "11:05"]`.
- **Day Filters & Vacation Switch:** Restrict to weekdays (`days = ["mon", "tue", "wed", "thu", "fri"]`), and run `windowshift pause` / `windowshift resume` anytime so you never waste weekly quota while away.

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — Scheduler state machine, empty-dir isolation, and provider adapter design
- [`docs/cloud-deployment.md`](docs/cloud-deployment.md) — Step-by-step cloud setup guides & tradeoff matrix
- [`docs/security.md`](docs/security.md) — Zero-dependency security model & credential hygiene
- [`AGENTS.md`](AGENTS.md) — Guidelines for AI agents contributing to this repo
- [`SECURITY.md`](SECURITY.md) — Security policy and reporting

## License

MIT — see [`LICENSE`](LICENSE).
