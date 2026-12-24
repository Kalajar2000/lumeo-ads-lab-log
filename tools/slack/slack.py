"""Small Slack helper for the Lumeo bots (no extra packages).

Two ways to post, picked from the env:
  SLACK_BOT_TOKEN (xoxb-..., scope chat:write) + a channel id  -> chat.postMessage, can reply in threads
  a channel webhook URL (hooks.slack.com/...)                  -> one message, no threads
The bot token is preferred because every ad gets its own thread, so the CS and editor are tagged on it.
"""
import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error
import urllib.request as _ur

# Lumeo Team workspace (lumeo-team-workspace.slack.com) channel ids, used when no *_CHANNEL secret is set.
CHANNELS = {
    "SLACK_EDITING_CHANNEL": "C0CT7ABLMST",   # #lumeo-editing
    "SLACK_BRIEFS_CHANNEL": "C0CTSCP2HS8",    # #lumeo-briefs
    "SLACK_RESULTS_CHANNEL": "C0CTLNT07AS",   # #lumeo-results
    "SLACK_BOTS_CHANNEL": "C0CTNGP8U02",      # #lumeo-bots (private, Lumeo Bot invited)
    "SLACK_INSPO_CHANNEL": "C0CTNGG5D50",     # #inspo-swipe-file
}
_USERS = None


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
        self.channel = os.environ.get(channel_env, "").strip() or CHANNELS.get(channel_env, "")
        self.webhook = os.environ.get(webhook_env, "").strip()
        self.threads = bool(self.token and self.channel)

    @property
    def ready(self):
        return self.threads or bool(self.webhook)

    def post(self, text, thread_ts=None, blocks=None):
        """Posts text (and optional Block Kit blocks); returns the message ts when a bot token is used."""
        if self.threads:
            body = {"channel": self.channel, "text": text, "unfurl_links": False, "unfurl_media": False}
            if blocks:
                body["blocks"] = blocks
            if thread_ts:
                body["thread_ts"] = thread_ts
            res = _post("https://slack.com/api/chat.postMessage", body, self.token)
            time.sleep(1.1)   # chat.postMessage allows about 1 message a second per channel
            return res.get("ts")
        _post(self.webhook, {"text": text, "unfurl_links": False})
        time.sleep(1)
        return None

    def can_upload(self):
        """True when the bot token has the files:write scope."""
        if not self.threads:
            return False
        req = urllib.request.Request("https://slack.com/api/auth.test", data=b"", headers={"Authorization": "Bearer " + self.token})
        with urllib.request.urlopen(req, timeout=30) as r:
            return "files:write" in (r.headers.get("x-oauth-scopes") or "").replace(" ", "").split(",")

    def upload(self, data, filename, text):
        """Posts a file with text above it. Slack plays videos in place. Raises RuntimeError when Slack refuses.

        The bot must be a member of the channel, also in public ones."""
        def call(method, **args):
            req = urllib.request.Request("https://slack.com/api/" + method, data=urllib.parse.urlencode(args).encode(),
                                         headers={"Authorization": "Bearer " + self.token})
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.loads(r.read())
            if not res.get("ok"):
                raise RuntimeError(f"{method}: {res.get('error')}")
            return res

        up = call("files.getUploadURLExternal", filename=filename, length=len(data))
        req = urllib.request.Request(up["upload_url"], data=data, headers={"Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=300) as r:
            r.read()
        call("files.completeUploadExternal", files=json.dumps([{"id": up["file_id"], "title": filename}]),
             channel_id=self.channel, initial_comment=text)
        time.sleep(20)   # Slack shares the file some seconds later (6 was too short), so wait to keep the posts in order


def _slack_users():
    """name (lowercase, no spaces) -> Slack user id, from users.list (bot scope users:read)."""
    global _USERS
    if _USERS is not None:
        return _USERS
    _USERS = {}
    token = os.environ.get("SLACK_BOT_TOKEN", "").strip()
    if not token:
        return _USERS
    try:
        req = _ur.Request("https://slack.com/api/users.list?limit=500",
                          headers={"Authorization": "Bearer " + token, "User-Agent": "lumeo-slack-bot"})
        res = json.loads(_ur.urlopen(req, timeout=30).read())
    except Exception as e:  # tagging by name still works without it
        print(f"users.list failed: {e}")
        return _USERS
    for u in res.get("members", []):
        if u.get("deleted") or u.get("is_bot"):
            continue
        prof = u.get("profile") or {}
        for n in (u.get("name"), prof.get("display_name"), prof.get("real_name"),
                  (prof.get("real_name") or "").split(" ")[0]):
            if n:
                _USERS.setdefault(n.lower().replace(" ", ""), u["id"])
    return _USERS


def mention(person):
    """<@U123> when we know the Slack id (people.json, else matched by name in the workspace), else the name."""
    person = person or {}
    sid = person.get("slack")
    if not sid and person.get("name"):
        users = _slack_users()
        for k in [person["name"]] + person.get("aliases", []):
            sid = users.get(k.lower().replace(" ", ""))
            if sid:
                break
    return f"<@{sid}>" if sid else person.get("name", "someone")


def link(url, text):
    return f"<{url}|{text}>"
