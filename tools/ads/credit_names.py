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
    if cs == 'none': cs = ''
    return cs, ed

def set_dct(name):
    m = re.search(r'DCT\s*#?\s*(\d{1,4})', name or '', re.I)
    return int(m.group(1)) if m else None
