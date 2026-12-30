#!/usr/bin/env python3
"""Sample winner posts in #lumeo-bots only, nobody tagged: checks the ad link and picture. Branch-only test."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline as P  # noqa: E402
from slack import Slack  # noqa: E402

P.mention = lambda p: p.get("name") or "?"   # plain names, no tags
bots = Slack("SLACK_BOTS_CHANNEL", "")
lab = json.load(open(os.path.join(P.ROOT, "lab.json")))
hooks = json.load(open(os.path.join(P.ROOT, "hooks.json"))).get("ads", {})
for key in ("VS-1144", "#1081"):
    c = next(c for c in lab["concepts"] if c["key"] == key)
    emo, label = P.WIN_VERDICTS.get(c["verdict"], ("🎯", "Winner"))
    line = (f"🧪 TEST {emo} *{label}: {P.code_of(c)}* ({c.get('angle')})\n"
            f"${c['spend']:,.0f} spent at {c['roas']:.2f} ROAS, {c['share']:.0%} of account spend")
    b = P.ad_block(c, hooks, {}, line)
    print(json.dumps(b, ensure_ascii=False))
    P.post(bots, f"🧪 TEST {label}: {P.code_of(c)}", blocks=[b])
