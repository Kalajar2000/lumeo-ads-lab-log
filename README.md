# Lumeo ads source of truth

Every Lumeo Meta ad we ran, grouped into concepts, with what worked and how many times each angle was tried.

Live: https://kalajar2000.github.io/lumeo-ads-lab-log/

- `index.html`, `ads.js`, `ads.css`, `style.css`: the page
- `ads.json`: the data the page reads
- `tools/ads/build.py`: rebuilds `ads.json` from the raw Meta pulls in `tools/ads/raw/`
- Refresh: on the 1st and 15th of each month a Make scenario pulls VFO ads from 2026-11-24 to yesterday into `tools/ads/raw/auto_<date>.json`. The `Rebuild ads data` GitHub Action then rebuilds `ads.json` and commits it.
- `tools/ads/tags_manual.json`: hand tags (they win over all rules); add with `tools/ads/addtag.py`

Weekly scorecards live separately: https://kalajar2000.github.io/lumeo-scorecards/
