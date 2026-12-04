"""CS / editor per DCT number from the growth guide sheet (Ad Roadmap tab, column F "AUTHOR", e.g. "Joel + Daly").
Joel pointed us to it on 4 Dec 2026. The daily workflow downloads the tab as CSV to raw/growth_guide.csv (the sheet is
link-shared); if the download fails, the last committed copy is used.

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

def _brief_date(t):
    ms = t.get('started') or t.get('created')
    if not ms: return None
    return datetime.datetime.fromtimestamp(int(ms) / 1000, datetime.timezone.utc).date()

def credit_for(name, dct, since, credit, tasks):
    """Growth guide credit for one ad -> (cs, ed) or None. tasks = {dct: [ClickUp tasks]}, since = first spend day (iso)."""
    if not dct or dct not in credit or OWN_SERIES.search(name or ''): return None
    for t in tasks.get(dct, []):
        b = _brief_date(t)
        if not b or not since or since >= (b - datetime.timedelta(days=3)).isoformat(): return None
    return credit[dct]
