#!/usr/bin/env python3
"""Every Creative Forge task, for the scorecards and the ads site -> clickup.json (same task fields as the scorecards' data.json).

Why (29 Dec 2026): Make's export stops at 300 tasks, and ClickUp's own "stamp the date" rules stopped on 10 Dec (monthly
automation limit), so Final and Launched stayed empty and the scorecards showed 0 delivered and 0 shipped.

  python3 tools/ads/clickup_tasks.py                    fetch from ClickUp (needs CLICKUP_TOKEN), write clickup.json + status_log.json
  python3 tools/ads/clickup_tasks.py --merge data.json  put clickup.json's tasks into a downloaded data.json (rebuild workflow)

Dates: a date set in ClickUp always wins. When it is empty, the date is the first time we saw the task ready to launch
(final) or in testing / winner / loser (launched), kept in status_log.json, and `auto_dates` names the filled fields.
Stages reached before LOG_FROM are left empty: the bulk imports before that say nothing about the real date."""
import datetime, json, os, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT, LOG = os.path.join(ROOT, 'clickup.json'), os.path.join(HERE, 'status_log.json')
API, LIST_ID = 'https://api.clickup.com/api/v2', '1100330000174593'
LOG_FROM = 1796860800   # 10 Dec 2026 00:00 UTC, the day the ClickUp date rules stopped
FIELDS = {'cs': ['cs'], 'editor': ['editor'], 'verdict': ['verdict'], 'week_verdict': ['week verdict'], 'ad_type': ['ad type'],
          'parent_dct': ['parent dct #', 'parent dct'], 'avatar': ['avatar'], 'angle': ['angle'], 'format': ['format'],
          'started': ['started date', 'started'], 'first_draft': ['1st draft date', '1st draft', 'first draft date', 'first draft'],
          'final': ['final date', 'final'], 'launched': ['launched date', 'launched'], 'dct': ['dct #', 'dct']}
is_live = lambda s: s == 'testing' or 'winner' in s or s == 'loser'
is_done = lambda s: is_live(s) or 'ready to launch' in s


def get(path):
    req = urllib.request.Request(API + path, headers={'Authorization': os.environ['CLICKUP_TOKEN']})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500: raise
            time.sleep(5 * (i + 1))
    raise RuntimeError('ClickUp kept failing')


def all_tasks():
    out, page = [], 0
    while True:
        r = get(f'/list/{LIST_ID}/task?archived=false&include_closed=true&subtasks=true&page={page}')
        out += r.get('tasks', [])
        if r.get('last_page', True) or not r.get('tasks'): return out
        page += 1


def value(f):
    v, opts = f.get('value'), (f.get('type_config') or {}).get('options') or []
    if v in (None, '', []): return None
    if f.get('type') == 'drop_down': return next((o['name'] for o in opts if v in (o.get('orderindex'), o.get('id'))), None)
    if f.get('type') == 'labels': return ', '.join(n for i in v for n in [o.get('label') or o.get('name') for o in opts if o.get('id') == i]) or None
    return str(v)


def row(t):
    fs = {}
    for f in t.get('custom_fields', []): fs.setdefault((f.get('name') or '').strip().lower(), f)
    r = dict(id=t['id'], name=t['name'], url=t['url'], status=(t['status']['status'] or '').lower())
    for k, names in FIELDS.items():
        f = next((fs[n] for n in names if n in fs), None)
        r[k] = value(f) if f else None
    r['dct'] = int(float(r['dct'])) if r['dct'] else None   # the DCT # field only: S1-S24 have none on purpose, their number belongs to V1-V24 too
    if r['parent_dct']: r['parent_dct'] = int(float(r['parent_dct']))
    r['created'] = str(t['date_created'])
    return r


def fill_dates(r, log):
    """Empty Final / Launched <- first time the task was seen in that stage."""
    ev = log.get(r['id'], [])
    for k, ok in (('final', is_done), ('launched', is_live)):
        if r[k] or not ok(r['status']): continue
        i = next((i for i, (_, s) in enumerate(ev) if ok(s)), None)
        if i is None or ev[i][0] < LOG_FROM: continue
        if i == 0 and ev[0][0] - int(r['created']) / 1000 > 2 * 86400: continue   # already there when first seen: date unknown
        r[k] = str(ev[i][0] * 1000)
        r.setdefault('auto_dates', []).append(k)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == '--merge':
        d = json.load(open(sys.argv[2])); c = json.load(open(OUT)) if os.path.exists(OUT) else {}
        if c.get('tasks'): d['tasks'] = c['tasks']; json.dump(d, open(sys.argv[2], 'w'), ensure_ascii=False)
        print(len(d.get('tasks') or []), 'tasks'); return
    now = int(time.time())
    log = json.load(open(LOG)) if os.path.exists(LOG) else {}
    rows = [row(t) for t in all_tasks()]
    if len(rows) < 100: sys.exit(f'Only {len(rows)} tasks came back, keeping the last file')
    for r in rows:
        ev = log.setdefault(r['id'], [])
        if not ev or ev[-1][1] != r['status']: ev.append([now, r['status']])
        fill_dates(r, log)
    json.dump(log, open(LOG, 'w'), sort_keys=True, separators=(',', ':'))
    # checked = day only, so a run where nothing changed commits nothing
    json.dump(dict(checked=datetime.datetime.now(datetime.timezone.utc).date().isoformat(), tasks=rows), open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(len(rows), 'tasks;', sum('final' in r.get('auto_dates', []) for r in rows), 'final and', sum('launched' in r.get('auto_dates', []) for r in rows), 'launched dates filled')


if __name__ == '__main__': main()
