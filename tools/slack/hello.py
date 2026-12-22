#!/usr/bin/env python3
"""One test post from Eros in #lumeo-bots tagging Santi. Run from slack.yml with hello = true."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from slack import Slack, mention  # noqa: E402
import pipeline as P  # noqa: E402

bots = Slack("SLACK_BOTS_CHANNEL", "")
P.post(bots, f"👋 Hey {mention({'name': 'Santi', 'aliases': ['santiago']})}, Eros here. "
             "Test post to check the new name and icon. Nothing to do.")
print("Hello post sent")
