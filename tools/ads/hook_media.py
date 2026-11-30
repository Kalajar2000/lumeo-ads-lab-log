"""Opening frame and opening words for every hook, so the lab page can show each hook as a picture and in words.

For each ad (one ad name = one hook: H1, H2, V1...) in a tested concept it keeps:
  thumb  thumbs/<ad id>.jpg, a 240px frame at 1 second (videos) or the image itself (statics)
  said   the words spoken in the first 3 seconds (faster-whisper small.en on the first 8 seconds)
  text   the words written on the opening frame (rapidocr)

Cache: tools/ads/hook_media.json, keyed by Meta ad id. Ads already in the cache are skipped, so each daily run
only works on new hooks. Media comes from the scorecards' media.json (video_src / thumb_src, refreshed daily).
Output: hooks.json (repo root): per ad name (frame + words) and per concept (top hook, picture note, headline, primary text), read by lab.js.

Usage: hook_media.py [max_new_ads]   (default 120 per run)
"""
import json, os, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
CACHE = os.path.join(HERE, 'hook_media.json')
THUMBS = os.path.join(ROOT, 'thumbs')
MIN_HOOK_SPEND = 50
MAX_TRIES = 3

_whisper = _ocr = None


def whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel('small.en', device='cpu', compute_type='int8')
    return _whisper


def ocr_engine():
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    return _ocr


def read_text(img_path):
    """Words written on the frame, top to bottom, confident boxes only."""
    try:
        res, _ = ocr_engine()(img_path)
    except Exception:
        return ''
    boxes, seen = [], set()
    for b in res or []:
        t = b[1].strip()
        flat = ''.join(ch for ch in t.lower() if ch.isalnum())
        if float(b[2]) < 0.8 or len(flat) < 3 or flat in seen: continue
        if flat in ('lumeo', 'volume', 'eros') or any(p in flat for p in PACK): continue  # printed on the gummy pack, not the hook
        seen.add(flat)
        boxes.append((b[0][0][1], b[0][0][0], t))
    boxes.sort(key=lambda x: (round(x[0] / 25), x[1]))
    return ' '.join(t for _, _, t in boxes)[:220].strip()


# Words printed on the Lumeo Eros pack. A box that holds one of them is the pack, not the hook text.
PACK = ('erosgumm', 'gummies', '5in1', 'bedroom', 'performance', 'hardness', 'stamina', 'arousal', '30day', 'daysupply',
        'servings', 'perday', '160gumm', 'taste')


def first_words(segs):
    if not segs: return ''
    out = [s[2] for s in segs if s[0] < 3.0] or [segs[0][2]]
    return ' '.join(out).strip()[:220]


def ff(*args):
    return subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], capture_output=True, timeout=180).returncode == 0


def make_thumb(src, out, video):
    """240px wide jpg: frame at 1s for video (0s if shorter), the image itself for statics."""
    vf = 'scale=240:-2'
    if video:
        return ff('-ss', '1', '-i', src, '-frames:v', '1', '-vf', vf, '-q:v', '5', out) or \
               ff('-i', src, '-frames:v', '1', '-vf', vf, '-q:v', '5', out)
    return ff('-i', src, '-frames:v', '1', '-vf', vf, '-q:v', '5', out)


def transcribe(src):
    """Speech in the first 8 seconds of a video (local path or URL)."""
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, 'a.wav')
        if not ff('-t', '8', '-i', src, '-vn', '-ac', '1', '-ar', '16000', wav) or not os.path.exists(wav):
            return None
        # Pass samples, not the file: newer PyAV breaks faster-whisper's own file decoder.
        import wave, numpy as np
        with wave.open(wav) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
        if not len(audio):
            return []
        segs, _ = whisper().transcribe(audio, language='en', vad_filter=True)
        return [[round(s.start, 2), round(s.end, 2), s.text.strip()] for s in segs]


def fetch(url, path):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=60) as r, open(path, 'wb') as f:
        f.write(r.read())


def process(ad_id, m, entry):
    """Fill entry from the ad's media URLs. Returns True when a thumbnail was made."""
    os.makedirs(THUMBS, exist_ok=True)
    out = os.path.join(THUMBS, ad_id + '.jpg')
    with tempfile.TemporaryDirectory() as td:
        if m.get('video_src'):
            src = m['video_src']
            # ffmpeg reads the URL directly; only the start of the file is needed.
            frame = os.path.join(td, 'f.jpg')
            if not ff('-ss', '1', '-i', src, '-frames:v', '1', '-q:v', '3', frame):
                ff('-i', src, '-frames:v', '1', '-q:v', '3', frame)
            if not os.path.exists(frame):
                return False
            make_thumb(frame, out, False)
            segs = transcribe(src)
            entry.update(kind='video', said=first_words(segs or []), text=read_text(frame), segs=(segs or [])[:6])
        elif m.get('thumb_src'):
            img = os.path.join(td, 'i')
            fetch(m['thumb_src'], img)
            if not make_thumb(img, out, False):
                return False
            entry.update(kind='video' if m.get('video_id') else 'image', said='', text=read_text(img))
        else:
            return False
    entry['thumb'] = 'thumbs/' + ad_id + '.jpg'
    return True


def targets(lab, media):
    """Ad ids for every hook with $50+ in a tested concept, plus each concept's top ads."""
    want = {}
    for c in lab['concepts']:
        if c['spend'] < lab.get('rules', {}).get('min_test', 100): continue
        names = [h['name'] for h in (c.get('hooks') or []) if h['spend'] >= MIN_HOOK_SPEND] + list(c.get('top_ads') or [])
        for n in names:
            aid = (media.get(n) or {}).get('id')
            if aid: want.setdefault(aid, (c['key'], n))
    return want


def write_out(cache, media, lab):
    """hooks.json: {ads: name -> {k, t, s, o, v}, concepts: key -> {top, seen, head, body}}."""
    by_id = {aid: e for aid, e in cache.items() if e.get('thumb') or e.get('said') or e.get('text')}
    ads = {}
    for name, m in media.items():
        e = by_id.get((m or {}).get('id'))
        if not e: continue
        ads[name] = {k2: v for k2, v in (('k', e.get('key')), ('t', e.get('thumb')), ('s', e.get('said')), ('o', e.get('text')), ('v', 1 if e.get('kind') == 'video' else 0)) if v not in (None, '')}
    # Concept level: the top-spend hook we have media for, plus what the picture shows (29 Nov read by eye)
    # and the headline and primary text the concept ran (read in Ads Manager 29 Nov). Statics carry their words there.
    tags = _load(os.path.join(HERE, 'creative_tags.json'))
    copy = _load(os.path.join(HERE, 'ad_copy_src.json'))
    cmap, heads, bodies = copy.get('map', {}), copy.get('heads', []), copy.get('bodies', [])
    concepts = {}
    for c in lab['concepts']:
        hs = sorted(c.get('hooks') or [], key=lambda h: -h['spend'])
        top = next((h['name'] for h in hs if h['name'] in ads and ads[h['name']].get('t')), None)
        if not top:
            top = next((n for n in (c.get('top_ads') or []) if n in ads), None)
        bi, hi = (cmap.get(c['key']) or [-1, -1])[:2]
        row = {'top': top, 'seen': (tags.get(c['key']) or {}).get('seen', ''),
               'head': heads[hi] if 0 <= hi < len(heads) else '', 'body': (bodies[bi] if 0 <= bi < len(bodies) else '').split(' || ')[0][:200]}
        row = {k2: v for k2, v in row.items() if v}
        if row: concepts[c['key']] = row
    json.dump({'ads': ads, 'concepts': concepts}, open(os.path.join(ROOT, 'hooks.json'), 'w'), separators=(',', ':'), ensure_ascii=False, sort_keys=True)
    return len(ads)


def _load(p):
    return json.load(open(p)) if os.path.exists(p) else {}


def main():
    cap = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    media = json.load(open(os.path.join(HERE, 'raw', 'media.json')))
    lab = json.load(open(os.path.join(ROOT, 'lab.json')))
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = [(aid, kn) for aid, kn in targets(lab, media).items()
            if not cache.get(aid, {}).get('thumb') and cache.get(aid, {}).get('tries', 0) < MAX_TRIES]
    done, t0 = 0, time.time()
    for aid, (key, name) in todo[:cap]:
        if time.time() - t0 > 25 * 60: break  # keep the daily run short; the rest waits for tomorrow
        e = cache.setdefault(aid, {})
        e.update(key=key, name=name)
        try:
            ok = process(aid, media.get(name) or {}, e)
        except Exception as ex:
            ok = False
            e['err'] = str(ex)[:120]
        if ok:
            e.pop('err', None); e.pop('tries', None); done += 1
        else:
            e['tries'] = e.get('tries', 0) + 1
        e['at'] = time.strftime('%Y-%m-%d')
    json.dump(cache, open(CACHE, 'w'), indent=0, ensure_ascii=False, sort_keys=True)
    n = write_out(cache, media, lab)
    print(f'hook media: {done} new of {len(todo)} waiting, {len(cache)} cached, hooks.json has {n} ad names')


if __name__ == '__main__':
    main()
