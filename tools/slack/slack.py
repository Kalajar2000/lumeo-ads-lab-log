"""Small Slack helper for the Lumeo bots (no extra packages).

Two ways to post, picked from the env:
  SLACK_BOT_TOKEN (xoxb-..., scope chat:write) + a channel id  -> chat.postMessage, can reply in threads
  a channel webhook URL (hooks.slack.com/...)                  -> one message, no threads
The bot token is preferred because every ad gets its own thread, so the CS and editor are tagged on it.
"""
import json
import os
import time
import urllib.request
import urllib.error


def _post(url, body, token=None):
    headers = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "lumeo-slack-bot"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After", "5")) + 1)
                continue
            raise SystemExit(f"Slack -> {e.code}: {e.read()[:300]!r}")
        if not token:
            return {}
        res = json.loads(raw or b"{}")
        if res.get("ok"):
            return res
        if res.get("error") == "ratelimited":
            time.sleep(5)
            continue
        raise SystemExit(f"Slack {url.rsplit('/', 1)[-1]} -> {res.get('error')}")
    raise SystemExit("Slack kept rate limiting")


class Slack:
    def __init__(self, channel_env, webhook_env):
        self.token = os.environ.get("SLACK_BOT_TOKEN", "").strip()
        self.channel = os.environ.get(channel_env, "").strip()
        self.webhook = os.environ.get(webhook_env, "").strip()
        self.threads = bool(self.token and self.channel)

    @property
    def ready(self):
        return self.threads or bool(self.webhook)

    def post(self, text, thread_ts=None):
        """Posts text; returns the message ts when a bot token is used (else None)."""
        if self.threads:
            body = {"channel": self.channel, "text": text, "unfurl_links": False, "unfurl_media": False}
            if thread_ts:
                body["thread_ts"] = thread_ts
            res = _post("https://slack.com/api/chat.postMessage", body, self.token)
            time.sleep(1.1)   # chat.postMessage allows about 1 message a second per channel
            return res.get("ts")
        _post(self.webhook, {"text": text, "unfurl_links": False})
        time.sleep(1)
        return None


def mention(person):
    """<@U123> when we know the Slack id, else the plain name."""
    sid = (person or {}).get("slack")
    return f"<@{sid}>" if sid else (person or {}).get("name", "someone")


def link(url, text):
    return f"<{url}|{text}>"
