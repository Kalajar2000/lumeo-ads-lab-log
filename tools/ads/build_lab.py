#!/usr/bin/env python3
"""Build lab.json: the VFO-only lab report (what we tested, what worked, how long it lasted).

Same inputs, tags and verdict() as build.py, but only VFO rows, so share of spend and the
breakthrough test are measured against the VFO account alone. Adds per concept:
  weekly series   spend, revenue, purchases, share of VFO spend, per Monday week
  hooks           every ad-name variant (H1, H2, -v2...) with its own spend and ROAS
  run             how long it worked and when it stopped (see run_status)
Output: lab.json (repo root by default).
"""
import json, os, sys, re, collections, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build
from build import concept_key, verdict, enrich, adset_tags, week_of, load_queue, load_clickup, load_adsets

WORK_MIN = 500   # a week counts as "working" at $500+ spend and ROAS at or above the KPI
FADE_ROAS = 1.0  # a week "lost money" under this ROAS
STATIC = {'static-image', 'static-whiteboard', 'static-native', 'static', 'native'}

def run_status(weeks, kpi, last_week, last_partial):
    """weeks: ordered list of dicts {w, spend, rev}. Returns how long the concept worked.
    working week  = $500+ spend at KPI ROAS or better
    still working = the latest week (or the one before, when the latest is partial) is a working week
    faded         = it kept spending $500+ a week after its last working week, below KPI
    pulled        = after its last working week, spend dropped under $500 a week without a losing stretch
    never         = no working week"""
    work = [x for x in weeks if x['spend'] >= WORK_MIN and x['rev'] >= kpi * x['spend']]
    out = dict(work_weeks=len(work), first_work=None, last_work=None, status='never', stop_week=None, best_week=None)
    if not work:
        return out
    out['first_work'], out['last_work'] = work[0]['w'], work[-1]['w']
    out['best_week'] = max(work, key=lambda x: x['spend'])['w']
    recent = {last_week}
    if last_partial:
        recent.add((datetime.date.fromisoformat(last_week) - datetime.timedelta(days=7)).isoformat())
    if work[-1]['w'] in recent:
        out['status'] = 'working'
        return out
    after = [x for x in weeks if x['w'] > work[-1]['w']]
    out['stop_week'] = after[0]['w'] if after else None
    losing = [x for x in after if x['spend'] >= WORK_MIN]
    out['status'] = 'faded' if losing else 'pulled'
    return out

def load_media():
    """The scorecards' media.json (ad name -> Meta ids, video_id when the ad is a video). Optional."""
    for p in [os.environ.get('MEDIA_JSON', ''), os.path.join(HERE, 'raw', 'media.json')]:
        if p and os.path.exists(p): return json.load(open(p))
    return {}

def main():
    media = load_media()
    rows = [r for r in build.load_rows() if r[0] == 'VFO']
    manual = json.load(open(os.path.join(HERE, 'tags_manual.json')))
    queue, cu, adsets = load_queue(), load_clickup(), load_adsets()

    acct = collections.defaultdict(lambda: [0.0, 0.0, 0])
    ads = {}
    days = set()
    for _, aid, name, d, sp, rev, pur, imp, v3, tp, *_ in rows:
        wk = week_of(d); days.add(d[:10])
        t = acct[wk]; t[0] += sp; t[1] += rev; t[2] += pur
        a = ads.setdefault(aid, dict(id=aid, name=name, spend=0, rev=0, pur=0, imp=0, v3=0, tp=0, first=d, last=d, wk=collections.defaultdict(lambda: [0.0, 0.0, 0])))
        w = a['wk'][wk]; w[0] += sp; w[1] += rev; w[2] += pur
        a['spend'] += sp; a['rev'] += rev; a['pur'] += pur; a['imp'] += imp; a['v3'] += v3; a['tp'] += tp
        a['first'] = min(a['first'], d); a['last'] = max(a['last'], d)
    last_day = max(days)
    weeks = sorted(acct)
    last_week = weeks[-1]
    last_partial = (datetime.date.fromisoformat(last_week) + datetime.timedelta(days=6)).isoformat() > last_day
    camp_weeks = {'VFO': {w: (v[0], v[1]) for w, v in acct.items()}}

    concepts = {}
    for a in ads.values():
        k = concept_key(a['name'])
        aset = adsets.get(a['id'], ('', ''))[0]
        m = re.search(r'DCT#\s*(\d+)', aset)
        if m and k in ('New Ad', 'Untitled'):
            k = '#%d' % int(m.group(1))
        c = concepts.setdefault(k, dict(key=k, spend=0, rev=0, purchases=0, imp=0, v3=0, tp=0, ads=0, first=a['first'], last=a['last'],
                                        names=collections.Counter(), adsets=collections.Counter(), wk=collections.defaultdict(lambda: [0.0, 0.0, 0]), hooks={}))
        for wk, (sp, rev, pur) in a['wk'].items():
            w = c['wk'][wk]; w[0] += sp; w[1] += rev; w[2] += pur
        if aset: c['adsets'][aset] += a['spend']
        for f in ('imp', 'v3', 'tp'): c[f] += a[f]
        c['spend'] += a['spend']; c['rev'] += a['rev']; c['purchases'] += a['pur']; c['ads'] += 1
        c['first'] = min(c['first'], a['first']); c['last'] = max(c['last'], a['last'])
        hn = re.sub(r'\s*-\s*Copy.*$', '', a['name']).strip()
        c['names'][hn] += a['spend']
        h = c['hooks'].setdefault(hn, dict(name=hn, spend=0, rev=0, pur=0, imp=0, v3=0, first=a['first'], last=a['last']))
        h['spend'] += a['spend']; h['rev'] += a['rev']; h['pur'] += a['pur']; h['imp'] += a['imp']; h['v3'] += a['v3']
        h['first'] = min(h['first'], a['first']); h['last'] = max(h['last'], a['last'])

    total = sum(c['spend'] for c in concepts.values())
    out = []
    for c in concepts.values():
        c['roas'] = c['rev'] / c['spend'] if c['spend'] else 0
        c['weeks'] = {('VFO', w): (v[0], v[1]) for w, v in c['wk'].items()}
        v, info = verdict(c, camp_weeks)
        hooks = [n for n, _ in c['names'].most_common(12)]
        at = {}
        for aset, _ in c['adsets'].most_common():
            at = adset_tags(aset)
            if at.get('angle') or at.get('format'): break
        t = enrich(dict(c, names=hooks, adset_tags=at), manual, queue, cu)
        series = [dict(w=w, spend=round(c['wk'][w][0], 2), rev=round(c['wk'][w][1], 2), pur=c['wk'][w][2],
                       share=round(c['wk'][w][0] / acct[w][0], 4) if acct[w][0] else 0) for w in weeks if w in c['wk']]
        run = run_status(series, info['kpi'] or build.BAR, last_week, last_partial)
        fmt = t.get('format') or 'untagged'
        family = 'static' if fmt in STATIC else ('untagged' if fmt == 'untagged' else 'video')
        # Meta says which ads are videos (names can repeat across accounts, so this only fills generic formats)
        mv = [bool(media[n].get('video_id')) for n in hooks[:5] if n in media and (media[n].get('thumb_src') or media[n].get('video_id'))]
        if mv and fmt in ('video', 'static-image', 'untagged'):   # only fix generic or guessed formats, never a hand/ClickUp tag
            fam = 'video' if sum(mv) * 2 >= len(mv) else 'static'
            if fam != family:
                if fam == 'static' and fmt not in STATIC: fmt = 'static-image'
                if fam == 'video' and fmt in STATIC: fmt = 'video'
                family = fam
        rec = dict(
            key=c['key'], spend=round(c['spend'], 2), revenue=round(c['rev'], 2), roas=round(c['roas'], 3),
            purchases=int(c['purchases']), cpa=round(c['spend'] / c['purchases'], 2) if c['purchases'] else None,
            hook_rate=round(c['v3'] / c['imp'], 4) if c['imp'] and c['v3'] else None,
            share=round(c['spend'] / total, 4) if total else 0, ads=c['ads'], variants=len(c['names']),
            first=c['first'][:10], last=c['last'][:10], verdict=v,
            peak_share=round(info['peak_share'], 4), peak_week=info['peak_week'], share_weeks=info['share_weeks'],
            bt_week=info['bt_week'], bt_roas=info['bt_roas'],
            angle=t.get('angle') or 'untagged', avatar=t.get('avatar') or 'untagged', format=fmt,
            family=family,
            desc=t.get('desc', ''), tag_src=t.get('src', ''), cs=t.get('cs', ''), editor=t.get('editor', ''), concept=t.get('concept', ''),
            run=run, top_ads=hooks[:3],
        )
        if c['spend'] >= 1000:
            rec['series'] = series
            hs = sorted(c['hooks'].values(), key=lambda h: -h['spend'])
            rec['hooks'] = [dict(name=h['name'], spend=round(h['spend'], 2), roas=round(h['rev'] / h['spend'], 3) if h['spend'] else 0,
                                 pur=int(h['pur']), hook_rate=round(h['v3'] / h['imp'], 4) if h['imp'] and h['v3'] else None,
                                 first=h['first'][:10], last=h['last'][:10]) for h in hs[:10] if h['spend'] >= 20]
        out.append(rec)
    out.sort(key=lambda z: -z['spend'])
    res = dict(
        generated_at=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
        account='VFO', window=dict(first=min(days), last=last_day), last_week=last_week, last_week_partial=last_partial,
        rules=dict(bar=build.BAR, share=build.SHARE, growth=build.GROWTH, min_week=build.MIN_WEEK, kpi_min_purchases=build.KPI_MIN_PUR,
                   min_test=build.MIN_TEST, work_min=WORK_MIN),
        totals=dict(spend=round(total, 2), revenue=round(sum(c['rev'] for c in concepts.values()), 2),
                    purchases=int(sum(c['purchases'] for c in concepts.values())), ads=len(ads), concepts=len(out)),
        weeks=[dict(w=w, spend=round(acct[w][0], 2), rev=round(acct[w][1], 2), pur=acct[w][2]) for w in weeks],
        concepts=out,
    )
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', '..', 'lab.json')
    json.dump(res, open(path, 'w'), separators=(',', ':'))
    vc = collections.Counter(c['verdict'] for c in out)
    print('VFO', min(days), 'to', last_day, 'spend', round(total), 'concepts', len(out), dict(vc))
    print('run', dict(collections.Counter(c['run']['status'] for c in out if c['spend'] >= 100)))

if __name__ == '__main__':
    main()
