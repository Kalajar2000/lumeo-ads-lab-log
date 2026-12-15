#!/usr/bin/env python3
"""Lumeo Slack pipeline bot: ClickUp Creative Forge + the lab -> Slack, one thread per ad.

Runs a few times a day from .github/workflows/slack.yml. Each run:
  1. #lumeo-briefs: when a task first reaches editing or static design (brief handed to the editor),
     it starts a thread named after the task's ClickUp name (V1300_W50_...) tagging the CS and editor.
     Every later stage change (review, revision, ready to launch, testing, winner...) is a reply in
     that same thread, so the whole life of the ad sits in one place.
  2. #lumeo-results: "went live" post when a task first reaches testing, a post when the lab marks
     a concept as a spend winner, KPI winner or breakthrough for the first time, and once a day the
     scorecard + lab links.
  3. #lumeo-bots: errors, if SLACK_BOTS_CHANNEL is set.

The first run only records where every task is (no flood of old posts).
State lives in tools/slack/state.json (committed by the workflow).

Env: CLICKUP_TOKEN, SLACK_BOT_TOKEN, SLACK_BRIEFS_CHANNEL, SLACK_RESULTS_CHANNEL,
     SLACK_BOTS_CHANNEL (optional), DRY_RUN=1 (print only).
"""
import json
import os
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from slack import Slack, mention, link  # noqa: E402

LIST_ID = "1100330000174593"          # Creative Forge
API = "https://api.clickup.com/api/v2"
TZ = ZoneInfo("Europe/Madrid")
SCORECARDS = "https://kalajar2000.github.io/lumeo-scorecards/"
LAB = "https://kalajar2000.github.io/lumeo-ads-lab-log/"
HANDOFF_WORDS = ("editing", "design")          # brief is done and with the editor
LIVE_WORDS = ("testing",)
WIN_VERDICTS = {"spend-winner": "Spend winner", "kpi-winner": "KPI winner", "breakthrough": "Breakthrough"}
DRY = os.environ.get("DRY_RUN") == "1"


def clickup(path):
    req = urllib.request.Request(API + path, headers={"Authorization": os.environ["CLICKUP_TOKEN"]})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"ClickUp {path} -> {e.code}: {e.read()[:300]!r}")
    raise RuntimeError(f"ClickUp {path} kept failing")


def all_tasks():
    tasks, page = [], 0
    while True:
        res = clickup(f"/list/{LIST_ID}/task?archived=false&include_closed=true&subtasks=true&page={page}")
        tasks += res.get("tasks", [])
        if res.get("last_page", True) or not res.get("tasks"):
            return tasks
        page += 1


def field_names(task, name):
    """Names in a custom field called CS / Editor (dropdown, labels or people field)."""
    f = next((c for c in task.get("custom_fields", []) if (c.get("name") or "").strip().lower() == name), None)
    if not f or f.get("value") in (None, "", []):
        return []
    v, opts = f["value"], (f.get("type_config") or {}).get("options") or []
    if f.get("type") == "drop_down":
        o = next((o for o in opts if o.get("orderindex") == v or o.get("id") == v), None)
        return [o["name"]] if o else []
    if f.get("type") == "labels":
        return [o.get("label") or o.get("name") for o in opts if o.get("id") in v]
    if f.get("type") == "users":
        return [u.get("username") or "" for u in v]
    return [str(v)]


def person(name, people):
    n = (name or "").lower().replace(" ", "")
    for p in people.values():
        if not isinstance(p, dict):
            continue
        keys = [p["name"].lower()] + [a.lower() for a in p.get("aliases", [])]
        if any(n.startswith(k) or k.startswith(n) for k in keys if k and n):
            return p
    return {"name": name}


def crew(task, people):
    """(CS, editor) as people dicts. Statics: the CS also made it, so editor = CS."""
    cs = [person(n, people) for n in field_names(task, "cs")]
    ed = [person(n, people) for n in field_names(task, "editor")]
    if not cs and not ed:   # fields empty: fall back to assignees (synced to CS + editor)
        cs = [people.get(str(a["id"])) or {"name": a.get("username")} for a in task.get("assignees", [])]
    is_static = task["name"].upper().startswith("S") or "static" in task["status"]["status"].lower()
    if is_static and not ed:
        ed = cs
    return cs, ed


def tags(cs, ed):
    a = " ".join(mention(p) for p in cs) or "no CS set"
    b = " ".join(mention(p) for p in ed) or "no editor set"
    return f"CS {a}, editor {b}"


def has(status, words):
    return any(w in status for w in words)


def run(state, people, briefs, results, now):
    seen = state.setdefault("tasks", {})
    first_run = not seen
    tasks = all_tasks()
    print(f"{len(tasks)} tasks")
    for t in tasks:
        tid, status = t["id"], (t["status"]["status"] or "").lower()
        rec = seen.get(tid)
        if first_run or (rec is None and not has(status, HANDOFF_WORDS + LIVE_WORDS)):
            seen[tid] = {"status": status, "name": t["name"]}
            continue
        if rec and rec["status"] == status:
            continue
        rec = rec or {"name": t["name"]}
        cs, ed = crew(t, people)
        url = t["url"]
        # 1. brief thread in #lumeo-briefs
        if not rec.get("thread") and has(status, HANDOFF_WORDS + LIVE_WORDS):
            rec["thread"] = post(briefs, f"*{t['name']}*\nBrief is ready and with the editor ({status}). "
                                         f"{tags(cs, ed)}. {link(url, 'Open in ClickUp')}") or "posted"
        elif rec.get("thread"):
            th = None if rec["thread"] in ("posted", "dry") else rec["thread"]
            post(briefs, f"{'' if th else '*' + t['name'] + '* '}moved to *{status}*. {tags(cs, ed)}", thread=th)
        # 2. went live in #lumeo-results
        if has(status, LIVE_WORDS) and not rec.get("live"):
            post(results, f"Went live: *{t['name']}* ({tags(cs, ed)}). {link(url, 'ClickUp')}")
            rec["live"] = now.date().isoformat()
        rec.update(status=status, name=t["name"])
        seen[tid] = rec
    # 3. winners from the lab
    lab = json.load(open(os.path.join(ROOT, "lab.json")))
    won = state.setdefault("verdicts", {})
    seed = not won
    for c in lab.get("concepts", []):
        v = c.get("verdict")
        if v not in WIN_VERDICTS or won.get(c["key"]) == v:
            continue
        won[c["key"]] = v
        if seed:
            continue
        code = ("S" if c.get("family") == "static" else "V") + c["key"].lstrip("#")
        ppl = tags([person(c.get("cs"), people)] if c.get("cs") else [],
                   [person(c.get("editor"), people)] if c.get("editor") else [])
        roas = f"{c['roas']:.2f}" if c.get("roas") is not None else "n/a"
        post(results, f"*{WIN_VERDICTS[v]}*: {code} ({c.get('angle') or 'no angle'}), "
                      f"${c['spend']:,.0f} spent at {roas} ROAS. {ppl}. {link(LAB, 'Lab')}")
    # 4. daily links, once per Madrid day after 10:00
    today = now.date().isoformat()
    if state.get("links_day") != today and now.hour >= 10:
        post(results, f"Daily refresh, {now:%a %d %b}: {link(SCORECARDS, 'Scorecards')} and {link(LAB, 'Lab')} "
                      f"(data through {lab.get('window', {}).get('last', '?')}).")
        state["links_day"] = today
    if first_run:
        print("First run: recorded every task stage, no stage posts")


def post(sl, text, thread=None):
    print(("  [thread] " if thread else "") + text.replace("\n", " | "))
    if DRY:
        return thread or "dry"
    return sl.post(text, thread_ts=thread)


def main():
    if not os.environ.get("CLICKUP_TOKEN"):
        sys.exit("Missing CLICKUP_TOKEN")
    people = json.load(open(os.path.join(ROOT, "tools", "overdue", "people.json")))
    state_path = os.path.join(HERE, "state.json")
    state = json.load(open(state_path)) if os.path.exists(state_path) else {}
    briefs = Slack("SLACK_BRIEFS_CHANNEL", "SLACK_BRIEFS_WEBHOOK")
    results = Slack("SLACK_RESULTS_CHANNEL", "SLACK_RESULTS_WEBHOOK")
    if not DRY and not (briefs.ready and results.ready):
        sys.exit("Missing Slack secrets: SLACK_BOT_TOKEN + SLACK_BRIEFS_CHANNEL + SLACK_RESULTS_CHANNEL")
    try:
        run(state, people, briefs, results, datetime.now(TZ))
    except Exception:
        err = traceback.format_exc()
        bots = Slack("SLACK_BOTS_CHANNEL", "SLACK_BOTS_WEBHOOK")
        if bots.ready and not DRY:
            bots.post(f"Slack pipeline bot failed:\n```{err[-2500:]}```")
        raise
    finally:
        if not DRY:
            json.dump(state, open(state_path, "w"), indent=0, sort_keys=True)


if __name__ == "__main__":
    main()
