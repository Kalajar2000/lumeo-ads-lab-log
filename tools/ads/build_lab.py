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
from credit_names import manual_verdict
from build import VIEW_RATE, concept_key, set_concept, page_of, lander_split, verdict, enrich, adset_tags, week_of, load_queue, load_clickup, load_adsets

WORK_MIN = 500   # a week counts as "working" at $500+ spend and ROAS at or above the KPI
FADE_ROAS = 1.0  # a week "lost money" under this ROAS
STATIC = {'static-image', 'static-whiteboard', 'static-native', 'static', 'native'}

def vid(imp, v3, tp, spend):
    """Video attention metrics. hook rate = 3-second views / impressions; hold rate = ThruPlays / 3-second views
    (of the people the hook stopped, how many watched to 15s or the end); thruplay rate = ThruPlays / impressions; CPM."""
    out = dict(cpm=round(spend / imp * 1000, 2) if imp else None, hook_rate=None, hold_rate=None, tp_rate=None)
    if imp and v3:
        out.update(hook_rate=round(v3 / imp, 4), hold_rate=round(tp / v3, 4) if tp else None, tp_rate=round(tp / imp, 4) if tp else None)
    return out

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

STOP = set("""a an the and or but if of to in on at for with from by as is are was were be been it its this that these those i you he she we they me my
your his her our their him them so just not no do did does have has had will would can could than then there here what when who how all any
one up out about into over after before more most very too also only even still get got let im ive dont youre its s t re ll d m
want down found body hours world day like way back""".split())
WIN_V = {'breakthrough', 'spend-winner', 'kpi-winner'}

def words_report(out):
    """Which words and short phrases in the ad copy (opening lines of primary text plus headlines) show up in winners vs the rest.
    Copy is shared across many concepts, so each phrase also reports how many different copy variants carry it."""
    p = os.path.join(HERE, 'ad_copy_src.json')
    if not os.path.exists(p): return None
    src = json.load(open(p))
    tested = [c for c in out if c['verdict'] != 'untested' and src['map'].get(c['key'], [-1])[0] >= 0]
    def toks(t):
        t = t.lower().replace('c*m', 'cum').replace('’', "'").replace('6ft', '6 ft')
        t = re.sub(r"[^a-z0-9' ]+", ' ', t)
        return [w.strip("'") for w in t.split() if w.strip("'")]
    grams = collections.defaultdict(lambda: dict(keys=set(), bodies=set()))
    for c in tested:
        b, h = src['map'][c['key']]
        seen = set()
        for part in src['bodies'][b].split(' || ') + src['heads'][h].split(' / '):
            w = toks(part)
            for n in (1, 2, 3):
                for i in range(len(w) - n + 1):
                    g = w[i:i + n]
                    if all(x in STOP for x in g) or (n == 1 and (g[0] in STOP or len(g[0]) < 3)): continue
                    if g[0] in STOP or g[-1] in STOP: continue
                    seen.add(' '.join(g))
        for g in seen:
            grams[g]['keys'].add(c['key']); grams[g]['bodies'].add(src['bodies'][b])
    by = {c['key']: c for c in tested}
    base_w = sum(c['verdict'] in WIN_V for c in tested); base_sp = sum(c['spend'] for c in tested); base_rev = sum(c['revenue'] for c in tested)
    rows = []
    for g, d in grams.items():
        cs = [by[k] for k in d['keys']]
        if len(cs) < 6 or len(d['bodies']) < 2 or (' ' not in g and len(d['bodies']) < 3): continue
        sp = sum(c['spend'] for c in cs); rev = sum(c['revenue'] for c in cs); w = sum(c['verdict'] in WIN_V for c in cs)
        rows.append(dict(g=g, n=len(cs), variants=len(d['bodies']), wins=w, hit=round(w / len(cs), 3), spend=round(sp), roas=round(rev / sp, 3) if sp else 0))
    # drop a phrase when a longer phrase has the exact same concepts (keeps the readable one)
    best = {}
    for r in rows:  # phrases that sit on exactly the same concepts say the same thing: keep the longest
        ks = frozenset(grams[r['g']]['keys'])
        if ks not in best or len(r['g']) > len(best[ks]['g']): best[ks] = r
    rows = list(best.values())
    base_hit = base_w / len(tested)
    for r in rows: r['lift'] = round(r['hit'] - base_hit, 3)
    good = sorted([r for r in rows if r['hit'] > base_hit], key=lambda r: (-r['lift'], -r['n']))[:12]
    bad = sorted([r for r in rows if r['hit'] < base_hit], key=lambda r: (r['lift'], -r['spend']))[:12]
    var = collections.defaultdict(list)
    for c in tested: var[src['bodies'][src['map'][c['key']][0]]].append(c)
    variants = []
    for text, cs in var.items():
        sp = sum(c['spend'] for c in cs); rev = sum(c['revenue'] for c in cs); opts = text.split(' || ')
        variants.append(dict(open=opts[0][:150] + ('…' if len(opts[0]) > 150 else ''), more=[o[:90] for o in opts[1:3]], n=len(cs), wins=sum(c['verdict'] in WIN_V for c in cs),
                             spend=round(sp), roas=round(rev / sp, 3) if sp else 0, keys=[c['key'] for c in sorted(cs, key=lambda c: -c['spend'])[:6]]))
    variants.sort(key=lambda v: -v['spend'])
    return dict(base=dict(n=len(tested), wins=base_w, hit=round(base_hit, 3), roas=round(base_rev / base_sp, 3)),
                variant_count=len(var), good=good, bad=bad, variants=variants[:16],
                read=src.get('note', ''))

# Last week's verdict, as the Monday Make sync wrote it on the ClickUp task (Week verdict field, same IDGAF rules).
# Santi 6 Dec: verdicts live in the lab and ClickUp, not the sheet.
WEEK_V = {'Breakthrough': 'breakthrough', 'Spend Winner': 'spend-winner', 'KPI Winner': 'kpi-winner', 'Loser': 'loser', 'Too early': 'untested'}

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
        a = ads.setdefault(aid, dict(id=aid, name=name, spend=0, rev=0, pur=0, imp=0, v3=0, tp=0, first=d, last=d, wk=collections.defaultdict(lambda: [0.0, 0.0, 0, 0, 0, 0])))
        w = a['wk'][wk]; w[0] += sp; w[1] += rev; w[2] += pur; w[3] += imp; w[4] += v3; w[5] += tp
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
        k = set_concept(aset, a['name']) or k   # the ad set carries the ClickUp name (V1300_W50_...)
        c = concepts.setdefault(k, dict(key=k, spend=0, rev=0, purchases=0, imp=0, v3=0, tp=0, ads=0, first=a['first'], last=a['last'],
                                        names=collections.Counter(), adsets=collections.Counter(), wk=collections.defaultdict(lambda: [0.0, 0.0, 0, 0, 0, 0]), hooks={}, landers={}))
        for wk, v in a['wk'].items():
            w = c['wk'][wk]
            for i in range(6): w[i] += v[i]
        if aset: c['adsets'][aset] += a['spend']
        for f in ('imp', 'v3', 'tp'): c[f] += a[f]
        c['spend'] += a['spend']; c['rev'] += a['rev']; c['purchases'] += a['pur']; c['ads'] += 1
        L = c['landers'].setdefault(page_of(a['name'], aset), [0.0, 0.0, 0, 0]); L[0] += a['spend']; L[1] += a['rev']; L[2] += a['pur']; L[3] += 1
        c['first'] = min(c['first'], a['first']); c['last'] = max(c['last'], a['last'])
        hn = re.sub(r'\s*-\s*Copy.*$', '', a['name']).strip()
        c['names'][hn] += a['spend']
        h = c['hooks'].setdefault(hn, dict(name=hn, spend=0, rev=0, pur=0, imp=0, v3=0, tp=0, first=a['first'], last=a['last']))
        h['spend'] += a['spend']; h['rev'] += a['rev']; h['pur'] += a['pur']; h['imp'] += a['imp']; h['v3'] += a['v3']; h['tp'] += a['tp']
        h['first'] = min(h['first'], a['first']); h['last'] = max(h['last'], a['last'])

    total = sum(c['spend'] for c in concepts.values())
    out = []
    for c in concepts.values():
        c['roas'] = c['rev'] / c['spend'] if c['spend'] else 0
        c['weeks'] = {('VFO', w): (v[0], v[1]) for w, v in c['wk'].items()}
        v, info = verdict(c, camp_weeks)
        v_auto = v
        mv = manual_verdict(build.load_picks()[2], [n for n, _ in c['names'].most_common()])
        if mv: v = mv   # set by hand on the credit list
        hooks = [n for n, _ in c['names'].most_common(12)]
        at = {}
        for aset, _ in c['adsets'].most_common():
            at = adset_tags(aset)
            if at.get('angle') or at.get('format'): break
        t = enrich(dict(c, names=hooks, adset_tags=at), manual, queue, cu)
        series = [dict(w=w, spend=round(c['wk'][w][0], 2), rev=round(c['wk'][w][1], 2), pur=c['wk'][w][2],
                       share=round(c['wk'][w][0] / acct[w][0], 4) if acct[w][0] else 0, **vid(c['wk'][w][3], c['wk'][w][4], c['wk'][w][5], c['wk'][w][0])) for w in weeks if w in c['wk']]
        run = run_status(series, info['kpi'] or build.BAR, last_week, last_partial)
        fmt = t.get('format') or 'untagged'
        family = 'static' if fmt in STATIC else ('untagged' if fmt == 'untagged' else 'video')
        # Meta says which ads are videos (names can repeat across accounts, so this only fills generic formats)
        mv = [bool(media[n].get('video_id')) for n in hooks[:5] if n in media and (media[n].get('thumb_src') or media[n].get('video_id'))]
        if mv and fmt in ('video', 'static-image', 'untagged'):   # only fix generic or guessed formats, never a hand/ClickUp tag
            fam = 'video' if sum(mv) * 2 >= len(mv) else 'static'
            if fam == 'static' and c['imp'] and c['v3'] / c['imp'] >= VIEW_RATE: fam = 'video'   # people watched it, so Meta's flag is wrong (#397)
            if fam != family:
                if fam == 'static' and fmt not in STATIC: fmt = 'static-image'
                if fam == 'video' and fmt in STATIC: fmt = 'video'
                family = fam
        if family == 'static' and t.get('cs'):
            t['editor'] = t['cs']   # statics: the CS who briefed it also made it (Santi, 15 Dec)
        rec = dict(
            key=c['key'], spend=round(c['spend'], 2), revenue=round(c['rev'], 2), roas=round(c['roas'], 3),
            purchases=int(c['purchases']), cpa=round(c['spend'] / c['purchases'], 2) if c['purchases'] else None,
            **vid(c['imp'], c['v3'], c['tp'], c['spend']), imp=int(c['imp']),
            share=round(c['spend'] / total, 4) if total else 0, ads=c['ads'], variants=len(c['names']),
            first=c['first'][:10], last=c['last'][:10], verdict=v, verdict_auto=v_auto,
            week_verdict=WEEK_V.get((cu.get(c['key']) or {}).get('week_verdict') or '', ''),
            peak_share=round(info['peak_share'], 4), peak_week=info['peak_week'], share_weeks=info['share_weeks'],
            bt_week=info['bt_week'], bt_roas=info['bt_roas'],
            angle=t.get('angle') or 'untagged', avatar=t.get('avatar') or 'untagged', format=fmt,
            family=family,
            desc=t.get('desc', ''), tag_src=t.get('src', ''), cs=t.get('cs', ''), editor=t.get('editor', ''), concept=t.get('concept', ''),
            run=run, landers=lander_split(c['landers']), top_ads=hooks[:3], tag_conf=manual.get(c['key'], {}).get('conf', ''), tag_conf_on=manual.get(c['key'], {}).get('conf_on', []),
        )
        if c['spend'] >= 1000:
            rec['series'] = series
            hs = sorted(c['hooks'].values(), key=lambda h: -h['spend'])
            rec['hooks'] = [dict(name=h['name'], spend=round(h['spend'], 2), roas=round(h['rev'] / h['spend'], 3) if h['spend'] else 0,
                                 pur=int(h['pur']), **vid(h['imp'], h['v3'], h['tp'], h['spend']),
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
        words=words_report(out),
    )
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', '..', 'lab.json')
    json.dump(res, open(path, 'w'), separators=(',', ':'))
    vc = collections.Counter(c['verdict'] for c in out)
    print('VFO', min(days), 'to', last_day, 'spend', round(total), 'concepts', len(out), dict(vc))
    print('run', dict(collections.Counter(c['run']['status'] for c in out if c['spend'] >= 100)))

if __name__ == '__main__':
    main()
