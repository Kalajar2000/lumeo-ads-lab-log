"""Daily ad inspiration posts for #inspo-swipe-file.

A scheduled Claude task picks the ads (see tools/slack/inspo/README.md) and pushes
tools/slack/inspo/picks/<YYYY-MM-DD>.json. That push starts .github/workflows/inspo.yml, which posts them as Eros.

  python3 tools/slack/inspo.py save-image <url> <name>   save a small copy of an image whose link expires
  python3 tools/slack/inspo.py check <picks.json>        validate before pushing
  python3 tools/slack/inspo.py post <picks.json>         post ("mode": "sample" -> #lumeo-bots, "live" -> #inspo-swipe-file)
  python3 tools/slack/inspo.py watch                     warn in #lumeo-bots when today's picks never arrived
"""
import datetime
import io
import json
import os
import re
import sys
import urllib.request
from zoneinfo import ZoneInfo

from slack import Slack, link

HERE = os.path.dirname(os.path.abspath(__file__))
INSPO = os.path.join(HERE, "inspo")
STATE = os.path.join(INSPO, "state.json")
RAW = "https://raw.githubusercontent.com/{repo}/{ref}/tools/slack/inspo/{path}"

# key -> (title, fewest picks, big pictures). Order here is the order in the channel.
POSTS = {
    "any_brand": ("🔥 Viral ads, any brand", 3, False),
    "supplements": ("💊 Big supplement ads", 3, False),
    "statics": ("🖼️ Statics", 5, True),
}
REQUIRED = ("id", "brand", "hook", "image", "url", "stats", "steal", "source")
SOURCES = ("Gethookd", "Trendtrack", "Foreplay")
# Santi, 24 Dec: no competitor ads. Our own ads don't belong here either.
BLOCKED = ("lumeo", "semex", "maxxm", "popstar", "your nectar", "baker's organics", "bakers organics",
           "true healthy man", "mars men", "primal viking", "beyond alpha")
KEEP_DAYS = 365


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {"seen": {}, "posted": {}}


def save_state(state):
    cut = (datetime.date.today() - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    state["seen"] = {k: d for k, d in state["seen"].items() if d >= cut}
    state["posted"] = {d: v for d, v in state["posted"].items() if d >= cut}
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write("\n")


def ad_key(ad_id):
    """Meta ad ids are the same in every tool, so facebook_123 (Trendtrack) and 123 (Foreplay) match."""
    return str(ad_id).strip().lower().removeprefix("facebook_")


def brand_key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def problems(data, state):
    """Everything that should stop the picks from going out."""
    out = []
    try:
        datetime.date.fromisoformat(data.get("date", ""))
    except ValueError:
        out.append("date must be YYYY-MM-DD")
    if data.get("mode") not in ("sample", "live"):
        out.append('mode must be "sample" or "live"')
    ids, brands = set(), set()
    for key, (title, fewest, _) in POSTS.items():
        picks = data.get("posts", {}).get(key, [])
        # Fewer picks are fine only when "notes" says why, for example a tool that did not answer.
        if len(picks) < fewest and not data.get("notes"):
            out.append(f"{key}: {len(picks)} picks, needs {fewest}")
        for p in picks:
            name = f"{key} / {p.get('brand', '?')}"
            missing = [f for f in REQUIRED if not str(p.get(f, "")).strip()]
            if missing:
                out.append(f"{name}: missing {', '.join(missing)}")
                continue
            if p["source"] not in SOURCES:
                out.append(f"{name}: unknown source {p['source']}")
            if any(b in p["brand"].lower() for b in BLOCKED):
                out.append(f"{name}: competitor or our own ad")
            k, b = ad_key(p["id"]), brand_key(p["brand"])
            if k in ids or b in brands:
                out.append(f"{name}: twice on the same day")
            ids.add(k)
            brands.add(b)
            if data.get("mode") == "live" and state["seen"].get(k, data.get("date")) != data.get("date"):
                out.append(f"{name}: already posted on {state['seen'][k]}")
            if not p["url"].startswith("https://"):
                out.append(f"{name}: url must be https")
            if p["image"].startswith("img/"):
                if not os.path.exists(os.path.join(INSPO, p["image"])):
                    out.append(f"{name}: {p['image']} is not saved")
            elif not p["image"].startswith("https://"):
                out.append(f"{name}: image must be https or img/...")
            elif "expires=" in p["image"]:
                out.append(f"{name}: image link expires, run save-image")
    extra = set(data.get("posts", {})) - set(POSTS)
    if extra:
        out.append(f"unknown posts: {', '.join(sorted(extra))}")
    return out


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def image_url(path):
    if path.startswith("https://"):
        return path
    return RAW.format(repo=os.environ.get("GITHUB_REPOSITORY", "Kalajar2000/lumeo-ads-lab-log"),
                      ref=os.environ.get("IMAGE_REF") or "main", path=path)


def build(key, picks, date, sample):
    title, _, big = POSTS[key]
    day = datetime.date.fromisoformat(date).strftime("%a %-d %b")
    head = f"{title} · {day}"
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": ("SAMPLE · " if sample else "") + head}}]
    for i, p in enumerate(picks, 1):
        links = [link(p["url"], "🖼️ Open" if big else "▶️ Watch")]
        if p.get("library_url"):
            links.append(link(p["library_url"], "Ad Library"))
        text = (f"*{i}. {esc(p['brand'])}*\n“{esc(p['hook'])}”\n📈 {esc(p['stats'])}\n"
                f"💡 *Steal:* {esc(p['steal'])}\n{' · '.join(links)} · {p['source']}")
        section = {"type": "section", "text": {"type": "mrkdwn", "text": text}}
        img = {"type": "image", "image_url": image_url(p["image"]), "alt_text": f"{p['brand']} ad"}
        blocks.append({"type": "divider"})
        if big:
            blocks += [section, img]
        else:
            blocks.append({**section, "accessory": img})
    return head, blocks


def post(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    dry = os.environ.get("DRY_RUN") == "1"
    bots = Slack("SLACK_BOTS_CHANNEL", "SLACK_BOTS_WEBHOOK")
    state = load_state()
    bad = problems(data, state)
    if bad:
        msg = f"⚠️ Inspo picks {data.get('date')} not posted:\n" + "\n".join("• " + b for b in bad)
        if not dry:
            bots.post(esc(msg))
        raise SystemExit(msg)
    sample = data["mode"] == "sample"
    channel = bots if sample else Slack("SLACK_INSPO_CHANNEL", "SLACK_INSPO_WEBHOOK")
    done = state["posted"].setdefault(data["date"], [])
    for key in POSTS:
        picks = data["posts"].get(key, [])
        if not picks or (not sample and key in done):
            continue
        text, blocks = build(key, picks, data["date"], sample)
        if dry:
            print(json.dumps({"text": text, "blocks": blocks}, ensure_ascii=False, indent=1))
            continue
        channel.post(text, blocks=blocks)
        print(f"posted {key}: {len(picks)}")
        if not sample:
            done.append(key)
            state["seen"].update({ad_key(p["id"]): data["date"] for p in picks})
            save_state(state)   # after every post, so a re-run never repeats one
    if data.get("notes") and not dry:
        bots.post(f"ℹ️ Inspo {data['date']}: {esc(data['notes'])}")


def watch():
    today = datetime.datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
    missing = [k for k in POSTS if k not in load_state()["posted"].get(today, [])]
    if missing:
        Slack("SLACK_BOTS_CHANNEL", "SLACK_BOTS_WEBHOOK").post(
            f"⚠️ Inspo {today}: nothing posted yet for {', '.join(missing)}. Check the scheduled task in Santi's Claude.")
    print("missing:", missing)


def save_image(url, name):
    from PIL import Image   # only the picking task needs Pillow, the workflow doesn't
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        im = Image.open(io.BytesIO(r.read())).convert("RGB")
    im.thumbnail((640, 960))
    rel = f"img/{re.sub(r'[^a-zA-Z0-9_-]', '-', name)}.jpg"
    os.makedirs(os.path.join(INSPO, "img"), exist_ok=True)
    im.save(os.path.join(INSPO, rel), quality=80, optimize=True)
    print(rel)


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "save-image" and len(argv) == 3:
        save_image(argv[1], argv[2])
    elif cmd == "check" and len(argv) == 2:
        with open(argv[1], encoding="utf-8") as f:
            bad = problems(json.load(f), load_state())
        print("\n".join(bad) or "ok")
        sys.exit(1 if bad else 0)
    elif cmd == "post" and len(argv) == 2:
        post(argv[1])
    elif cmd == "watch":
        watch()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
