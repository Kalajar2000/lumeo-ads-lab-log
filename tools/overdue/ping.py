#!/usr/bin/env python3
"""Daily overdue pings for the Lumeo Creative Forge list.

Reads open tasks with a due date in the past from ClickUp, posts one Discord message
(via a channel webhook) that @mentions each assignee with their overdue tasks, and flags
tasks that sit in video editing 3+ days past due as Urgent priority (red flag in ClickUp).
When such a task leaves editing or gets a new due date, the bot puts back the priority it had.

Env:
  CLICKUP_TOKEN    ClickUp personal API token (pk_...)
  DISCORD_WEBHOOK  Discord channel webhook URL
  DRY_RUN=1        print the message and planned priority changes, change nothing
  FORCE=1          post even if today's message was already sent

Posts at most once per Madrid day (state.json keeps the date), so the workflow can fire
several times a day for reliability without spamming anyone.
"""
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
LIST_ID = "1100330000174593"          # Creative Forge
TZ = ZoneInfo("Europe/Madrid")
URGENT_AFTER_DAYS = 3                 # Alex's ask: overdue 3+ days in editing -> red
URGENT_STATUS_WORDS = ("editing",)    # status names containing any of these
SKIP_STATUS_WORDS = ("testing", "winner", "loser", "fatigued", "hide", "live", "launched", "complete", "closed")
API = "https://api.clickup.com/api/v2"


def clickup(method, path, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Authorization", os.environ["CLICKUP_TOKEN"])
    req.add_header("Content-Type", "application/json")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            raise SystemExit(f"ClickUp {method} {path} -> {e.code}: {e.read()[:300]!r}")
    raise SystemExit(f"ClickUp {method} {path} kept failing")


def overdue_tasks(now_ms):
    tasks, page = [], 0
    while True:
        res = clickup("GET", f"/list/{LIST_ID}/task?archived=false&include_closed=false&subtasks=true"
                             f"&due_date_lt={now_ms}&page={page}")
        tasks += res.get("tasks", [])
        if res.get("last_page", True) or not res.get("tasks"):
            return tasks
        page += 1


def is_open(task):
    st = task.get("status") or {}
    if st.get("type") in ("done", "closed"):
        return False
    name = (st.get("status") or "").lower()
    return not any(w in name for w in SKIP_STATUS_WORDS)


def days_late(due_ms, now):
    due = datetime.fromtimestamp(int(due_ms) / 1000, TZ).date()
    return (now.date() - due).days


def short_name(task):
    # Task names are long naming strings (V560_W47_CS-..._PG-lumeo); the first part is enough.
    return task["name"].split("_")[0][:40] or task["name"][:40]


def build_message(rows, people, today):
    """rows: list of (task, days, status). Returns list of Discord message chunks."""
    by_person, nobody = {}, []
    for task, days, status in rows:
        ids = [str(a["id"]) for a in task.get("assignees", [])]
        if not ids:
            nobody.append((task, days, status))
        for i in ids:
            by_person.setdefault(i, []).append((task, days, status))

    def line(task, days, status):
        late = "due today" if days <= 0 else f"{days}d late"
        flag = " **(red)**" if days >= URGENT_AFTER_DAYS and any(w in status for w in URGENT_STATUS_WORDS) else ""
        return f"- [{short_name(task)}](<{task['url']}>) {status}, {late}{flag}"

    blocks = []
    for pid, items in sorted(by_person.items(), key=lambda kv: -max(d for _, d, _ in kv[1])):
        p = people.get(pid, {})
        who = f"<@{p['discord']}>" if p.get("discord") else (p.get("name") or next(
            (a.get("username") for t, _, _ in items for a in t.get("assignees", []) if str(a["id"]) == pid), pid))
        items.sort(key=lambda x: -x[1])
        blocks.append(f"{who} ({len(items)})\n" + "\n".join(line(*x) for x in items))
    if nobody:
        blocks.append("No assignee\n" + "\n".join(line(*x) for x in nobody))

    head = f"**Overdue in ClickUp, {today:%a %d %b}** ({len(rows)} tasks). Move it forward or fix the due date."
    chunks, cur = [], head
    for b in blocks:
        if len(cur) + len(b) + 2 > 1900:
            chunks.append(cur)
            cur = b
        else:
            cur += "\n\n" + b
    chunks.append(cur)
    return chunks


def post_discord(chunks, mention_ids):
    url = os.environ["DISCORD_WEBHOOK"]
    for c in chunks:
        body = {"username": "ClickUp overdue", "content": c,
                "allowed_mentions": {"parse": [], "users": sorted(mention_ids)[:100]}}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "lumeo-overdue-bot"})
        try:
            urllib.request.urlopen(req, timeout=30).read()
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Discord webhook -> {e.code}: {e.read()[:300]!r}")
        time.sleep(1)


def main():
    dry = os.environ.get("DRY_RUN") == "1"
    force = os.environ.get("FORCE") == "1"
    people = json.load(open(os.path.join(HERE, "people.json")))
    state_path = os.path.join(HERE, "state.json")
    state = json.load(open(state_path))
    flagged = state.setdefault("flagged", {})   # task id -> priority it had before the bot set Urgent

    now = datetime.now(TZ)
    today = now.date().isoformat()
    tasks = [t for t in overdue_tasks(int(time.time() * 1000)) if t.get("due_date") and is_open(t)]
    rows = [(t, days_late(t["due_date"], now), (t["status"]["status"] or "").lower()) for t in tasks]
    rows = [r for r in rows if r[1] >= 1]   # only tasks whose due day has fully passed
    print(f"{len(rows)} overdue open tasks")

    # Priority: Urgent for editing tasks 3+ days late; restore once they no longer qualify.
    should_flag = {t["id"]: t for t, d, s in rows
                   if d >= URGENT_AFTER_DAYS and any(w in s for w in URGENT_STATUS_WORDS)}
    for tid, t in should_flag.items():
        prio = (t.get("priority") or {}).get("id")
        if tid in flagged or str(prio) == "1":
            continue
        print(f"flag Urgent: {t['name'][:60]} (was {prio})")
        if not dry:
            clickup("PUT", f"/task/{tid}", {"priority": 1})
            flagged[tid] = int(prio) if prio else None
    for tid in [k for k in flagged if k not in should_flag]:
        before = flagged[tid]
        print(f"unflag {tid} -> priority {before}")
        if not dry:
            clickup("PUT", f"/task/{tid}", {"priority": before})
            del flagged[tid]

    if state.get("last_post") == today and not force:
        print("Already posted today, skipping Discord")
    elif not rows:
        print("Nothing overdue, no message")
        if not dry:
            state["last_post"] = today
    else:
        chunks = build_message(rows, people, now)
        mention_ids = {people[str(a["id"])]["discord"] for t, _, _ in rows for a in t.get("assignees", [])
                       if people.get(str(a["id"]), {}).get("discord")}
        print("\n---\n".join(chunks))
        if not dry:
            post_discord(chunks, mention_ids)
            state["last_post"] = today

    if not dry:
        json.dump(state, open(state_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    for k in ("CLICKUP_TOKEN",) + (() if os.environ.get("DRY_RUN") == "1" else ("DISCORD_WEBHOOK",)):
        if not os.environ.get(k):
            sys.exit(f"Missing {k}. Add it under the repo's Settings > Secrets and variables > Actions.")
    main()
