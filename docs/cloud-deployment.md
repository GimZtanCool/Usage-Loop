# Cloud Deployment Guide

Because **API keys do not activate subscription 5-hour windows**, cloud scheduling must either run the official CLIs on a persistent cloud host authenticated with your subscription OAuth tokens, or use the providers' own cloud automation platforms.

---

## Option 1: Google Cloud Always Free `e2-micro` VM (Recommended — \$0/mo)

**Best for:** Unified `agy` + `codex` scheduling, exact minute timing, full guardrails, and zero risk of idle-VM deletion.

Google Cloud's Always Free tier includes **1 `e2-micro` VM** (30 GB standard persistent disk) in `us-west1`, `us-central1`, or `us-east1` for **\$0/month**. Unlike Oracle Cloud Free Tier, Google does **not** terminate low-CPU idle instances.

### Step 1: Create the Always Free VM
In the Google Cloud Console (or via `gcloud` locally):
```bash
gcloud compute instances create windowshift-vm \
  --zone=us-central1-a \
  --machine-type=e2-micro \
  --image-family=debian-12 \
  --image-project=debian-cloud \
  --boot-disk-size=30GB \
  --boot-disk-type=pd-standard
```
*(Verify you stay inside Always Free limits: standard persistent disk, `e2-micro`, one of `us-west1` / `us-central1` / `us-east1`, standard network tier.)*

### Step 2: SSH In & Run the Bootstrap Script
```bash
gcloud compute ssh windowshift-vm --zone=us-central1-a
git clone https://github.com/GimZtanCool/Usage-Loop.git ~/windowshift
cd ~/windowshift
bash deploy/gcp/bootstrap-e2-micro.sh
```
The script installs Python 3, Node.js (for `@openai/codex`), `agy`, installs `windowshift`, creates your initial `config.toml`, and enables the `systemd` user timer (`loginctl enable-linger` so timers run with no SSH session open).

### Step 3: One-Time Headless Login (Per Provider)
1. **Codex:**
   ```bash
   codex login --device-auth
   codex login status
   ```
   Open the displayed URL in your laptop browser, sign in with your ChatGPT subscription, and confirm the code. `~/.codex/auth.json` stays safely on the VM's persistent disk and rotates refresh tokens automatically.

2. **Antigravity (`agy`):**
   ```bash
   agy
   ```
   When `agy` detects a headless SSH shell, it prints a Google OAuth URL. Complete sign-in in your laptop browser, paste the authorization code back into SSH, and exit with `/exit`. (Because there is no desktop keyring daemon, `agy` stores credentials under `~/.gemini/`.)

### Step 4: Verify Everything Live
```bash
windowshift doctor
windowshift status
windowshift ping --all
systemctl --user status windowshift.timer
```
You can now close SSH and power off your laptop—`windowshift` runs 24/7 in the cloud.

---

## Option 2: Zero-VM Subscription-Native Automations (\$0)

If you want **zero cloud infrastructure** at all, you can schedule wake-up pings directly inside each subscription's native cloud runner:

- **Google Antigravity (`agy`):** Follow [`deploy/native/agy-cloud-automation.md`](../deploy/native/agy-cloud-automation.md) to create a lightweight scheduled task on **Antigravity Web Remote Agents** (`antigravity.google.com`).
- **OpenAI Codex (`codex`):** Follow [`deploy/native/chatgpt-scheduled-task.md`](../deploy/native/chatgpt-scheduled-task.md) to create a recurring **ChatGPT Scheduled Task** / **Codex Cloud Automation**.

**Tradeoffs vs. Option 1:**
- Pros: Zero server setup, zero OAuth maintenance.
- Cons: Managed across two separate vendor UIs, no unified `config.toml`, no smart active-window guardrails, and ChatGPT Tasks can auto-pause if unread for extended periods.

---

## Option 3: Docker / Persistent VPS / Fly.io / Home Server

```bash
cp config.example.toml config.toml
# Edit config.toml to set timezone and schedule
docker compose -f deploy/docker/docker-compose.yml up -d
```
Mount persistent volumes for `~/.codex`, `~/.gemini`, and `~/.local/state/windowshift` so OAuth tokens and run state survive container restarts.

---

## Option 4: GitHub Actions (Private Repo Only)

A ready template is provided at [`.github/workflows/schedule.yml`](../.github/workflows/schedule.yml).

**Known caveats:**
1. **Cron jitter:** GitHub Actions scheduled workflows routinely fire 5–30+ minutes late during peak UTC windows.
2. **Ephemeral token rotation:** Codex's `auth.json` uses rotating refresh tokens. Reusing a static `CODEX_AUTH_JSON` secret across runs will eventually cause `refresh_token_invalidated` unless you persist the updated token back to an encrypted store after every run.

Because of these two caveats, **Option 1 (GCP Always Free `e2-micro`)** is strongly recommended for day-to-day reliability.
