#!/usr/bin/env python3
"""Daily Discord pings for the Lumeo Creative Forge list.

Each day it posts one Discord message (channel webhook) that @mentions each assignee with
their tasks that are either:
  - overdue: the due day has passed, or
  - slow: sitting in the same status for longer than that status allows (STAGE_LIMITS),
    e.g. "V560 video - editing, 5d in this stage, 3d past due".
Read only on ClickUp. The Urgent priority for late editing tasks is done by native ClickUp
automations, not here.

Days in status come from ClickUp's time-in-status API (Total time in Status ClickApp);
if that is off, from the "Stage Entered" date field.

Env:
  CLICKUP_TOKEN    ClickUp personal API token (pk_...)
  DISCORD_WEBHOOK  Discord channel webhook URL
  DRY_RUN=1        print the message, post nothing
  FORCE=1          post even if today's message was already sent

Posts at most once per Madrid day (state.json keeps the date), so the workflow can fire
several times a day for reliability without spamming anyone.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
LIST_ID = "1100330000174593"          # Creative Forge
TZ = ZoneInfo("Europe/Madrid")
API = "https://api.clickup.com/api/v2"
STAGE_ENTERED_FIELD = "33a68afe-a3c8-4d2d-9217-950377943dd5"

# Statuses the bot ignores (finished, parked or not team work yet).
SKIP_STATUS_WORDS = ("idea", "testing", "winner", "loser", "fatigued", "hide", "live",
                     "launched", "complete", "closed", "done", "backlog", "paused")
# Max days in one status before it counts as slow. First keyword found in the status name wins.
STAGE_LIMITS = [("revision", 2), ("review", 2), ("editing", 3), ("brief", 3),
                ("ready to launch", 3)]
DEFAULT_LIMIT = 5


def clickup(method, path):
    req = urllib.request.Request(API + path, method=method)
    req.add_header("Authorization", os.environ["CLICKUP_TOKEN"])
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"ClickUp {method} {path} -> {e.code}: {e.read()[:300]!r}")
    raise RuntimeError(f"ClickUp {method} {path} kept failing")


def open_tasks():
    tasks, page = [], 0
    while True:
        res = clickup("GET", f"/list/{LIST_ID}/task?archived=false&include_closed=false&subtasks=true&page={page}")
        tasks += res.get("tasks", [])
        if res.get("last_page", True) or not res.get("tasks"):
            return [t for t in tasks if is_active(t)]
        page += 1


def is_active(task):
    st = task.get("status") or {}
    if st.get("type") in ("done", "closed"):
        return False
    name = (st.get("status") or "").lower()
    return not any(w in name for w in SKIP_STATUS_WORDS)


def status_since(tasks):
    """task id -> ms timestamp when it entered its current status (missing if unknown)."""
    since = {}
    try:
        for i in range(0, len(tasks), 100):
            q = urllib.parse.urlencode([("task_ids", t["id"]) for t in tasks[i:i + 100]])
            res = clickup("GET", f"/task/bulk_time_in_status/task_ids?{q}")
            for tid, v in res.items():
                s = ((v or {}).get("current_status") or {}).get("total_time", {}).get("since")
                if s:
                    since[tid] = int(s)
    except RuntimeError as e:
        print(f"Time in status not available ({e}); using the Stage Entered field")
    for t in tasks:
        if t["id"] not in since:
            f = next((c for c in t.get("custom_fields", []) if c.get("id") == STAGE_ENTERED_FIELD), None)
            if f and f.get("value"):
                since[t["id"]] = int(f["value"])
    return since


def day_diff(ms, now):
    return (now.date() - datetime.fromtimestamp(int(ms) / 1000, TZ).date()).days


def stage_limit(status):
    return next((d for k, d in STAGE_LIMITS if k in status), DEFAULT_LIMIT)


def short_name(task):
    # Task names are long naming strings (V560_W47_CS-..._PG-lumeo); the first part is enough.
    return task["name"].split("_")[0][:40] or task["name"][:40]


def find_flagged(tasks, since, now):
    """Rows (task, status, days_in_status or None, days_late or None) worth a ping."""
    rows = []
    for t in tasks:
        status = (t["status"]["status"] or "").lower()
        late = day_diff(t["due_date"], now) if t.get("due_date") else None
        late = late if late is not None and late >= 1 else None
        in_status = day_diff(since[t["id"]], now) if t["id"] in since else None
        slow = in_status is not None and in_status > stage_limit(status)
        if late or slow:
            rows.append((t, status, in_status, late))
    return rows


def build_message(rows, people, now):
    by_person, nobody = {}, []
    for row in rows:
        ids = [str(a["id"]) for a in row[0].get("assignees", [])]
        if not ids:
            nobody.append(row)
        for i in ids:
            by_person.setdefault(i, []).append(row)

    def score(row):
        return max(row[3] or 0, (row[2] or 0) - stage_limit(row[1]))

    def line(row):
        t, status, in_status, late = row
        bits = [status]
        if in_status is not None:
            bits.append(f"{in_status}d in this stage")
        if late:
            bits.append(f"{late}d past due")
        return f"- [{short_name(t)}](<{t['url']}>) " + ", ".join(bits)

    def who(pid, items):
        p = people.get(pid, {})
        if p.get("discord"):
            return f"<@{p['discord']}>"
        return p.get("name") or next((a.get("username") for r in items for a in r[0].get("assignees", [])
                                      if str(a["id"]) == pid), pid)

    blocks = []
    for pid, items in sorted(by_person.items(), key=lambda kv: -max(score(r) for r in kv[1])):
        items.sort(key=score, reverse=True)
        blocks.append(f"{who(pid, items)} ({len(items)})\n" + "\n".join(line(r) for r in items))
    if nobody:
        blocks.append("No assignee\n" + "\n".join(line(r) for r in sorted(nobody, key=score, reverse=True)))

    head = (f"**ClickUp check, {now:%a %d %b}**: {len(rows)} tasks are past due or stuck too long in one stage. "
            "Move them forward today, or fix the due date if it's wrong.")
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
        body = {"username": "ClickUp check", "content": c,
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
    now = datetime.now(TZ)
    today = now.date().isoformat()

    if state.get("last_post") == today and not force and not dry:
        print("Already posted today, skipping")
        return
    tasks = open_tasks()
    rows = find_flagged(tasks, status_since(tasks), now)
    print(f"{len(tasks)} active tasks, {len(rows)} past due or slow")
    if rows:
        chunks = build_message(rows, people, now)
        mention_ids = {people[str(a["id"])]["discord"] for r in rows for a in r[0].get("assignees", [])
                       if people.get(str(a["id"]), {}).get("discord")}
        print("\n---\n".join(chunks))
        if not dry:
            post_discord(chunks, mention_ids)
    if not dry:
        state["last_post"] = today
        json.dump(state, open(state_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    need = ("CLICKUP_TOKEN",) if os.environ.get("DRY_RUN") == "1" else ("CLICKUP_TOKEN", "DISCORD_WEBHOOK")
    for k in need:
        if not os.environ.get(k):
            sys.exit(f"Missing {k}. Add it under the repo's Settings > Secrets and variables > Actions.")
    main()
