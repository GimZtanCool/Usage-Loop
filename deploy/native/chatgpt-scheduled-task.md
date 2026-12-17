# Zero-VM Cloud Setup: ChatGPT Scheduled Tasks / Codex Cloud

If you prefer **zero servers** for OpenAI Codex and have a **ChatGPT Plus, Pro, or Business** subscription, ChatGPT's built-in **Scheduled Tasks** run on OpenAI's cloud while your laptop is powered off and draw from your shared rolling 5-hour pool.

## Setup Steps
1. Open [chatgpt.com](https://chatgpt.com) signed into your ChatGPT subscription account.
2. Start a conversation using a model that supports **Scheduled Tasks** (or open the **Schedules / Tasks** panel in Settings).
3. Create a recurring task with this instruction:
   ```text
   Every weekday (Monday through Friday) at 6:00 AM America/Lima time, reply with exactly "OK" and nothing else.
   ```
4. Confirm the created schedule in your ChatGPT Tasks list and verify timezone accuracy.
5. *(Optional)* If you also want an afternoon roll, add a second task at `11:05 AM` (or use `windowshift` on a GCP Always Free `e2-micro` VM for automatic rolling & quiet-hour guardrails).

## Known Caveats
- ChatGPT Scheduled Tasks can **auto-pause** if outputs go unread for an extended period.
- Does not trigger Google Antigravity (`agy`).
- No unified config file or active-window deduplication.
