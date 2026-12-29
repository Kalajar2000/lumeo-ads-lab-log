#!/usr/bin/env python3
"""Build ads.json (the ads source of truth) from raw Meta pulls + tags.

Inputs (in tools/ads):
  raw/*.json         rows [ad_id, ad_name, date_start, spend, revenue, purchases, impressions, v3s, thruplays]
  tags.json          concept -> {angle, avatar, format, desc, src}
  queue.json         Brief Queue rows (Live/Queue/Statics) for author/editor/concept names
Output: ads.json
"""
import json, re, glob, collections, datetime, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from credit_names import set_credit, _person, overrides, manual_verdict

HERE = os.path.dirname(os.path.abspath(__file__))
AUTO_ANCHOR = '2026-11-24'
BAR = 1.1              # fallback KPI when a campaign has no earlier week to set its own ROAS
SHARE = 0.10           # IDGAF: capturing 10-30%+ of total campaign spend (we use the 10% floor)
GROWTH = 0.10          # IDGAF: campaign budget up 10% to 100%+ week over week because of the ad
MIN_WEEK = 500         # a week only counts if the concept spent at least this much in it
# Joel: "10% or more of the ENTIRE daily spend at KPI [1.1 ROAS]". A concept alone in its own test campaign
# owns 100% of that campaign, so share and budget growth are measured on the whole ad account, and KPI is 1.1.
# Set SCOPE='campaign' to measure them per campaign with the campaign's initial ROAS (IDGAF read literally).
SCOPE = 'account'
KPI_MIN_PUR = 3
MIN_TEST = 100         # under this lifetime spend the concept never really got tested

VIEW_RATE = 0.10   # images log a few 3-second plays (up to about 5% of impressions); above this it is a video whatever Meta's flag says

def concept_key(name):
    n = name.strip()
    m = re.search(r'^(.*?)_Lumeo®.*trybe', n)
    if m or 'trybe=' in n:
        who = re.split(r'_Lumeo', n)[0].strip()
        return 'Creator: ' + who
    m = re.match(r'SAN_W\d+_DCT(\d+)', n)
    if m: return 'SAN-%03d' % int(m.group(1))
    m = re.match(r'W\d+_DCT(\d+)', n)
    if m: return '#%d' % int(m.group(1))
    m = re.search(r'CS-victor\s*\[DCT#?(\d+)', n, re.I)
    if m: return 'VS-%03d' % int(m.group(1))
    m = re.match(r'Alex_DCT#?(\d+)', n, re.I)
    if m: return 'ALEX-%03d' % int(m.group(1))
    m = re.match(r'BFCM#?(\d+)', n, re.I)
    if m: return 'BFCM-%03d' % int(m.group(1))
    m = re.match(r'TEMPLATE#\s*(\((\d+)\))?', n, re.I)
    if m: return 'TEMPLATE#' + (' (%s)' % m.group(2) if m.group(2) else '')
    m = re.match(r'JKX\s*(\d+)', n, re.I)
    if m: return 'JKX-%d' % int(m.group(1))
    # ClickUp task names used as ad names (Santi, 6 Dec): "V1300_W50_CS-..." or short "V1300 - SL". Statics "S12_W44_..." are VS-.
    m = re.match(r'V(\d{1,4})_W\d', n) or re.match(r'V(\d{3,4})(?![\d.])', n)
    if m: return '#%d' % int(m.group(1))
    m = re.match(r'S(\d{1,4})_W\d', n)
    if m: return 'VS-%03d' % int(m.group(1))
    if re.match(r'SANTI?V?\d', n, re.I): return 'SANTI'
    m = re.search(r'DCT\s*#?\s*(\d{1,4})', n, re.I)
    if m: return '#%d' % int(m.group(1))
    m = re.match(r'(?:ad|lumeos?#?|batch#?)\s*(\d{1,4})', n, re.I)
    if m: return '#%d' % int(m.group(1))
    m = re.match(r'(\d{1,4})(?!\d)', n)
    if m: return '#%d' % int(m.group(1))
    base = re.sub(r'\s*-\s*Copy.*$', '', n)
    base = re.sub(r'\s*\(\d+\)$', '', base)
    base = re.sub(r'[\s_-]*(v|h)\d+\w*$', '', base, flags=re.I).strip()
    return base or n


# Lander split (Santi, 6 Dec): one ClickUp task / one number per creative; when it runs to more than one page, the 2nd
# AD SET keeps the ClickUp name (V1300_W50_...) with the last part changed to the page (SL). The ad name is a fallback. Spend groups by number
# for the verdict; the page code only splits that spend so we can see which page did better.
LANDER_RE = re.compile(r'(?:^|[\s\-_()\[\]/])(vpdp|pdp|sl|lp|quiz|adv|listicle)(?=$|[\s\-_()\[\]/])', re.I)
def lander_of(name):
    n = re.sub(r'\s*-\s*Copy.*$', '', name or '').strip()
    m = re.search(r'_URL-([A-Za-z0-9-]+)', n)
    if m: return m.group(1).lower()
    hits = LANDER_RE.findall(n)
    if hits: return hits[-1].upper()
    m = re.search(r'[a-z)](VPDP|PDP|SL)$', n, re.I)   # glued on: "BFCMSL", "(rj)SL"
    if m: return m.group(1).upper()
    return ''

CU_SET = re.compile(r'^\s*([VSN])(\d{1,4})[A-Z]*_W\d')   # letters after the number = page: V1066PDP_W50_...
LANDER_TOKEN = re.compile(r'^(VPDP|PDP|LPS?\d*|QFN?\d*|QFV\d+|SL|LISTICLE(?:\s*#\s*\d+)?|ADV(?:\s*#\s*\d+)?|QUIZ|TRT)\b', re.I)
STATIC_SET = re.compile(r'/F-(?:static|image|carousel|meme|comic|timeline)\b', re.I)
OWN_CODE = re.compile(r'^\s*([VS])(\d{4})_V\d')
def set_number(aset, name):
    """The number the AD SET gives this ad, when the set is the authority, else None (then the ad name decides).
    - ClickUp-style set, V1033_W49_... or V1066PDP_W50_...: always.
    - [DCT#1035SL] ...: ClickUp numbers from 1000 up are unique, so always.
    - [DCT#576] ... holding an ad whose own number is under 100 ("DCT 57 V1", "8", "10"): those are variant numbers or typos,
      not the old concepts 8, 10 or 57 (22 Dec: they were credited to Santi's V9 / V12 and split S1035 into five concepts).
    - [DCT#570SL] ...F-image...CS-Richard holding statics named by a bare number ("478"): image counters, not V478, a Joel
      video (29 Dec: his card got Richard's static).
    - Any other set (BROAD, BOF, zombie): the ad's own ClickUp code from 1000 up, S1144_V1_NYSale -> S1144 (29 Dec)."""
    m = CU_SET.match(aset or '')
    if m: return int(m.group(2))
    m = OWN_CODE.match(name or '')
    if m: return int(m.group(2))
    m = re.match(r'\s*\[DCT\s*#?\s*(\d{3,4})', aset or '', re.I)
    if not m: return None
    n = int(m.group(1))
    if n >= 1000: return n
    if re.match(r'#(\d{1,2})$', concept_key(name or '')): return n
    if re.fullmatch(r'\s*\d{3}(\s*-\s*Copy(\s*\d+)?)*\s*', name or '', re.I) and STATIC_SET.search(aset) and re.search(r'CS-[A-Za-z]', aset): return n
    return None

def set_concept(aset, name=''):
    """Ad sets carry the ClickUp name (Santi, 6 Dec): V1300_W50_CS-..._URL-..._PG-... (S = static, N = other prefix).
    Older [DCT#n] sets: see set_number()."""
    n = set_number(aset, name)
    if n is None: return None
    m = CU_SET.match(aset or '') or OWN_CODE.match(name or '')
    static = m.group(1) == 'S' if m else n >= 1000 and bool(STATIC_SET.search(aset))   # S numbers exist from 1000 up in [DCT#] sets
    return ('VS-%03d' if static else '#%d') % n

def lander_of_set(aset):
    """Page code from the ad set name. ClickUp-style: the 2nd ad set keeps the ClickUp name with the last part changed
    to the page (..._PG-lumeo_SL or ..._URL-sl_...); the URL- slot otherwise. Older sets: what follows the DCT number,
    'DCT#332 (PDP)', 'DCT#398 - QF', '[DCT#570SL] ...', when it is a page code (PDP, LP2, QF, SL, Listicle #2, ADV#1...)."""
    n = re.sub(r'\s*-\s*Copy.*$', '', aset or '').strip()
    if not n: return ''
    if CU_SET.match(n):
        segs = n.split('_')
        last = segs[-1].strip()
        if last and not re.match(r'^[A-Z]{1,3}-', last): return last.upper()
        pg = re.search(r'_PG-([A-Za-z0-9-]+)$', n)
        if pg and LANDER_TOKEN.match(pg.group(1)): return pg.group(1).upper()
        m = re.search(r'_URL-([A-Za-z0-9-]+)', n)
        if not m: return ''
        return m.group(1).upper() if LANDER_TOKEN.fullmatch(m.group(1)) else m.group(1).lower()
    m = re.search(r'DCT\s*#?\s*\d{1,4}([^\]]*?)(?:\]|$)', n) if n.startswith('[') else re.search(r'DCT\s*#?\s*\d{1,4}(.*)$', n)
    if not m: return ''
    rest = re.sub(r'[\[\]()|/]+', ' ', m.group(1)).strip(' -–')
    t = LANDER_TOKEN.match(rest.strip())
    return re.sub(r'\s+', '', t.group(1)).upper() if t else ''

def page_of(name, aset):
    """Ad set code first (that is where the team names it), then the ad name."""
    return lander_of_set(aset) or lander_of(name)

def lander_split(by):
    """by = {code: [spend, rev, purchases, ads]} -> list for the page, only when 2+ pages got spend."""
    live = {k: v for k, v in by.items() if v[0] > 0}
    if len(live) < 2: return None
    return [dict(code=k or 'none', spend=round(v[0], 2), roas=round(v[1] / v[0], 3) if v[0] else 0, pur=int(v[2]), ads=v[3])
            for k, v in sorted(live.items(), key=lambda z: -z[1][0])]

ANGLE_KW = [
  ('medical', r'vasectom|\btrt\b|snip|finasteride|prescription'),
  ('girth', r'girth|thick|\binch(es)?\b|size ?up|condom'),   # girth angle (Santi, 15 Dec): before her/volume so "+2.3 inches of girth" lands here
  ('offer', r'offer|sale|deadline|bfcm|black ?friday|price|discount|stock|last ?call|subscribe|value|risk ?free'),
  ('failed', r'pill|other brand|counterfeit|scam|\bvs\b|stack|tried|nobody tests|tested ?5|ruined|dont get|do ?not recommend|blue ?pill'),
  ('hard', r'hard|\bed\b|soft|stay ?hard|premature|last ?longer|erect|wood|morning'),
  ('age', r'\bage\b|after ?50|at ?52|\bold\b|decline|years|man i used to be|written ?off|four ?signs|aging'),
  ('her', r'\bher\b|she|wife|girl|partner|boyfriend|husband|woman|roommate|apology|confession|noticed|alicia'),
  ('timeline', r'14 ?days|first ?14|timeline|weeks|day ?\d|week ?\d'),
  ('mechanism', r'mechanism|inside|blood|ingredient|doctor|urologist|plumbing|x-?ray|hypovol|skeleton|explainer|reasons'),
  ('gummy', r'taste|gumm|flavor|eggplant'),
  ('proof', r'review|testimonial|proof|refund|guarantee'),
  ('volume', r'rope|load|volume|bigger|dribbl|spill|finish|towel|laundry|c\*?m|surprised|amount'),
]
FORMAT_KW = [
  ('animation', r'lego|skeleton|clay|toy|cartoon|3d|animation|animated|mannequin|monkey|1900s|whiteboard animation|ai ?absurd|gta'),
  ('podcast', r'podcast|panel clip'),
  ('ai-ugc', r'ai[ -]?ugc|ai ugc|realistic ai'),
  ('ugc', r'\bugc\b|talking head|selfie|voice-?note|car selfie'),
  ('static-whiteboard', r'whiteboard'),
  ('static-native', r'comment|screenshot|imessage|notes app|reddit|forum'),
]
CU_ANGLE = {'more-is-better':'volume','ropes-not-drops':'volume','measurable-result':'volume','her-reaction':'her','buy-it-for-him':'her',
  'hard-and-lasting':'hard','goes-soft':'hard','blood-flow':'mechanism','the-marker-nobody-checks':'mechanism','decline-not-age':'age','after-35-drop':'age',
  'get-back-what-you-lost':'age','failed-solutions':'failed','diy-stack':'failed','other-brands':'failed','offer':'offer','side-effect':'medical','vasectomy':'medical',
  'week-by-week':'timeline','taste':'gummy','the-gummy':'gummy',
  'increases-girth':'girth','increase-girth':'girth','girth':'girth','size':'girth'}   # girth angle (Santi, 15 Dec)
AVATAR_FROM_ANGLE = {'age':'faded-firehose','medical':'faded-firehose','her':'partner-pleaser','hard':'partner-pleaser','volume':'amplifier'}

def kw(text, table):
    t = (text or '').lower()
    for k, pat in table:
        if re.search(pat, t): return k
    return None

def load_queue():
    p = os.path.join(HERE, 'raw', 'queue2.json')
    if not os.path.exists(p): return {}
    out = {}
    for vr in json.load(open(p)):
        tab = vr['range'].split('!')[0].strip("'")
        vals = vr.get('values', [])
        if not vals: continue
        hdr = [h.strip().upper() for h in vals[0]]
        for r in vals[1:]:
            row = dict(zip(hdr, r + [''] * (len(hdr) - len(r))))
            d = row.get('DCT #', '')
            m = re.search(r'(\d+)', d)
            if not m or not d.upper().startswith(('DCT', 'JKX')): continue
            n = int(m.group(1)); auth = row.get('AUTHOR', '')
            if tab == 'Statics': key = 'VS-%03d' % n
            elif d.upper().startswith('JKX'): key = 'JKX-%d' % n
            elif tab == 'Live' and auth == 'Santi' and n < 100: key = 'SAN-%03d' % n
            elif tab == 'Queue' and auth == 'Alex' and n < 100: key = 'ALEX-%03d' % n
            else: key = '#%d' % n
            text = ' '.join([row.get('AD CONCEPT', ''), row.get('NOTES', ''), row.get("QUICK HYPOTHESIS/WHY WE'RE TESTING", '')])
            out.setdefault(key, dict(concept=row.get('AD CONCEPT', ''), cs=auth, editor=row.get('ASSIGNED', '') if row.get('ASSIGNED', '') not in ('N/A',) else '',
                                     ad_type=row.get('AD TYPE', ''), file_type=row.get('FILE TYPE', ''), text=text, tab=tab, week=row.get('WEEK', '')))
    return out

def load_clickup():
    """ClickUp tasks by '#<DCT>'. Reads today's export from the scorecards (raw/scorecard_data.json, downloaded by the daily
    workflow from data.json, which Make refreshes every morning). clickup_tasks.json is the 27 Nov snapshot, used only if
    the live file is missing. A number held by two tasks is ambiguous and left out, same as the scorecard."""
    live = os.path.join(HERE, 'raw', 'scorecard_data.json')
    tasks = []
    if os.path.exists(live):
        try: tasks = json.load(open(live)).get('tasks') or []
        except Exception: tasks = []
    if not tasks:
        p = os.path.join(HERE, 'clickup_tasks.json')
        tasks = json.load(open(p)) if os.path.exists(p) else []
    def key(t):   # same series rules as concept_key (Dec 4 audit): Santi's and Alex's V<100 and statics have their own ad names
        n, d, cs = t.get('name') or '', t['dct'], (t.get('cs') or '').lower()
        if n.startswith('S') and re.match(r'S\d', n): return 'VS-%03d' % d
        if d < 100 and cs == 'santi': return 'SAN-%03d' % d
        if d < 100 and cs == 'alex': return 'ALEX-%03d' % d
        return '#%d' % d
    keyed = [(key(t), t) for t in tasks if t.get('dct')]
    cnt = collections.Counter(k for k, _ in keyed)
    return {k: t for k, t in keyed if cnt[k] == 1}

AS_ANGLE = {'size':'girth','girth':'girth','increasesgirth':'girth','erection':'hard','lastlonger':'hard','confidence':'hard',
 'vasec':'medical','vasectomy':'medical','fin':'medical','finasteride':'medical','prostate':'medical','fertility':'medical','sperm':'medical','trtballs':'medical','fillballs':'medical',
 'fakes':'failed','tierlist':'failed','comparison':'failed','alternative':'failed','scam':'failed','failedsolutions':'failed',
 'impressher':'her','herdesire':'her','herdesires':'her','sexorloads':'her','caught':'her','apology':'her','hyperspermia':'her',
 'stopdribbling':'volume','dribblersad':'volume','small':'volume','smallloads':'volume','sadloads':'volume','biggerload':'volume','biggerloads':'volume','bigloads':'volume','shootropes':'volume','impressiveloadsfast':'volume',
 'dadloads':'age','agesymptoms':'age','age':'age','reviews':'proof','newmechanism':'mechanism','thatsit':'offer'}
AS_FORMAT = {'static':'static-image','image':'static-image','timeline':'static-image','broll':'video','aibroll':'video','video':'video','sitcom':'video','song':'video','aisong':'video',
 'aiugc':'ai-ugc','animation':'animation','cartoon':'animation','pixar':'animation','zackdfilm':'animation','skellie':'animation','claymation':'animation','crochet':'animation','talkingobject':'animation','talkingobjects':'animation','objects':'animation',
 'pod':'podcast','podcast':'podcast'}
AS_AVATAR = {'partner':'the-partner','dads':'faded-firehose','malevasectomy':'faded-firehose','bph':'faded-firehose','trt':'faded-firehose'}

def adset_tags(name):
    """Old ad set codes ([DCT#583] P-eros//PE-male//A-girth//F-static) and, since W49, the ClickUp task name on the ad set
    (S1110_W50_CS-victor_ED-_PE-believes-girth-pleases-partner_A-increases-girth, measurable-result_AW-problem_T-..._F-static)."""
    t = {}
    n = name or ''
    if re.match(r'[VS]\d{1,4}[A-Z]*_W\d', n):
        m = re.search(r'_A-([^_]*)', n)
        if m:
            angs = [CU_ANGLE.get(a.strip().lower()) for a in m.group(1).split(',')]
            angs = [a for a in angs if a]
            if angs: t['angle'] = 'girth' if 'girth' in angs else angs[0]
        m = re.search(r'_F-([a-z0-9-]+)', n, re.I)
        if m:
            f = m.group(1).lower().replace('-', '')
            if AS_FORMAT.get(f): t['format'] = AS_FORMAT[f]
        m = re.search(r'_PE-([a-z0-9-]+)', n, re.I)
        if m and 'girth' in m.group(1).lower(): t['avatar'] = 'increase-girth'
        return t
    m = re.search(r'/A-([a-z0-9]+)', name or '')
    if m and AS_ANGLE.get(m.group(1)): t['angle'] = AS_ANGLE[m.group(1)]
    m = re.search(r'/F-([a-z0-9]+)', name or '')
    if m and AS_FORMAT.get(m.group(1)): t['format'] = AS_FORMAT[m.group(1)]
    m = re.search(r'/PE-([a-z0-9]+)', name or '')
    if m and AS_AVATAR.get(m.group(1)): t['avatar'] = AS_AVATAR[m.group(1)]
    return t

_PK = None
GUIDE = {}
VFO_NAMES = set()
SETCON = {}   # VFO ad name -> concept, when the ad set decides it (build_credit.py)
CUCRED = {}   # VFO ad name -> [cs, ed] from a ClickUp task that passed the brief-date check (build_credit.py)

def load_picks():
    """Saved CS / editor picks (scorecards picks.json, fetched by the workflow to raw/picks.json) and the ad -> credit key map."""
    global _PK
    if _PK is None:
        root = os.path.dirname(os.path.dirname(HERE))
        try: picks = json.load(open(os.path.join(HERE, 'raw', 'picks.json')))
        except Exception: picks = {}
        try: VFO_NAMES.update(r['ad'] for r in json.load(open(os.path.join(root, 'credit.json'))).get('rows', []))
        except Exception: pass
        try: cm = json.load(open(os.path.join(root, 'credit_map.json'))); cmap = cm.get('map', {}); GUIDE.update(cm.get('guide_credit') or {}); CUCRED.update(cm.get('clickup_credit') or {}); SETCON.update(cm.get('set_concept') or {})
        except Exception: cmap = {}
        _PK = (picks, cmap, overrides(picks))
    return _PK

def _real(v):
    v = (v or '').strip()
    return '' if v.lower() in ('', 'other', 'creator', 'none', '-') else v

def load_adsets():
    out = {}
    daily = os.path.join(HERE, 'raw', 'names_daily.json')   # newest ad set names (daily pull), read last so they win
    files = [f for f in sorted(glob.glob(os.path.join(HERE, 'raw', 'names_*.json'))) if f != daily] + sorted(glob.glob(os.path.join(HERE, 'raw', 'auto_*.json')))
    for f in files + ([daily] if os.path.exists(daily) else []):
        for x in json.load(open(f)):
            if len(x) > 10: out[x[0]] = (x[9], x[10])
    return out

def task_fits(t, first):
    """DCT numbers under 1000 were reused (old ads vs new ClickUp briefs). The task only counts for a concept that first spent
    on or after its brief date minus 3 days (brief = Started, else the name's W-week Monday, else Created). Same rule as the scorecard."""
    if (t.get('dct') or 0) >= 1000 or not first: return True
    b = None
    if t.get('started'): b = datetime.datetime.fromtimestamp(int(t['started']) / 1000, datetime.timezone.utc).date()
    else:
        m = re.search(r'_W(\d{1,2})_', t.get('name') or '')
        if m:
            y = datetime.datetime.fromtimestamp(int(t.get('created') or 0) / 1000, datetime.timezone.utc).year if t.get('created') else datetime.date.today().year
            b = datetime.date.fromisocalendar(y, int(m.group(1)), 1)
        elif t.get('created'): b = datetime.datetime.fromtimestamp(int(t['created']) / 1000, datetime.timezone.utc).date()
    return not b or first[:10] >= (b - datetime.timedelta(days=3)).isoformat()

def enrich(c, manual, queue, cu):
    k = c['key']; tag = dict(angle=None, avatar=None, format=None, desc='', src=[], cs='', editor='', concept='')
    creator = k.startswith('Creator: ')
    q = queue.get(k)
    if q:
        tag['concept'] = q['concept']
        tag['src'].append('Brief Queue ' + q['tab'])
    t = cu.get(k)
    if t and not task_fits(t, c.get('first')): t = None   # old ad that reused a ClickUp number
    if t:
        if t.get('angle'):
            angs = [CU_ANGLE.get(a.strip()) for a in t['angle'].split(',')]
            angs = [a for a in angs if a]
            if angs: tag['angle'] = 'girth' if 'girth' in angs else angs[0]   # girth wins when the task lists it (Santi, 15 Dec)
        if t.get('avatar'): tag['avatar'] = t['avatar']
        if t.get('format'): tag['format'] = t['format'].split(',')[0].strip()
        # CS / editor from the task only when the task really is this ad's brief. DCT numbers were reused across series
        # (Santi's / Victor's V1-V326 vs older ads), so for VFO ads trust ClickUp only where build_credit's brief-date check passed.
        if not any(n in VFO_NAMES for n in c['names']):
            tag['cs'] = (t.get('cs') or '').title(); tag['editor'] = (t.get('editor') or '')
        tag['src'].append('ClickUp')
    load_picks()
    # VFO: ClickUp task per ad, brief date checked. Ad names like "7" repeat: when the ad's set puts it in another concept (S1092),
    # that task says nothing about the old concept #7.
    hit = next((CUCRED[n] for n in c['names'] if n in CUCRED and SETCON.get(n, k) == k), None)
    if hit:
        tag['cs'] = (hit[0] or '').title(); tag['editor'] = hit[1] or ''
        if 'ClickUp' not in tag['src']: tag['src'].append('ClickUp')
    at = c.get('adset_tags') or {}
    if at:
        used = False
        for f in ('angle', 'format', 'avatar'):
            if at.get(f) and not tag[f]: tag[f] = at[f]; used = True
        if used: tag['src'].append('Ad set name')
    # CS / editor (Santi, 2 Dec): ClickUp first, then a saved pick, then the CS- / ED- part of the ad set name,
    # and the Brief Queue sheet only when none of those says.
    picks, cmap, ov = load_picks()
    for n in c['names']:
        pk = dict(picks.get(n) or {}); pk.update({f: v for f, v in (picks.get(cmap.get(n, n)) or {}).items() if _real(v)})
        for f in ('cs', 'ed'):   # any name typed on the credit list ("none" = no editor) beats the normal pick
            v = ov[f].get(cmap.get(n, n)) or ov[f].get(n)
            if v and not tag['cs' if f == 'cs' else 'editor']:
                if v.lower() == 'none': tag['cs' if f == 'cs' else 'editor'] = 'none'
                else: pk[f] = v
        if not tag['cs'] and _real(pk.get('cs')): tag['cs'] = _real(pk['cs'])
        if not tag['editor'] and _real(pk.get('ed')): tag['editor'] = _real(pk['ed'])
    for aset, _ in (c.get('adsets') or collections.Counter()).most_common():
        cs, ed = set_credit(aset)
        if not cs and not ed: continue
        if not tag['cs'] and cs: tag['cs'] = cs
        if not tag['editor'] and ed and ed != 'none': tag['editor'] = ed
        break
    for n in c['names']:   # growth guide sheet, column F (credit_map.json guide_credit, built by build_credit.py)
        g = GUIDE.get(n)
        if not g: continue
        if not tag['cs'] and g[0]: tag['cs'] = g[0]
        if not tag['editor'] and g[1]: tag['editor'] = g[1]
        break
    if q and not (k.startswith('#') and any(n in VFO_NAMES for n in c['names'])):   # '#n' Brief Queue rows have no date check, so not for VFO ads
        if not tag['cs']: tag['cs'] = q['cs']
        if not tag['editor']: tag['editor'] = q['editor']
    # one spelling per person (Daly, not dalydee / Daly Dee; techkidd; Richard, not Rich); NA = no editor
    for f in ('cs', 'editor'):
        v = _person(re.sub(r'\s+dee$', '', tag[f] or '', flags=re.I)) if tag[f] else ''
        tag[f] = '' if v == 'none' else v
    names = [re.split(r'_Lumeo', n)[0] for n in c['names']]
    text = ' '.join([(q or {}).get('text', ''), ' '.join(names)])
    if not tag['angle']:
        a = kw(text, ANGLE_KW)
        if a: tag['angle'] = a; tag['src'].append('keyword match (my read)')
    if not tag['format']:
        f = kw(text, FORMAT_KW)
        if k.startswith('Creator: '): f = 'creator-ugc'
        if f: tag['format'] = f
    if not tag['format']:
        no_views = c['v3'] == 0 and c['tp'] == 0
        tag['format'] = 'static-image' if no_views else 'video'
        tag['src'].append('format guessed from view data')
    m = manual.get(k, {})
    for f in ('angle', 'avatar', 'format', 'desc'):
        if m.get(f) and m[f] != 'untagged': tag[f] = m[f]
    if m.get('src'): tag['src'] = [m['src']] + [s for s in tag['src'] if s.startswith('Brief') or s == 'ClickUp']
    if not tag['avatar'] and tag['angle']: tag['avatar'] = AVATAR_FROM_ANGLE.get(tag['angle'])
    if creator: tag['cs'] = tag['editor'] = ''   # creator ads: nobody gets the credit, the pages say "Creator ad" (Santi, 22 Dec)
    if (tag['format'] or '').startswith('static') and tag['cs']:
        tag['editor'] = tag['cs']   # statics: the CS who briefed it also made it (Santi, 15 Dec)
    tag['src'] = '; '.join(dict.fromkeys(tag['src']))
    return tag

def week_of(d):
    dt = datetime.date.fromisoformat(d[:10])
    return (dt - datetime.timedelta(days=dt.weekday())).isoformat()

def verdict(c, camp_weeks):
    """IDGAF definitions + Joel's numbers, by Monday week. "Pool" = the ad account (SCOPE='account') or campaign.
    Share        = concept spend in the pool that week / the pool's total spend that week.
    Ref budget   = the pool's spend the week before the concept launched in it
                   (a pool born with the concept uses its own launch week as the reference).
    Breakthrough = a week at 10%+ share and 1.1+ ROAS where the pool spends 10%+ more than the ref budget
                   and the concept spends more than in its own launch week (week 1 winners can become this in week 2-3).
    Spend winner = reached 10%+ share, but never with the budget growing at KPI.
    KPI winner   = never reached 10% share, ROAS at or above KPI (3+ purchases).
    Loser        = never reached 10% share and below KPI."""
    info = dict(peak_share=0, peak_week=None, share_weeks=0, bt_week=None, kpi=None, bt_roas=None)
    if c['spend'] < MIN_TEST: return 'untested', info
    launch, base_w, base_s = {}, 0.0, 0.0
    for (camp, wk), (sp, rev) in sorted(c['weeks'].items(), key=lambda z: z[0][1]):
        if camp in launch: continue
        launch[camp] = (wk, sp)
        prev = (datetime.date.fromisoformat(wk) - datetime.timedelta(days=7)).isoformat()
        ts, tr = camp_weeks[camp].get(prev, (0, 0))
        if ts <= 0:   # campaign started with this concept: its launch week minus the concept
            ts, tr = camp_weeks[camp].get(wk, (0, 0)); ts, tr = ts - sp, tr - rev
        kpi = (tr / ts if ts > 50 else BAR) if SCOPE == 'campaign' else BAR
        cs = sum(v[0] for k, v in c['weeks'].items() if k[0] == camp)
        base_w += kpi * cs; base_s += cs
    info['kpi'] = round(base_w / base_s, 3) if base_s else BAR
    for (camp, wk), (sp, rev) in sorted(c['weeks'].items(), key=lambda z: z[0][1]):
        tot = camp_weeks[camp].get(wk, (0, 0))[0]
        if tot <= 0 or sp < MIN_WEEK: continue
        sh = sp / tot
        if sh > info['peak_share']: info['peak_share'], info['peak_week'] = sh, wk
        if sh < SHARE: continue
        info['share_weeks'] += 1
        lw, lsp = launch[camp]
        prev = camp_weeks[camp].get((datetime.date.fromisoformat(lw) - datetime.timedelta(days=7)).isoformat(), (0, 0))[0]
        if prev > 0: ref, ok = prev, (wk == lw or sp > lsp)
        else: ref, ok = camp_weeks[camp].get(lw, (0, 0))[0], (wk > lw and sp > lsp)
        at_kpi = SCOPE == 'campaign' or rev / sp >= BAR
        if ok and at_kpi and ref > 0 and tot >= ref * (1 + GROWTH) and not info['bt_week']:
            info['bt_week'], info['bt_roas'] = wk, round(rev / sp, 3)
    if info['bt_week']: return 'breakthrough', info
    if info['share_weeks']: return 'spend-winner', info
    if c['roas'] >= info['kpi'] and c['purchases'] >= KPI_MIN_PUR: return 'kpi-winner', info
    return 'loser', info

def load_rows():
    rows = []
    # Make scenario "Lumeo ads SoT: biweekly Meta pull" writes raw/auto_<date>.json every two weeks,
    # always re-pulling VFO from AUTO_ANCHOR to yesterday. The newest auto file replaces older pulls from the anchor on.
    autos = sorted(glob.glob(os.path.join(HERE, 'raw', 'auto_*.json')))
    files = [f for f in sorted(glob.glob(os.path.join(HERE, 'raw', '*.json')))
             if os.path.basename(f).startswith(('vfo_q', 'lumeo_acct'))] + autos[-1:]
    # raw/vfo_daily.json (from the scorecards' daily.json, see daily_to_raw.py) has true one-day rows.
    # Where it exists it replaces the chunked VFO pulls and the auto pulls for the days it covers.
    daily_p = os.path.join(HERE, 'raw', 'vfo_daily.json')
    daily = json.load(open(daily_p)) if os.path.exists(daily_p) else []
    d0 = min((x[2][:10] for x in daily), default='9999')
    d1 = max((x[2][:10] for x in daily), default='0000')
    for x in daily:
        if 'Engagement' in x[1]: continue
        rows.append(('VFO',) + tuple(x))
    for f in files:
        b = os.path.basename(f)
        acct = 'Lumeo' if b.startswith('lumeo_acct') else 'VFO'
        for x in json.load(open(f)):
            d = x[2][:10]
            if acct == 'VFO' and d < '2026-09-01': continue   # VFO ran another product before Lumeo moved in
            if autos and b.startswith('vfo_q') and d >= AUTO_ANCHOR: continue
            if acct == 'VFO' and b.startswith('vfo_q') and d >= d0: continue
            if b.startswith('auto_') and d <= d1: continue
            if 'Engagement' in x[1]: continue
            rows.append((acct,) + tuple(x))
    return rows

def main():
    rows = load_rows()
    manual = json.load(open(os.path.join(HERE, 'tags_manual.json')))
    queue = load_queue(); cu = load_clickup()

    ads = {}
    camp_weeks = collections.defaultdict(dict)
    adsets = load_adsets()
    for acct, aid, name, d, sp, rev, pur, imp, v3, tp, *_ in rows:
        a = ads.setdefault(aid, dict(id=aid, name=name, acct=acct, spend=0, rev=0, pur=0, imp=0, v3=0, tp=0, first=d, last=d, weeks={}))
        wk = week_of(d); camp = acct + ('|' + adsets.get(aid, ('', '?'))[1] if SCOPE == 'campaign' else '')
        t = camp_weeks[camp].get(wk, (0, 0)); camp_weeks[camp][wk] = (t[0] + sp, t[1] + rev)
        w = a['weeks'].get((camp, wk), (0, 0)); a['weeks'][(camp, wk)] = (w[0] + sp, w[1] + rev)
        a['spend'] += sp; a['rev'] += rev; a['pur'] += pur; a['imp'] += imp; a['v3'] += v3; a['tp'] += tp
        a['first'] = min(a['first'], d); a['last'] = max(a['last'], d)

    concepts = {}
    for a in ads.values():
        k = concept_key(a['name'])
        aset = adsets.get(a['id'], ('', ''))[0]
        m = re.search(r'DCT#\s*(\d+)', aset)
        if m and k in ('New Ad', 'Untitled'):
            k = '#%d' % int(m.group(1))   # generic ad names: the ad set's DCT number is the concept
        k = set_concept(aset, a['name']) or k   # the ad set carries the ClickUp name (V1300_W50_...), so it wins
        c = concepts.setdefault(k, dict(key=k, spend=0, rev=0, purchases=0, imp=0, v3=0, tp=0, ads=0, names=collections.Counter(), first=a['first'], last=a['last'], accts=set(), adsets=collections.Counter(), weeks={}, landers={}))
        for wk, (sp, rev) in a['weeks'].items():
            w = c['weeks'].get(wk, (0, 0)); c['weeks'][wk] = (w[0] + sp, w[1] + rev)
        if aset: c['adsets'][aset] += a['spend']
        c['spend'] += a['spend']; c['rev'] += a['rev']; c['purchases'] += a['pur']; c['imp'] += a['imp']; c['v3'] += a['v3']; c['tp'] += a['tp']
        L = c['landers'].setdefault(page_of(a['name'], aset), [0.0, 0.0, 0, 0]); L[0] += a['spend']; L[1] += a['rev']; L[2] += a['pur']; L[3] += 1
        c['ads'] += 1; c['names'][re.sub(r'\s*-\s*Copy.*$', '', a['name'])] += a['spend']
        c['first'] = min(c['first'], a['first']); c['last'] = max(c['last'], a['last']); c['accts'].add(a['acct'])

    total = sum(c['spend'] for c in concepts.values())
    out = []
    for c in concepts.values():
        c['roas'] = c['rev'] / c['spend'] if c['spend'] else 0
        c['verdict'], c['vinfo'] = verdict(c, camp_weeks)
        mv = manual_verdict(load_picks()[2], [n for n, _ in c['names'].most_common()])
        c['verdict_auto'] = c['verdict']
        if mv: c['verdict'] = mv   # set by hand on the credit list
        hooks = [n for n, _ in c['names'].most_common(12)]
        at = {}
        for aset, _ in c['adsets'].most_common():
            at = adset_tags(aset)
            if at.get('angle') or at.get('format'): break
        t = enrich(dict(c, names=hooks, adset_tags=at), manual, queue, cu)
        out.append(dict(
            key=c['key'], spend=round(c['spend'], 2), revenue=round(c['rev'], 2), roas=round(c['roas'], 3),
            purchases=int(c['purchases']), cpa=round(c['spend'] / c['purchases'], 2) if c['purchases'] else None,
            hook_rate=round(c['v3'] / c['imp'], 4) if c['imp'] and c['v3'] else None,
            share=round(c['spend'] / total, 4) if total else 0,
            ads=c['ads'], variants=len(c['names']), names=hooks, first=c['first'], last=c['last'],
            accounts=sorted(c['accts']), verdict=c['verdict'], verdict_auto=c['verdict_auto'],
            peak_share=round(c['vinfo']['peak_share'], 4), peak_week=c['vinfo']['peak_week'], share_weeks=c['vinfo']['share_weeks'], bt_week=c['vinfo']['bt_week'], bt_roas=c['vinfo']['bt_roas'], kpi=c['vinfo']['kpi'],
            angle=t.get('angle') or 'untagged', avatar=t.get('avatar') or 'untagged', format=t.get('format') or 'untagged',
            desc=t.get('desc', ''), tag_src=t.get('src', ''), cs=t.get('cs', ''), editor=t.get('editor', ''), concept=t.get('concept', ''),
            landers=lander_split(c['landers']),
        ))
    out.sort(key=lambda z: -z['spend'])
    # same rules at the single-ad level, for the ad counts
    ad_counts = collections.Counter()
    for a in ads.values():
        a['purchases'] = a['pur']; a['roas'] = a['rev'] / a['spend'] if a['spend'] else 0
        ad_counts[verdict(a, camp_weeks)[0]] += 1
    months = collections.defaultdict(float)
    for r in rows: months[r[3][:7]] += r[4]
    res = dict(
        generated_at=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
        window=dict(first=min(r[3] for r in rows)[:10], last=max(r[3] for r in rows)[:10]),
        rules=dict(scope=SCOPE, bar=BAR, share=SHARE, growth=GROWTH, min_week=MIN_WEEK, kpi_min_purchases=KPI_MIN_PUR, min_test=MIN_TEST),
        ad_verdicts=dict(ad_counts),
        totals=dict(spend=round(total, 2), revenue=round(sum(c['rev'] for c in concepts.values()), 2), ads=len(ads), concepts=len(out)),
        months={k: round(v) for k, v in sorted(months.items())},
        concepts=out,
    )
    json.dump(res, open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'ads.json'), 'w'), separators=(',', ':'))
    print('ads', len(ads), 'concepts', len(out), 'spend', round(total))
    print('concept verdicts', dict(collections.Counter(c['verdict'] for c in out)))
    print('ad verdicts', dict(ad_counts))

if __name__ == '__main__':
    main()
