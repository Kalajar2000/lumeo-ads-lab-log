# Lumeo ads lab log

The VFO ad account as a lab notebook: every concept we tested, what won, how long it lasted, and what to test next.

Live: https://kalajar2000.github.io/lumeo-ads-lab-log/ (VFO lab report). All three accounts, frozen archive: https://kalajar2000.github.io/lumeo-ads-lab-log/all.html

- `index.html`, `lab.js`, `lab.css`: the VFO lab report, reads `lab.json`
- `all.html`, `ads.js`, `ads.css`: the all-accounts archive, reads `ads.json`
- `tools/ads/build_lab.py`: builds `lab.json` (VFO only: verdicts, weekly runs, hooks)
- `tools/ads/build.py`: builds `ads.json` and holds the shared rules (`verdict()`, tags)
- `tools/ads/daily_to_raw.py`: turns the scorecards' `daily.json` (VFO, true daily rows) into `tools/ads/raw/vfo_daily.json`, keeping days it already has
- Refresh: the `Rebuild ads data` GitHub Action runs every day at 11:30 UTC (after the scorecards' 05:00 Bogota pull). It downloads the scorecards' daily.json and media.json, rebuilds ads.json and lab.json and commits them. Run it any time from the Actions tab (Run workflow). The Make biweekly pull (`raw/auto_<date>.json`) still works and fills days the daily file does not cover.
- `tools/ads/ad_copy_src.json`: the primary text and headlines of one live ad per tested VFO concept, read in Ads Manager on 29 Nov 2026 (opening lines only). `build_lab.py` uses it for the "Words that work" section. It does not refresh on its own; re-read the copy to update it.
- `tools/ads/tag_from_copy.py`: one-off script that filled missing angle/avatar tags from that copy into `tags_manual.json`, each with `conf` (high, medium, low) and `conf_on` (which fields it filled).
- `tools/ads/tags_manual.json`: hand tags (they win over all rules); add with `tools/ads/addtag.py`
- The "What the lab says" and "What to test next" sections in `index.html` are written by hand and dated. The charts refresh on their own.

Weekly scorecards live separately: https://kalajar2000.github.io/lumeo-scorecards/

## VFO credit list (credit.html)

Every VFO ad in one table: spend, ROAS, live since, on/off, CS, editor and verdict. Anyone with the link picks the CS and editor and it saves for everyone at once. Link: https://kalajar2000.github.io/lumeo-ads-lab-log/credit.html

- `credit.json` and `credit_map.json` are rebuilt every day by `tools/ads/build_credit.py` in the "Rebuild ads data" workflow, from the scorecards' daily.json, media.json (on/off) and data.json (ClickUp credit), plus the ad set names in `tools/ads/raw/names_vfo.json` and `auto_*.json`, and the growth guide sheet's Ad Roadmap tab (`tools/ads/raw/growth_guide.csv`, a one-time copy taken 4 Dec 2026; rules in `tools/ads/growth_guide.py`).
- Picks are stored in the scorecards' `picks.json` through the same Make webhook the scorecard cards use, so credit made on either page shows on both. Key = `set:<ad set name>` (credit for every ad in that ad set) or the exact ad name for ads that only ran in mixed ad sets (many concepts in one set).
- ClickUp credit wins where a unique ClickUp task exists for the DCT (same rule as the scorecard), and the page shows it read only.
- Ad set names come from the Meta pulls on the 1st and 15th, so ads launched since the last pull show "ad set not pulled yet" and are credited by ad name until then.
- The ad set's own number beats the ad name when the set is `V1033_W49_...` / `S1077_W50_...` / `V1066PDP_W50_...`, `[DCT#1000+]`, or `[DCT#n]` holding an ad numbered under 100 ("8", "10", "DCT 57 V1"). Rule: `set_number()` in `tools/ads/build.py`. It decides the concept, the ClickUp task and so the CS / editor on every page.
- Creator ads (names with `_Lumeo®..._trybe=`) are credited to nobody. Every page shows "Creator ad" and counts them as done (Santi, 22 Dec).
- An editor picked by hand on one ad set also fills the other video ads of the same growth guide row when nothing else names an editor and all picks for that row agree: `copy_credit()` in `tools/ads/build_credit.py`.
- An ad with 3-second views on 10%+ of its impressions counts as a video, even when Meta returns no video for it (`VIEW_RATE` in `tools/ads/build.py`).
