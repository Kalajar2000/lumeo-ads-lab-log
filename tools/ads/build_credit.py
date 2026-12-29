#!/usr/bin/env python3
"""Build credit.json for the VFO credit list (credit.html): one row per VFO ad, so the team can credit CS and editor.

Inputs
  daily.json   scorecards' VFO spend per ad name per day (refreshed every morning by Make)
  media.json   scorecards' ad id, on/off (`active` = ACTIVE ads with that name), thumbnail and preview per ad name
  data.json    scorecards' ClickUp tasks (CS / editor per DCT), shown as a hint when nobody picked yet
  raw/names_vfo.json + raw/auto_*.json   ad id -> ad set name (Meta pulls; the auto pull runs on the 1st and 15th)
  raw/names_daily.json                   ad set names from the daily pull (daily.json "adsets", written by daily_to_raw.py)
  raw/growth_guide.csv   growth guide sheet, Ad Roadmap tab (DCT # -> "CS + editor"), downloaded daily (see growth_guide.py)

Credit key (what a pick is saved under in the scorecards' picks.json)
  Credit goes by ad set, because the ad set carries the proper name. An ad's home ad set is the ad set where it spent most
  among ad sets that hold only one concept (one DCT number). Its key is "set:<ad set name>", so every ad in that set shares
  the credit. Ads that only ever ran in mixed ad sets (zombie / scaling sets with many concepts) are keyed by their ad name.

Verdict per concept (one DCT number, build.concept_key, same as the lab, ads site, scorecard and Make), IDGAF rules (same
numbers as build.py verdict()), pool = the whole VFO account by Monday week. Each ad row shows its concept's verdict;
ad_verdict keeps the ad on its own.

Usage: build_credit.py <daily.json> <media.json> <data.json> <out credit.json>   (also writes credit_map.json next to it)
"""
import json, os, sys, glob, re, datetime, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from credit_names import set_credit, set_dct
import growth_guide
from build import VIEW_RATE, concept_key, overrides, set_concept, set_number, page_of

HERE = os.path.dirname(os.path.abspath(__file__))
BAR, SHARE, GROWTH, MIN_WEEK, MIN_TEST, KPI_MIN_PUR = 1.1, 0.10, 0.10, 500, 100, 3

def parse_dct(n):
    n = str(n)
    for p in (r'DCT\s*#?\s*(\d{1,4})', r'^\s*V(\d{1,4})_W\d', r'^\s*V(\d{3,4})(?![\d.])', r'^\s*Lumeo\s+(\d{2,4})\b', r'^\s*(?:batch\s*#?\s*|ad\s+)?(\d{1,4})(?!\d)'):
        m = re.search(p, n, re.I)
        if m: return int(m.group(1))
    return None

def concept(n):
    m = re.match(r'\s*S(\d{1,4})_V\d', n)   # S1110_V2: static series, its own numbers (one ad set per S task)
    if m: return 'S' + m.group(1)
    d = parse_dct(n)
    return d if d is not None else 'name:' + n.strip().lower()

def monday(d):
    t = datetime.date.fromisoformat(d)
    return (t - datetime.timedelta(days=t.weekday())).isoformat()

def verdict(weeks, acct_weeks, tot):
    """weeks: {monday: [spend, rev]} for one ad. acct_weeks: {monday: spend} for the whole VFO account."""
    info = dict(peak_share=0.0, peak_week=None, bt_week=None)
    if tot['s'] < MIN_TEST: return 'Too early', info
    ws = sorted(weeks)
    lw = ws[0]; lsp = weeks[lw][0]
    prev_lw = (datetime.date.fromisoformat(lw) - datetime.timedelta(days=7)).isoformat()
    share_weeks = 0
    for wk in ws:
        sp, rev = weeks[wk]
        pool = acct_weeks.get(wk, 0)
        if pool <= 0 or sp < MIN_WEEK: continue
        sh = sp / pool
        if sh > info['peak_share']: info['peak_share'], info['peak_week'] = sh, wk
        if sh < SHARE: continue
        share_weeks += 1
        prev = acct_weeks.get(prev_lw, 0)
        if prev > 0: ref, ok = prev, (wk == lw or sp > lsp)
        else: ref, ok = acct_weeks.get(lw, 0), (wk > lw and sp > lsp)
        if ok and rev / sp >= BAR and ref > 0 and pool >= ref * (1 + GROWTH) and not info['bt_week']:
            info['bt_week'] = wk
    if info['bt_week']: return 'Breakthrough', info
    if share_weeks: return 'Spend Winner', info
    if tot['s'] and tot['r'] / tot['s'] >= BAR and tot['p'] >= KPI_MIN_PUR: return 'KPI Winner', info
    return 'Loser', info

VIDEO_F = re.compile(r'F-(video|animation|cartoon|ugc|aiugc|ai-ugc|podcast|pod|broll|sitcom|song|aisong|skellie|claymation|pixar)', re.I)

def is_static(n, aset, ckey, task_name, m, view_rate=0):
    """Statics (Santi, 15 Dec): the CS who briefed a static also made it, so the CS gets the editor credit too.
    Static = the concept is an S-series task (VS-), the ad set or ClickUp task is named S<n>_W.., or the ad set says F-static.
    Otherwise, when nothing names it a video, Meta's own flag: a thumbnail and no video, unless people clearly watched it
    (3-second views on 10%+ of impressions, e.g. "ad 397 v3 - q")."""
    aset = aset or ''
    if str(ckey).startswith('VS-') or re.match(r'\s*S\d{1,4}[A-Z]*_W\d', aset) or re.match(r'S\d{1,4}_W\d', task_name or ''): return True
    if re.search(r'F-(static|image|still|carousel|meme|comic|\d+-panel|panel)', aset, re.I): return True
    if re.search(r'_F-(static|image|carousel|meme|comic|\d+-panel)', task_name or '', re.I): return True
    if re.match(r'\s*V\d{1,4}[A-Z]*_W\d', aset) or VIDEO_F.search(aset) or re.match(r'V\d{1,4}_W\d', task_name or ''): return False
    if view_rate >= VIEW_RATE: return False
    return bool(m.get('thumb_src') or m.get('thumb')) and not m.get('video_id') and not m.get('video_src')

def copy_credit(rows):
    """An editor picked by hand for one ad set also counts for the other ads of the same brief (Santi, 22 Dec: techkidd was saved on
    "DCT#397 - (LPs)", but "ad 397 v3 - Copy 2" in ZombieROAS1 had no editor). Same brief = same growth guide row, which is
    already date checked. Only fills ads where nothing else names an editor, and only when every pick for that brief agrees."""
    try: picks = json.load(open(os.path.join(HERE, 'raw', 'picks.json')))
    except Exception: return
    ov = overrides(picks)['ed']
    said = lambda r: ov.get(r['key']) or (picks.get(r['key']) or {}).get('ed') or ov.get(r['ad']) or (picks.get(r['ad']) or {}).get('ed') or ''
    by = collections.defaultdict(set)
    for r in rows:
        if r['gg'] and not r['static'] and said(r): by[r['gg']['dct']].add(said(r))
    for r in rows:
        if r['static'] or r['creator'] or not r['gg'] or said(r) or any((r[k] or {}).get('ed') for k in ('cu', 'sn', 'gg')): continue
        eds = by.get(r['gg']['dct'], set())
        if len(eds) == 1 and not eds & {'none', 'Other'}: r['cp'] = next(iter(eds))

def main():
    daily = json.load(open(sys.argv[1]))
    media = json.load(open(sys.argv[2])) if os.path.exists(sys.argv[2]) else {}
    data = json.load(open(sys.argv[3])) if os.path.exists(sys.argv[3]) else {}
    out = sys.argv[4]
    names = daily['ads']

    # spend per ad name per day / week, and the account pool per week
    tot = collections.defaultdict(lambda: dict(s=0.0, r=0.0, p=0))
    weeks = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0]))
    first, last = {}, {}
    imps, views = collections.Counter(), collections.Counter()   # impressions and 3-second views per ad
    acct_weeks = collections.defaultdict(float)
    for d, recs in daily['days'].items():
        wk = monday(d)
        for r in recs:
            n = names[r[0]]; sp, rev, pur = r[1], r[2], r[3]
            acct_weeks[wk] += sp
            if 'Engagement' in n: continue
            imps[n] += r[4] or 0; views[n] += r[5] or 0
            t = tot[n]; t['s'] += sp; t['r'] += rev; t['p'] += pur
            w = weeks[n][wk]; w[0] += sp; w[1] += rev
            if sp > 0:
                first[n] = min(first.get(n, d), d); last[n] = max(last.get(n, d), d)

    # ad set per ad name (spend-weighted), and the concepts in each ad set
    set_spend = collections.defaultdict(collections.Counter)   # ad name -> {ad set: spend}
    set_concepts = collections.defaultdict(set)                 # ad set -> concepts
    set_names = collections.defaultdict(set)                    # ad set -> ad names
    early = {}
    for f in [os.path.join(HERE, 'raw', 'names_vfo.json')] + sorted(glob.glob(os.path.join(HERE, 'raw', 'auto_*.json'))) + [os.path.join(HERE, 'raw', 'names_daily.json')]:
        if not os.path.exists(f): continue
        for r in json.load(open(f)):
            if len(r) < 11 or not r[9]: continue
            n, s = r[1], r[9]
            set_spend[n][s] += r[3] or 0
            set_concepts[s].add(concept(n)); set_names[s].add(n)
            if (r[3] or 0) > 0: early[n] = min(early.get(n, r[2][:10]), r[2][:10])

    # ClickUp hint: unique task per DCT
    tasks = collections.defaultdict(list)
    for t in data.get('tasks') or []:
        if t.get('dct'): tasks[t['dct']].append(t)

    gg_credit, gg_conf, _ = growth_guide.load()

    # verdict per concept: add every ad of one number together (lander and hook variants included)
    home_set = {n: max(set_spend.get(n, {'': 0}).items(), key=lambda z: z[1])[0] for n in tot}
    # "478 - Copy" in BROAD is a copy of the static "478" from [DCT#570SL] ...CS-Richard, not of V478: it follows the original's set
    orig = {}
    for n in tot:
        m = re.fullmatch(r'\s*(\d{3})(?:\s*-\s*Copy(?:\s*\d+)?)+\s*', n, re.I)
        if m and m.group(1) in tot and not set_number(home_set[n], n) and set_number(home_set[m.group(1)], m.group(1)):
            orig[n] = home_set[n] = home_set[m.group(1)]
    ckey = {n: set_concept(home_set[n], n) or concept_key(n) for n in tot}   # ClickUp name on the ad set wins
    ctot = collections.defaultdict(lambda: dict(s=0.0, r=0.0, p=0))
    cweeks = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0]))
    for n, t in tot.items():
        c = ctot[ckey[n]]; c['s'] += t['s']; c['r'] += t['r']; c['p'] += t['p']
        for wk, (sp, rev) in weeks[n].items():
            w = cweeks[ckey[n]][wk]; w[0] += sp; w[1] += rev
    cverdict = {k: verdict(cweeks[k], acct_weeks, ctot[k]) for k in ctot}

    rows, keymap = [], {}
    for n in sorted(tot, key=lambda x: -tot[x]['s']):
        t = tot[n]
        sets = set_spend.get(n, {})
        pure = [(sp, s) for s, sp in sets.items() if len(set_concepts[s]) == 1]
        any_set = orig.get(n) or max(((sp, s) for s, sp in sets.items()), default=(0, None))[1]
        home = max(pure, default=(0, None))[1]
        key = 'set:' + home if home else n
        auth = set_number(any_set, n)   # the ad set's own number beats the ad name (ad "12" in S1077_W50_... is S1077, not V12)
        keymap[n] = key
        # CS / editor written in the ad set name: home set first, else the ad's biggest set that names this DCT
        named = [s for s in ([any_set] if auth else []) + ([home] if home else []) + [s for _, s in sorted(((sp, s) for s, sp in sets.items()), reverse=True)]
                 if s and any(set_credit(s)) and (s == home or (auth and s == any_set) or (set_dct(s) is not None and set_dct(s) == parse_dct(n)))]
        sc = set_credit(named[0]) if named else ('', '')
        if not any(sc) and re.match(r'\s*Alex_', n, re.I): sc = set_credit(n)   # Alex_ ad copied into a mixed set (LP Champion)
        v, info = cverdict[ckey[n]]
        v_ad = verdict(weeks[n], acct_weeks, t)[0]
        m = media.get(n) or {}
        since = min([x for x in (first.get(n), early.get(n)) if x], default=None)
        dct = parse_dct(n); hint = None
        if auth: dct = auth
        tname = tasks[dct][0].get('name', '') if dct and len(tasks.get(dct, [])) == 1 else ''
        if dct and len(tasks.get(dct, [])) == 1:
            tk = tasks[dct][0]
            ok = dct >= 1000
            bd = growth_guide.brief_date(tk)
            if not ok and bd and since:
                ok = since >= (bd - datetime.timedelta(days=3)).isoformat()
            ow = growth_guide.series_owner(n)   # Alex_DCT#009 or CS-victor [DCT#011] is not Santi's V9 / V11 task
            if ow and ow != '?' and ow != (tk.get('cs') or '').lower(): ok = False
            if re.match(r'\s*Alex_', n, re.I) and (tk.get('cs') or '').lower() != 'alex': ok = False   # Alex's own numbers collide with old tasks
            if ok and (tk.get('cs') or tk.get('editor')):
                hint = {'cs': tk.get('cs') or '', 'ed': tk.get('editor') or '', 'url': tk.get('url') or ''}
        g = growth_guide.credit_for(n, dct, since, gg_credit, tasks)
        static = is_static(n, (any_set if auth else home or any_set) or '', ckey[n], tname, m, views[n] / imps[n] if imps[n] else 0)
        creator = concept_key(n).startswith('Creator: ')
        if creator: hint, sc, g, static = None, ('', ''), None, False   # creator ads: nobody gets the credit (Santi, 22 Dec)
        if static and not (hint and hint.get('cs')) and not sc[0]:
            # Statics (Santi, 15 Dec): every static gets the CS who briefed it. Ads named 1, 2, TEMPLATE# sit in a set like
            # "[DCT#597] ...CS-Richard" that the number check above skips, so take the CS from any of its sets, then the
            # growth guide row of the set's own DCT.
            for _, s in sorted(((sp, s) for s, sp in sets.items()), reverse=True):
                if s and set_credit(s)[0]: sc = (set_credit(s)[0], sc[1] or set_credit(s)[1]); break
            if not sc[0] and not (g and g[0]):
                sd = set_dct(home or any_set or '')
                g2 = gg_credit.get(sd) if sd else None
                if g2 and g2[0]: g = g2
        rows.append({
            'ad': n, 'set': home or any_set or '', 'key': key, 'mixed': not home and bool(any_set),
            'spend': round(t['s'], 2), 'rev': round(t['r'], 2), 'pur': t['p'],
            'roas': round(t['r'] / t['s'], 2) if t['s'] else 0,
            'since': since, 'last': last.get(n), 'on': (m.get('active') or 0) > 0 if 'active' in m else None,
            'verdict': v, 'ad_verdict': v_ad, 'concept': ckey[n], 'lander': page_of(n, home or any_set or ''), 'peak': round(info['peak_share'], 3),
            'thumb': (m.get('thumb') or m.get('thumb_src') or '') if t['s'] >= 100 else '',
            'cu': hint, 'sn': {'cs': sc[0], 'ed': sc[1]} if any(sc) else None,
            'sdct': auth or set_dct(home or any_set or ''),
            'gg': {'cs': g[0], 'ed': g[1], 'dct': dct} if g else None,
            'ggx': gg_conf.get(dct) if dct and dct in gg_conf and not growth_guide.OWN_SERIES.search(n) else None,
            'static': static, 'creator': creator,
        })
    copy_credit(rows)
    # Statics copied into other sets ("5 - Copy 2" in Zombie6) take the CS of the original ad (Santi, 15 Dec)
    csof = lambda r: ((r['cu'] or {}).get('cs') or (r['sn'] or {}).get('cs') or (r['gg'] or {}).get('cs') or '')
    by_name = {r['ad']: r for r in rows}
    for r in rows:
        if not r['static'] or csof(r): continue
        base = re.sub(r'(\s*-\s*Copy(\s*\d+)?)+\s*$', '', r['ad'], flags=re.I)
        o = by_name.get(base)
        if o and o is not r and csof(o): r['sn'] = {'cs': csof(o), 'ed': ''}
    # how many ads share each key, so the page can say "credit for the whole ad set (3 ads)"
    cnt = collections.Counter(keymap.values())
    for r in rows: r['n'] = cnt[r['key']]
    res = {'generated_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'through': daily.get('through'), 'since': min(daily['days']),
           'account_spend': round(sum(acct_weeks.values()), 2), 'rows': rows, 'map': keymap}
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    # small ad name -> credit key map for the scorecard (lumeo-scorecards app.js reads it)
    json.dump({'generated_at': res['generated_at'], 'map': {k: v for k, v in keymap.items() if v != k},
               'set_credit': {r['ad']: [r['sn']['cs'], r['sn']['ed']] for r in rows if r['sn']},
               'set_dct': {r['ad']: r['sdct'] for r in rows if r['sdct'] is not None},
               'set_concept': {r['ad']: r['concept'] for r in rows if r['concept'] != concept_key(r['ad'])},
               'guide_credit': {r['ad']: [r['gg']['cs'], r['gg']['ed']] for r in rows if r['gg']},
               'static': sorted(r['ad'] for r in rows if r['static']),
               'creator': sorted(r['ad'] for r in rows if r['creator']),
               'copy_credit': {r['ad']: r['cp'] for r in rows if r.get('cp')},
               'clickup_credit': {r['ad']: [r['cu']['cs'], r['cu']['ed']] for r in rows if r['cu']}},   # CS = maker on statics (Santi, 15 Dec)
              open(os.path.join(os.path.dirname(os.path.abspath(out)), 'credit_map.json'), 'w'), separators=(',', ':'))
    vc = collections.Counter(r['verdict'] for r in rows)
    print('growth guide:', len(gg_credit), 'DCT numbers credited,', len(gg_conf), 'conflicting;', sum(1 for r in rows if r['gg']), 'ads get a growth guide credit')
    print('statics:', sum(1 for r in rows if r['static']), 'ads,', round(sum(r['spend'] for r in rows if r['static'])), 'spend')
    print(out, len(rows), 'ads', sum(1 for r in rows if r['key'].startswith('set:')), 'keyed by ad set', dict(vc))

if __name__ == '__main__':
    main()
