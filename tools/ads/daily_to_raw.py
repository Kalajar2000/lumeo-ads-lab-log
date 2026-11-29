#!/usr/bin/env python3
"""Turn the scorecards' daily VFO pull into a raw ads file for build.py.

The scorecards site (repo lumeo-scorecards) refreshes daily.json every morning from Make with
VFO spend per ad name per day. This writes tools/ads/raw/vfo_daily.json covering every day
(the first day in daily.json) to yesterday (today is partial, so it is left out), in the same row shape build.py reads:
  [ad_id, ad_name, date, spend, revenue, purchases, impressions, v3s, thruplays]
Ad ids come from the scorecards' media.json (name -> id). Names it does not know get 'name:<name>'.

Usage: daily_to_raw.py <daily.json> <media.json> [until YYYY-MM-DD]
"""
import json, os, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))

def main():
    daily = json.load(open(sys.argv[1]))
    media = json.load(open(sys.argv[2])) if len(sys.argv) > 2 and os.path.exists(sys.argv[2]) else {}
    through = daily.get('through') or max(daily['days'])
    until = sys.argv[3] if len(sys.argv) > 3 else (datetime.date.fromisoformat(through) - datetime.timedelta(days=1)).isoformat()
    names = daily['ads']
    rows = []
    for d, recs in sorted(daily['days'].items()):
        if d > until: continue
        for ad, sp, rev, pur, imp, v3, tp, *_ in recs:
            name = names[ad]
            aid = (media.get(name) or {}).get('id') or 'name:' + name
            rows.append([aid, name, d + 'T00:00:00.000Z', sp, rev, pur, imp, v3, tp])
    out = os.path.join(HERE, 'raw', 'vfo_daily.json')
    # keep days we already have that daily.json no longer carries, so history is never lost
    have = {r[2][:10] for r in rows}
    if os.path.exists(out):
        rows = [r for r in json.load(open(out)) if r[2][:10] not in have] + rows
    rows.sort(key=lambda r: (r[2], r[1]))
    json.dump(rows, open(out, 'w'), separators=(',', ':'))
    print(out, len(rows), 'rows to', until, 'spend', round(sum(r[3] for r in rows)))

if __name__ == '__main__':
    main()
