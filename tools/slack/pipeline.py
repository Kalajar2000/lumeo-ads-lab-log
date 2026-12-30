#!/usr/bin/env python3
"""Lumeo Slack pipeline bot: ClickUp Creative Forge + the lab -> Slack.

Runs every 2 hours from .github/workflows/slack.yml. Each run:
  #lumeo-editing  one thread per video/static. The first message is "Start editing" (task reaches an
                  editing or design status) tagging the editor and CS. Review, revision, ready to launch
                  and the daily overdue/stuck check are replies in that same thread.
  #lumeo-results  Monday podium (top 3 of last week, with thumbnails) and an instant alert when the lab
                  marks a concept a spend winner, KPI winner or breakthrough for the first time.
  #lumeo-bots     errors.

The first run only records where every task is (no flood of old posts).
State lives in tools/slack/state.json (committed by the workflow).

Env: CLICKUP_TOKEN, SLACK_BOT_TOKEN, DRY_RUN=1 (print only). Channel ids are built into
tools/slack/slack.py; SLACK_*_CHANNEL secrets override them.
"""
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta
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
EDIT_WORDS = ("editing", "design")            # brief is done and with the editor
THUMBS = LAB
WIN_VERDICTS = {"spend-winner": ("💰", "Spend winner"), "kpi-winner": ("🎯", "KPI winner"),
                "breakthrough": ("🔥", "Breakthrough")}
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
    rows = [(p, [p["name"].lower()] + [a.lower() for a in p.get("aliases", [])])
            for p in people.values() if isinstance(p, dict)]
    # exact name first, then prefixes: "joe" must not land on Joel just because it comes first
    for test in (lambda k: n == k, lambda k: n.startswith(k), lambda k: k.startswith(n)):
        for p, keys in rows:
            if n and any(k and test(k) for k in keys):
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


def stage_reply(status, cs, ed):
    """Thread reply for a stage change, or None when that stage gets no post."""
    c = " ".join(mention(p) for p in cs) or "CS"
    e = " ".join(mention(p) for p in ed) or "editor"
    if "revision" in status:
        return f"✏️ *Revision needed*. {e} back to you."
    if "review" in status:
        return f"👀 *Ready for review*. {c} take a look."
    if "ready to launch" in status:
        return f"🚀 *Ready to launch*. {c} it's yours to launch."
    if has(status, EDIT_WORDS):
        return f"🎬 *Back in editing*. {e}"
    return None


def short_name(name):
    """V1300_W50_... -> V1300. Santi: the full naming convention is too much in Slack."""
    m = re.match(r"\s*([A-Za-z]{1,4}\d+)", name or "")
    return m.group(1).upper() if m else (name or "").split("_")[0].strip()


def start_thread(ed_sl, t, status, cs, ed):
    e = " ".join(mention(p) for p in ed) or "no editor set"
    c = " ".join(mention(p) for p in cs) or "no CS set"
    return post(ed_sl, f"🎬 *Start editing: {short_name(t['name'])}*\nEditor {e}, you're up. CS {c}. "
                       f"{link(t['url'], 'Brief in ClickUp')}")


def run_tasks(state, people, editing, now):
    seen = state.setdefault("tasks", {})
    first_run = not seen
    tasks = all_tasks()
    print(f"{len(tasks)} tasks")
    for t in tasks:
        tid, status = t["id"], (t["status"]["status"] or "").lower()
        rec = seen.get(tid) or {"name": t["name"]}
        changed = rec.get("status") != status
        rec.update(name=t["name"])
        if first_run or not changed:
            rec["status"] = status
            seen[tid] = rec
            continue
        cs, ed = crew(t, people)
        if not rec.get("thread"):
            if has(status, EDIT_WORDS):
                rec["thread"] = start_thread(editing, t, status, cs, ed)
        else:
            msg = stage_reply(status, cs, ed)
            if msg:
                post(editing, msg, thread=rec["thread"])
        rec["status"] = status
        seen[tid] = rec
    if first_run:
        print("First run: recorded every task stage, no posts")
    return tasks


def run_overdue(state, people, editing, tasks, now):
    """Once per Madrid day from 9:00: overdue/stuck reply in each task's thread."""
    today = now.date().isoformat()
    if state.get("overdue_day") == today or now.hour < 9:
        return
    sys.path.insert(0, os.path.join(ROOT, "tools", "overdue"))
    import ping  # noqa: E402
    active = [t for t in tasks if ping.is_active(t)]
    rows = ping.find_flagged(active, ping.status_since(active), now)
    print(f"{len(active)} active tasks, {len(rows)} past due or slow")
    seen = state.setdefault("tasks", {})
    for r in sorted(rows, key=lambda r: -(r[3] or 0)):
        t = r[0]
        rec = seen.setdefault(t["id"], {"name": t["name"], "status": r[1]})
        cs, ed = crew(t, people)
        if not rec.get("thread"):
            rec["thread"] = start_thread(editing, t, r[1], cs, ed)
        tags = " ".join(mention(p) for p in (ed + [p for p in cs if p not in ed])) or "No assignee"
        post(editing, f"⏰ *{ping.row_bits(r)}*. {tags} can you move it forward today?", thread=rec["thread"])
    state["overdue_day"] = today


def thumb(c, hooks):
    """Public URL of a frame of the concept's top ad (lab thumbs), or None."""
    # top_ads match by name: hooks.json can still hold a concept's old key after a rename (29 Dec)
    own = [n for n, a in hooks.items() if a.get("k") == c["key"]]
    for name in c.get("top_ads", []) + own:
        if (hooks.get(name) or {}).get("t"):
            return THUMBS + hooks[name]["t"]
    return None


def code_of(c):
    return ("S" if c.get("family") == "static" else "V") + re.sub(r"^(#|VS-|[SVN](?=\d))", "", c["key"])   # keys are #1081, VS-1035 or S1146: never SVS-1035 or SS1146


def renamed_from(key, won, live):
    """Keys the same concept was announced under before a credit fix renamed it (S1146 -> VS-1146).
    Only keys that left the lab count: S1117 and VS-1117 can both be live as separate concepts."""
    def num(k):
        m = re.match(r"(?:#|VS-|[SVN])(\d+)$", k)
        return m and m.group(1)
    n = num(key)
    return [k for k in won if n and k != key and k not in live and num(k) == n]


_MEDIA = None


def media():
    """Scorecards' media.json (ad name -> Meta ids, post id, fb.me preview link). slack.yml downloads it."""
    global _MEDIA
    if _MEDIA is None:
        f = os.path.join(ROOT, "tools", "ads", "raw", "media.json")
        try:
            _MEDIA = json.load(open(f)) if os.path.exists(f) else {}
        except ValueError:
            _MEDIA = {}
    return _MEDIA


def ad_link(c, hooks):
    """Link to the concept's top ad: the real Facebook post (likes, comments) when media.json has its post id
    (Santi, 29 Dec), else the fb.me preview, else None."""
    m = media()
    names = c.get("top_ads", []) + [n for n, a in hooks.items() if a.get("k") == c["key"]]
    for n in names:
        if re.fullmatch(r"\d+_\d+", str((m.get(n) or {}).get("post") or "")):
            return "https://www.facebook.com/" + m[n]["post"]
    for n in names:
        if (m.get(n) or {}).get("preview"):
            return m[n]["preview"]
    return None


def batch_of(c):
    """What to type in Meta / Triple Whale search (Victor, 24 Dec). The bare number finds every name the
    concept has run under: DCT#398 sets, ad 398 v1 ads, V1033_W49 and S1035 sets."""
    if c["key"].startswith("Creator: "):
        return c["key"][9:]
    return re.sub(r"\D", "", c["key"]) or c["key"]


def ad_block(c, hooks, people, line):
    url = ad_link(c, hooks)
    line += f"\n🔎 Batch *{batch_of(c)}*" + (f" · {link(url, '▶️ Watch the ad')}" if url else "")
    ppl = tags([person(c.get("cs"), people)] if c.get("cs") else [],
               [person(c.get("editor"), people)] if c.get("editor") else [])
    if c["key"].startswith("Creator: "):   # nobody on the team gets creator ads (Santi, 22 Dec)
        ppl = "Creator ad"
    b = {"type": "section", "text": {"type": "mrkdwn", "text": f"{line}\n{ppl}"}}
    url = thumb(c, hooks)
    if url:
        b["accessory"] = {"type": "image", "image_url": url, "alt_text": code_of(c)}
    return b


def run_results(state, people, results, now):
    lab = json.load(open(os.path.join(ROOT, "lab.json")))
    hooks = (json.load(open(os.path.join(ROOT, "hooks.json"))) or {}).get("ads", {})
    # instant winner / breakthrough alerts
    won = state.setdefault("verdicts", {})
    seed = not won
    live = {c["key"] for c in lab.get("concepts", [])}
    for c in lab.get("concepts", []):
        v = c.get("verdict")
        if v not in WIN_VERDICTS or won.get(c["key"]) == v:
            continue
        repeat = any(won[k] == v for k in renamed_from(c["key"], won, live))
        won[c["key"]] = v
        if seed or repeat:
            continue
        emo, label = WIN_VERDICTS[v]
        roas = f"{c['roas']:.2f}" if c.get("roas") is not None else "n/a"
        line = (f"{emo} *{label}: {code_of(c)}* ({c.get('angle') or 'no angle'})\n"
                f"${c['spend']:,.0f} spent at {roas} ROAS, {c.get('share', 0):.0%} of account spend")
        post(results, f"{emo} {label}: {code_of(c)}", blocks=[ad_block(c, hooks, people, line)])
    # Monday podium, once per week, after the lab has the full week
    week = lab.get("last_week")
    if lab.get("last_week_partial"):
        week = (datetime.fromisoformat(week) - timedelta(days=7)).date().isoformat()
    if now.weekday() != 0 or now.hour < 10 or state.get("podium_week") == week:
        return
    rows = []
    for c in lab.get("concepts", []):
        s = next((x for x in c.get("series", []) if x["w"] == week), None)
        if s and s["spend"] >= 100:
            rows.append((c, s))
    kpi = [r for r in rows if r[1]["rev"] >= lab["rules"]["bar"] * r[1]["spend"]]
    top = sorted(kpi or rows, key=lambda r: -r[1]["spend"])[:3]
    if not top:
        return
    total = sum(r[1]["spend"] for r in rows)
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": f"🏆 Podium, week of {week}"}},
              {"type": "context", "elements": [{"type": "mrkdwn", "text":
               f"Top {len(top)} ads at {lab['rules']['bar']} ROAS or better by spend. {link(LAB, 'Full lab')}"}]}]
    for medal, (c, s) in zip(("🥇", "🥈", "🥉"), top):
        roas = s["rev"] / s["spend"] if s["spend"] else 0
        line = (f"{medal} *{code_of(c)}* ({c.get('angle') or 'no angle'})\n"
                f"${s['spend']:,.0f} spent at {roas:.2f} ROAS, {s['spend'] / total:.0%} of spend")
        blocks.append(ad_block(c, hooks, people, line))
    post(results, f"🏆 Podium, week of {week}", blocks=blocks)
    state["podium_week"] = week


def run(state, people, editing, results, now):
    tasks = run_tasks(state, people, editing, now)
    run_overdue(state, people, editing, tasks, now)
    run_results(state, people, results, now)


def post(sl, text, thread=None, blocks=None):
    print(("  [thread] " if thread else "") + text.replace("\n", " | ") + (" [+blocks]" if blocks else ""))
    if DRY:
        return thread or "dry"
    return sl.post(text, thread_ts=thread, blocks=blocks)


def migrate(state):
    """v2: briefs threads are gone; reuse the overdue bot's #lumeo-editing threads (17 Dec)."""
    if state.get("v") == 2:
        return
    for rec in state.get("tasks", {}).values():
        rec.pop("thread", None)
        rec.pop("live", None)
    old = os.path.join(ROOT, "tools", "overdue", "state.json")
    if os.path.exists(old):
        for tid, v in (json.load(open(old)).get("slack_threads") or {}).items():
            state.setdefault("tasks", {}).setdefault(tid, {"name": v.get("name")})["thread"] = v["ts"]
    state.pop("links_day", None)
    state["v"] = 2


def main():
    if not os.environ.get("CLICKUP_TOKEN"):
        sys.exit("Missing CLICKUP_TOKEN")
    people = json.load(open(os.path.join(ROOT, "tools", "overdue", "people.json")))
    state_path = os.path.join(HERE, "state.json")
    state = json.load(open(state_path)) if os.path.exists(state_path) else {}
    editing = Slack("SLACK_EDITING_CHANNEL", "")
    results = Slack("SLACK_RESULTS_CHANNEL", "")
    migrate(state)
    if not DRY and not (editing.threads and results.threads):
        sys.exit("Missing the SLACK_BOT_TOKEN secret (Lumeo Bot app, OAuth & Permissions page).")
    try:
        run(state, people, editing, results, datetime.now(TZ))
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
