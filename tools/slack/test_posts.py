#!/usr/bin/env python3
"""One-off test: posts a sample of what each bot does in every Lumeo Slack channel,
tagging Santi and Richard. Run from the Slack workflow with test = true."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from slack import Slack, mention, link  # noqa: E402

SANTI = {"name": "Santi", "aliases": ["santiago"]}
RICHARD = {"name": "Richard"}
CU = "https://app.clickup.com/"
LAB = "https://kalajar2000.github.io/lumeo-ads-lab-log/"
SC = "https://kalajar2000.github.io/lumeo-scorecards/"
NAME = "V9999_W51_TEST_CS-santi_ED-richard"
s, r = mention(SANTI), mention(RICHARD)
print("Santi ->", s, "| Richard ->", r)

ed = Slack("SLACK_EDITING_CHANNEL", "")
ed.post(f"*TEST, ignore. ClickUp check, Thu 17 Dec*: 1 task is past due or stuck too long in one stage. "
        f"Each one has its own thread, move them forward today or fix the due date if it's wrong.\n{s} (1), {r} (1)")
ts = ed.post(f"*{NAME}*\n{link(CU, 'Open in ClickUp')}")
ed.post(f"{s} {r} this one is video - editing, 5d in this stage, 2d past due. Can you move it forward today?", thread_ts=ts)

br = Slack("SLACK_BRIEFS_CHANNEL", "")
ts = br.post(f"*TEST, ignore. {NAME}*\nBrief is ready and with the editor (video - editing). "
             f"CS {s}, editor {r}. {link(CU, 'Open in ClickUp')}")
br.post(f"Moved to *video - review*. CS {s}, editor {r}", thread_ts=ts)
br.post(f"Moved to *ready to launch*. CS {s}, editor {r}", thread_ts=ts)

res = Slack("SLACK_RESULTS_CHANNEL", "")
res.post(f"TEST, ignore. Went live: *{NAME}* (CS {s}, editor {r}). {link(CU, 'ClickUp')}")
res.post(f"TEST, ignore. *KPI winner*: V9999 (girth), $1,250 spent at 1.34 ROAS. CS {s}, editor {r}. {link(LAB, 'Lab')}")
res.post(f"TEST, ignore. *Breakthrough*: V9999 (girth), $8,400 spent at 1.18 ROAS, account spend up 14% WoW. "
         f"CS {s}, editor {r}. {link(LAB, 'Lab')}")
res.post(f"TEST, ignore. Daily refresh, Thu 17 Dec: {link(SC, 'Scorecards')} and {link(LAB, 'Lab')} (data through 2026-12-16).")

bots = Slack("SLACK_BOTS_CHANNEL", "")
bots.post(f"TEST, ignore. Slack pipeline bot failed:\n```RuntimeError: ClickUp /list/... -> 401 (sample error)```\n{s}")
print("Test posts sent")
