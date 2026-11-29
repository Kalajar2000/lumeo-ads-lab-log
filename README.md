# Lumeo ads lab log

The VFO ad account as a lab notebook: every concept we tested, what won, how long it lasted, and what to test next.

Live: https://kalajar2000.github.io/lumeo-ads-lab-log/ (VFO lab report). All three accounts, frozen archive: https://kalajar2000.github.io/lumeo-ads-lab-log/all.html

- `index.html`, `lab.js`, `lab.css`: the VFO lab report, reads `lab.json`
- `all.html`, `ads.js`, `ads.css`: the all-accounts archive, reads `ads.json`
- `tools/ads/build_lab.py`: builds `lab.json` (VFO only: verdicts, weekly runs, hooks)
- `tools/ads/build.py`: builds `ads.json` and holds the shared rules (`verdict()`, tags)
- `tools/ads/daily_to_raw.py`: turns the scorecards' `daily.json` (VFO, true daily rows) into `tools/ads/raw/vfo_daily.json`, keeping days it already has
- Refresh by hand: download https://kalajar2000.github.io/lumeo-scorecards/daily.json and media.json, then `python3 tools/ads/daily_to_raw.py daily.json media.json` (copy media.json to `tools/ads/raw/`), `python3 tools/ads/build.py ads.json`, `python3 tools/ads/build_lab.py lab.json`. The `Rebuild ads data` Action still rebuilds ads.json when Make drops a biweekly pull; making it also refresh lab.json daily needs a workflow change (see the PR that added the lab).
- `tools/ads/tags_manual.json`: hand tags (they win over all rules); add with `tools/ads/addtag.py`
- The "What the lab says" and "What to test next" sections in `index.html` are written by hand and dated. The charts refresh on their own.

Weekly scorecards live separately: https://kalajar2000.github.io/lumeo-scorecards/
