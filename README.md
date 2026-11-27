# Lumeo ads source of truth

Every Lumeo Meta ad we ran, grouped into concepts, with what worked and how many times each angle was tried.

Live: https://kalajar2000.github.io/lumeo-ads-lab-log/

- `index.html`, `ads.js`, `ads.css`, `style.css`: the page
- `ads.json`: the data the page reads
- `tools/ads/build.py`: rebuilds `ads.json` from raw Meta pulls (Make scenario 7208323 writes them to the `sot-raw` branch of lumeo-scorecards)
- `tools/ads/tags_manual.json`: hand tags (they win over all rules); add with `tools/ads/addtag.py`

Weekly scorecards live separately: https://kalajar2000.github.io/lumeo-scorecards/
