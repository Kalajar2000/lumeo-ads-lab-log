"""CS / editor per DCT number from the growth guide sheet (Ad Roadmap tab, column F "AUTHOR", e.g. "Joel + Daly").
Joel pointed us to it on 4 Dec 2026. Santi: a one-time source, so raw/growth_guide.csv is a frozen copy of the tab
taken 4 Dec 2026 and is not downloaded again. New ads get credit from ClickUp, picks and ad set names.

Rules (Santi: credits only from real sources, no loose matching):
  - "Joel + Daly", "Richard+techkid", "Richard_Hamid", "Suleiman (+Daly)" -> CS, editor. "Joel" alone -> CS only, editor unknown.
  - A DCT number listed more than once with different CS or different editors is a conflict and gives no credit at all.
  - Only ads named in the shared DCT series get it. Santi's, Victor's and Alex's own series (SAN_, Santi-, S_DCT, CS-victor,
    Alex_, W46_DCT..., SANTIV, JKX, BFCM, creator trybe ads) reuse the same numbers, so they are skipped.
  - If a ClickUp task has that DCT number and the ad first spent on or after the brief date minus 3 days, the ad belongs to
    the ClickUp brief (same number, newer series), so the sheet is skipped for it.
"""
import csv, re, os, datetime, collections

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, 'raw', 'growth_guide.csv')

ALIAS = {'joel': 'Joel', 'richard': 'Richard', 'ricahrd': 'Richard', 'rich': 'Richard', 'victor': 'Victor', 'alex': 'Alex',
         'santi': 'Santi', 'suleiman': 'Suleiman', 'daly': 'Daly', 'dalydee': 'Daly', 'hamid': 'Hamid', 'techkid': 'techkidd',
         'techkidd': 'techkidd', 'ibad': 'Ibaad', 'ibaad': 'Ibaad', 'marcos': 'Marcos', 'eren': 'Eren', 'joe': 'Joe'}

OWN_SERIES = re.compile(r'^\s*(SAN_|SANTI|S_DCT|ALEX_|JKX|BFCM|W\d+_DCT|V\d+_W\d)|CS-[a-z]|trybe=|_Lumeo', re.I)

def series_owner(name):
    """CS whose own numbering an ad name uses ('santi', 'alex', 'victor', 'joel'), '?' for an own series with no known owner, '' for the shared series."""
    n = name or ''
    if re.match(r'^\s*(SAN_|SANTI|S_DCT)', n, re.I): return 'santi'
    if re.match(r'^\s*ALEX_', n, re.I): return 'alex'
    m = re.search(r'CS-([a-z]+)', n, re.I)
    if m: return m.group(1).lower()
    if re.match(r'^\s*JKX', n, re.I): return 'joel'
    if OWN_SERIES.search(n): return '?'
    return ''

def _person(s):
    return ALIAS.get(re.sub(r'[^a-z]', '', (s or '').lower()))

def parse_author(a):
    """-> (cs, ed) with ed '' when the cell names no editor; None when it is not a known name ("Tekhan", "276(HeadlineIT)")."""
    a = (a or '').strip()
    if not a: return None
    parts = [p for p in re.split(r'\s*(?:\(\s*\+|\+|_|\))\s*', a) if p.strip()]
    cs = _person(parts[0]) if parts else None
    if not cs: return None
    ed = _person(parts[1]) if len(parts) > 1 else None
    if len(parts) > 1 and not ed: return None
    return cs, ed or ''

def load(path=CSV):
    """-> (credit {dct: (cs, ed)}, conflicts {dct: [cells]}, unreadable [(dct, cell)])"""
    if not os.path.exists(path): return {}, {}, []
    rows = list(csv.reader(open(path, encoding='utf-8')))
    if not rows: return {}, {}, []
    head = [h.strip().upper() for h in rows[0]]
    try: di, ai = head.index('DCT #'), head.index('AUTHOR')
    except ValueError: return {}, {}, []
    by, bad = collections.defaultdict(list), []
    for r in rows[1:]:
        if len(r) <= max(di, ai): continue
        m = re.match(r'^\s*(\d{1,4})\s*$', r[di])
        if not m: continue
        d, cell = int(m.group(1)), r[ai].strip()
        p = parse_author(cell)
        if p is None:
            if cell: bad.append((d, cell))
            continue
        by[d].append((p, cell))
    ok, conf = {}, {}
    for d, ps in by.items():
        css = {p[0] for p, _ in ps}
        eds = {p[1] for p, _ in ps if p[1]}
        if len(css) > 1 or len(eds) > 1:
            conf[d] = sorted({c for _, c in ps}); continue
        ok[d] = (css.pop(), eds.pop() if eds else '')
    return ok, conf, bad

def brief_date(t):
    """Same rule as the scorecard (app.js briefDate): Started date, else the Monday of the _W<week>_ in the task name, else Created.
    Created alone is late for tasks rebuilt from the Brief Queue on 2 Dec."""
    if t.get('started'): return datetime.datetime.fromtimestamp(int(t['started']) / 1000, datetime.timezone.utc).date()
    m = re.search(r'_W(\d{1,2})_', t.get('name') or '')
    if m:
        y = datetime.datetime.fromtimestamp(int(t.get('created') or 0) / 1000, datetime.timezone.utc).year if t.get('created') else datetime.date.today().year
        return datetime.date.fromisocalendar(y, int(m.group(1)), 1)
    if t.get('created'): return datetime.datetime.fromtimestamp(int(t['created']) / 1000, datetime.timezone.utc).date()
    return None

def credit_for(name, dct, since, credit, tasks):
    """Growth guide credit for one ad -> (cs, ed) or None. tasks = {dct: [ClickUp tasks]}, since = first spend day (iso)."""
    if not dct or dct not in credit or OWN_SERIES.search(name or ''): return None
    for t in tasks.get(dct, []):
        b = brief_date(t)
        if not b or not since or since >= (b - datetime.timedelta(days=3)).isoformat(): return None
    return credit[dct]
