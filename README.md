# Lumeo ads lab log

The VFO ad account as a lab notebook: every concept we tested, what won, how long it lasted, and what to test next.

Live: https://kalajar2000.github.io/lumeo-ads-lab-log/ (VFO lab report). All three accounts, frozen archive: https://kalajar2000.github.io/lumeo-ads-lab-log/all.html

- `index.html`, `lab.js`, `lab.css`: the VFO lab report, reads `lab.json`
- `all.html`, `ads.js`, `ads.css`: the all-accounts archive, reads `ads.json`
- `tools/ads/build_lab.py`: builds `lab.json` (VFO only: verdicts, weekly runs, hooks)
- `tools/ads/build.py`: builds `ads.json` and holds the shared rules (`verdict()`, tags)
- `tools/ads/daily_to_raw.py`: turns the scorecards' `daily.json` (VFO, true daily rows) into `tools/ads/raw/vfo_daily.json`, keeping days it already has
- Refresh: the `Rebuild ads data` GitHub Action runs every day at 11:30 UTC (after the scorecards' 05:00 Bogota pull). It downloads the scorecards' daily.json and media.json, rebuilds ads.json and lab.json and commits them. Run it any time from the Actions tab (Run workflow). The Make biweekly pull (`raw/auto_<date>.json`) still works and fills days the daily file does not cover.
- `tools/ads/tags_manual.json`: hand tags (they win over all rules); add with `tools/ads/addtag.py`
- The "What the lab says" and "What to test next" sections in `index.html` are written by hand and dated. The charts refresh on their own.

Weekly scorecards live separately: https://kalajar2000.github.io/lumeo-scorecards/
