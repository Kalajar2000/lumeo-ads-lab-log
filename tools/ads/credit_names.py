"""CS / editor from an ad set name, e.g. "[DCT#548] P-eros//PE-male//A-sexorloads//F-cartoon//AW-problem//ED-Joel//CS-Joel".
Shared by build.py (ads site + lab) and build_credit.py (credit list + scorecard map).
ED-NA / ED-n / ED-na = no editor (statics), returned as 'none'. "ED-Daly/Richard" (CS name with no CS- prefix) also works."""
import re

PEOPLE = {'joel': 'Joel', 'victor': 'Victor', 'richard': 'Richard', 'rich': 'Richard', 'alex': 'Alex', 'santi': 'Santi',
          'hamid': 'Hamid', 'daly': 'Daly', 'dalydee': 'Daly', 'techkid': 'techkidd', 'techkidd': 'techkidd', 'eren': 'Eren', 'joe': 'Joe'}
NONE = {'na', 'n', 'n/a', 'none', ''}

def _person(v):
    v = (v or '').strip().lower()
    if v in NONE: return 'none'
    return PEOPLE.get(v, v.title())

def set_credit(name):
    """-> (cs, ed); '' when the ad set name does not say."""
    n = name or ''
    cs = ed = ''
    m = re.search(r'(?:^|[/_ \]])CS-([A-Za-z]*)', n)
    if m and m.group(1): cs = _person(m.group(1))
    m = re.search(r'(?:^|[/_ \]])ED-([A-Za-z/]*)', n)
    if m:
        ed = _person(m.group(1).split('/')[0]) if m.group(1).split('/')[0] else ''
    if not cs:   # "ED-Daly/Richard" or "ED-Hamid//Joel": a bare name right after the ED token is the CS
        m = re.search(r'ED-[A-Za-z]+/{1,2}([A-Za-z]+)\b(?!-)', n)
        if m and m.group(1).lower() in PEOPLE: cs = PEOPLE[m.group(1).lower()]
    if not cs and re.match(r'\s*Alex_', n, re.I): cs = 'Alex'   # Alex's own series (Alex_DCT#017...), the natives (Santi, 15 Dec)
    if cs == 'none': cs = ''
    return cs, ed

def set_dct(name):
    m = re.search(r'DCT\s*#?\s*(\d{1,4})', name or '', re.I) or re.match(r'\s*[VN](\d{1,4})_W\d', name or '')   # V1300_W50_... = ClickUp name on the ad set
    return int(m.group(1)) if m else None

def overrides(picks):
    """Names and verdicts written into picks.json keys (see pickstore.js): "~cs~<key>~<name>", "~ed~<key>~<name>",
    "~v~<ad name>~<verdict>". The Make save webhook only accepts team names in its fields, so any other name goes in the key.
    -> {'cs': {key: name}, 'ed': {key: name}, 'v': {ad name: verdict}}"""
    out = {'cs': {}, 'ed': {}, 'v': {}}
    for k in picks or {}:
        m = re.match(r'^~(cs|ed|v)~(.*)~([^~]*)$', k)
        if m: out[m.group(1)][m.group(2)] = m.group(3)
    return out

PY_VERDICT = {'Breakthrough': 'breakthrough', 'Spend Winner': 'spend-winner', 'KPI Winner': 'kpi-winner', 'Loser': 'loser', 'Too early': 'untested'}

def manual_verdict(ov, names, py=True):
    """Verdict set by hand for any of these ad names (biggest first), '' if none. Names match with " - Copy" dropped.
    py=True returns build.py's labels (spend-winner, ...); False the page labels (Spend Winner, ...)."""
    v = _manual(ov, names)
    return PY_VERDICT.get(v, '') if py else (v if v in PY_VERDICT else '')

def _manual(ov, names):
    norm = lambda n: re.sub(r'\s*-\s*Copy.*$', '', n or '').strip()
    by = {norm(a): v for a, v in (ov.get('v') or {}).items()}
    for n in names:
        if n in ov.get('v', {}): return ov['v'][n]
        if norm(n) in by: return by[norm(n)]
    return ''
