"""Ad inspiration posts for #inspo-swipe-file.

A scheduled Claude task picks the ads (see tools/slack/inspo/README.md) and pushes
tools/slack/inspo/picks/<YYYY-MM-DD>.json. That push starts .github/workflows/inspo.yml, which posts them as Eros.

  python3 tools/slack/inspo.py save-image <url> <name>   save a small copy of an image whose link expires
  python3 tools/slack/inspo.py check <picks.json>        validate before pushing
  python3 tools/slack/inspo.py post <picks.json>         post ("mode": "sample" -> #lumeo-bots, "live" -> #inspo-swipe-file)
  python3 tools/slack/inspo.py watch                     warn in #lumeo-bots when picks were due today and never arrived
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

# key -> (title, fewest picks, kind). "mixed" takes videos and pictures. Order here is the order in the channel.
POSTS = {
    "any_brand": ("🔥 Viral ads, any brand", 3, "video"),
    "supplements": ("💊 Big supplement ads", 3, "video"),
    "claymation": ("🏺 Claymation ads", 3, "video"),
    "competitors": ("🎯 Direct competitors", 3, "mixed"),
    "statics": ("🖼️ Statics", 5, "image"),
}
REQUIRED = ("id", "brand", "image", "url", "source")
SOURCES = ("Gethookd", "Trendtrack", "Foreplay")
OWN = "lumeo"   # Our own ads never go out
# Santi, 25 Dec: competitors get their own post, so they stay out of the other groups.
COMPETITORS = ("semex", "maxxm", "popstar", "your nectar", "baker's organics", "bakers organics", "true healthy man",
               "preggo", "nitro wood", "inno supps", "sperm worms", "load boost", "holy grail", "x-load", "mars men",
               "primal viking", "beyond alpha")
KEEP_DAYS = 365
MAX_VIDEO = 200 * 1024 * 1024   # Bigger videos go out as picture and link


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
            if OWN in p["brand"].lower():
                out.append(f"{name}: our own ad")
            if key != "competitors" and any(b in p["brand"].lower() for b in COMPETITORS):
                out.append(f"{name}: competitor, belongs in competitors")
            k, b = ad_key(p["id"]), brand_key(p["brand"])
            if k in ids or b in brands:
                out.append(f"{name}: twice on the same day")
            ids.add(k)
            brands.add(b)
            if data.get("mode") == "live" and state["seen"].get(k, data.get("date")) != data.get("date"):
                out.append(f"{name}: already posted on {state['seen'][k]}")
            if not p["url"].startswith("https://"):
                out.append(f"{name}: url must be https")
            if p.get("video") and not p["video"].startswith("https://"):
                out.append(f"{name}: video must be https")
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


def pick_text(i, p, label):
    # Santi, 24 Dec: no long texts, only whose ad it is and the link.
    return f"*{i}. {esc(p['brand'])}* · {link(p['url'], label)}"


def heading(key, date, sample):
    day = datetime.date.fromisoformat(date).strftime("%a %-d %b")
    head = f"{POSTS[key][0]} · {day}"
    return head, {"type": "header", "text": {"type": "plain_text", "text": ("SAMPLE · " if sample else "") + head}}


def pick_blocks(i, p, big):
    section = {"type": "section", "text": {"type": "mrkdwn", "text": pick_text(i, p, "Open the ad" if big else "Watch the ad")}}
    img = {"type": "image", "image_url": image_url(p["image"]), "alt_text": f"{p['brand']} ad"}
    return [section, img] if big else [{**section, "accessory": img}]


def build(key, picks, date, sample):
    head, top = heading(key, date, sample)
    blocks = [top]
    for i, p in enumerate(picks, 1):
        blocks += pick_blocks(i, p, not video_url(p) if POSTS[key][2] == "mixed" else POSTS[key][2] == "image")
    return head, blocks


def video_url(p):
    return p.get("video") or (p["url"] if p["url"].endswith(".mp4") else "")


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        kind = r.headers.get("Content-Type", "")
        if not kind.startswith("video/"):
            raise RuntimeError(f"link is not a video ({kind})")
        data = r.read(MAX_VIDEO + 1)
    if len(data) > MAX_VIDEO:
        raise RuntimeError("video is over 200 MB")
    return data


def post_videos(channel, key, picks, date, sample, posted):
    """One message per ad, so its video plays under its name. Returns why any ad went out as a picture instead."""
    head, top = heading(key, date, sample)
    channel.post(head, blocks=[top])
    failed = []
    for i, p in enumerate(picks, 1):
        if POSTS[key][2] == "mixed" and not video_url(p):
            channel.post(f"{i}. {p['brand']}", blocks=pick_blocks(i, p, True))
            posted(p)
            continue
        try:
            if not video_url(p):
                raise RuntimeError("no video link")
            channel.upload(download(video_url(p)), brand_key(p["brand"]) + ".mp4", pick_text(i, p, "Open the ad"))
        except (OSError, RuntimeError) as e:   # URLError and timeouts are OSError
            failed.append(f"{p['brand']}: {e}")
            channel.post(f"{i}. {p['brand']}", blocks=pick_blocks(i, p, False))
        posted(p)
    return failed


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
    videos = not dry and channel.can_upload()
    failed = []

    def posted(p):
        if not sample:
            state["seen"][ad_key(p["id"])] = data["date"]
            save_state(state)   # after every post, so a re-run never repeats one

    for key in POSTS:
        picks = data["posts"].get(key, [])
        if not sample:
            picks = [p for p in picks if ad_key(p["id"]) not in state["seen"]]
        if not picks or (not sample and key in done):
            continue
        text, blocks = build(key, picks, data["date"], sample)
        if dry:
            print(json.dumps({"text": text, "blocks": blocks}, ensure_ascii=False, indent=1))
            continue
        if videos and POSTS[key][2] != "image":
            failed += post_videos(channel, key, picks, data["date"], sample, posted)
        else:
            channel.post(text, blocks=blocks)
        print(f"posted {key}: {len(picks)}")
        if not sample:
            done.append(key)
            for p in picks:
                posted(p)
    if failed:
        print("\n".join(failed))
        bots.post(f"⚠️ Inspo {data['date']}: posted as picture and link, no video:\n" + "\n".join("• " + esc(f) for f in failed))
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
