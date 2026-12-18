#!/usr/bin/env python3
"""Sample of every bot post, tagging Santi and Richard. Run from slack.yml with test = true."""
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline as P  # noqa: E402
from slack import Slack, mention  # noqa: E402

SANTI = {"name": "Santi", "aliases": ["santiago"]}
RICHARD = {"name": "Richard"}
ed = Slack("SLACK_EDITING_CHANNEL", "")
res = Slack("SLACK_RESULTS_CHANNEL", "")
t = {"name": "V9999_W51_TEST_CS-santi_ED-richard", "url": "https://app.clickup.com/"}
ts = P.start_thread(ed, t, "video - editing", [SANTI], [RICHARD])
for st in ("video - review", "video - revision needed"):
    P.post(ed, P.stage_reply(st, [SANTI], [RICHARD]), thread=ts)
P.post(ed, f"⏰ *video - editing, 5d in this stage, 2d past due*. {mention(RICHARD)} {mention(SANTI)} "
           "can you move it forward today?", thread=ts)
P.post(ed, P.stage_reply("ready to launch", [SANTI], [RICHARD]), thread=ts)

lab = json.load(open(os.path.join(P.ROOT, "lab.json")))
hooks = json.load(open(os.path.join(P.ROOT, "hooks.json"))).get("ads", {})
people = {"s": {"name": "Santi", "aliases": ["santiago"]}, "r": {"name": "Richard"}}
c = dict(next(c for c in lab["concepts"] if c["verdict"] == "breakthrough" and P.thumb(c, hooks)))
c.update(cs="Santi", editor="Richard")
line = (f"🔥 *TEST Breakthrough: {P.code_of(c)}* ({c.get('angle')})\n"
        f"${c['spend']:,.0f} spent at {c['roas']:.2f} ROAS, {c['share']:.0%} of account spend")
P.post(res, "🔥 TEST Breakthrough", blocks=[P.ad_block(c, hooks, people, line)])
# podium sample: seed verdicts so no real alerts fire, force Monday 11:00
lab_keys = {k["key"]: k.get("verdict") for k in lab["concepts"]}
orig = P.ad_block
P.ad_block = lambda c, h, p, line: orig(dict(c, cs="Santi", editor="Richard"), h, people, line)
P.run_results({"verdicts": lab_keys}, people, res, datetime(2026, 12, 21, 11, tzinfo=P.TZ))
print("Test posts sent")
