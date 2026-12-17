"""Optional webhook notifications using Python stdlib urllib only."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from windowshift.config import NotificationConfig


def send_notification(
    config: NotificationConfig,
    *,
    title: str,
    message: str,
    ok: bool,
    timeout_seconds: int = 10,
) -> tuple[bool, str]:
    """Send a notification if enabled and matching success/failure policy."""
    if not config.enabled:
        return True, "notifications disabled"
    if ok and not config.notify_on_success:
        return True, "success notifications disabled"
    if not ok and not config.notify_on_failure:
        return True, "failure notifications disabled"

    try:
        req = _build_request(config, title=title, message=message, ok=ok)
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            status = getattr(resp, "status", 200)
            if 200 <= status < 300:
                return True, f"sent ({status})"
            return False, f"webhook returned HTTP {status}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return False, f"notification failed: {exc}"


def _build_request(
    config: NotificationConfig,
    *,
    title: str,
    message: str,
    ok: bool,
) -> urllib.request.Request:
    if config.kind == "ntfy":
        return urllib.request.Request(
            url=config.url,
            data=message.encode("utf-8"),
            headers={
                "Title": title,
                "Priority": "default" if ok else "high",
                "Tags": "white_check_mark" if ok else "warning",
            },
            method="POST",
        )

    if config.kind == "discord":
        payload = {"content": f"**{title}**\n{message}"}
        return _json_request(config.url, payload)

    if config.kind == "telegram":
        payload = {
            "chat_id": config.telegram_chat_id,
            "text": f"{title}\n{message}",
        }
        return _json_request(config.url, payload)

    # Generic JSON webhook
    payload = {"title": title, "message": message, "ok": ok}
    return _json_request(config.url, payload)


def _json_request(url: str, payload: dict[str, object]) -> urllib.request.Request:
    body = json.dumps(payload).encode("utf-8")
    return urllib.request.Request(
        url=url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
