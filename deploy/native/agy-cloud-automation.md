# Zero-VM Cloud Setup: Google Antigravity Web Remote Agents

If you prefer **zero servers** for Google Antigravity (`agy`) and have a **Google AI Pro or Ultra** subscription, Antigravity Web Remote Agents run inside Google-managed cloud sandboxes even when your laptop is powered off.

## Important Distinction
- **Local desktop automations** (`~/.gemini/config/sidecars/`) require your computer to stay powered on.
- **Antigravity Web / Remote Project automations** (`antigravity.google.com`) run in Google's cloud while your laptop is off.

## Setup Steps
1. Open [antigravity.google.com](https://antigravity.google.com) signed into the same Google account you use for `agy`.
2. Create a minimal **Remote Project** (for example, an empty private GitHub repo named `window-ping` so context ingestion stays near zero).
3. In that Remote Project, open **Automations / Scheduled Tasks** and create a new scheduled task:
   - **Name:** `Morning 5h Window Starter`
   - **Schedule:** Your desired wake-up time in your local timezone (e.g., `06:00`, Mon–Fri).
   - **Model:** Lowest-cost / fastest model in the pool you want to start (note: model families sharing a quota pool share the same 5-hour clock).
   - **Prompt:**
     ```text
     Do not run any tools or read any files. Reply with exactly: OK
     ```
4. Enable the automation and run one manual test from the dashboard to confirm it completes cleanly.

## Tradeoffs vs. GCP Always Free `e2-micro`
- **Pros:** Zero VM setup, zero OAuth maintenance.
- **Cons:** Manages AGY only (does not trigger Codex), no unified `config.toml`, and no `min_interval` deduplication guardrails.
