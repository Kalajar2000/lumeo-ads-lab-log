"""Build creative.json: what the tested ads show and say, joined to their verdicts.

Inputs (all in tools/ads/):
  creative_tags.json         one row per tested concept, tagged by eye from the downloaded ad
                             (frames of every video, every image). Keys: media, style, hook, pack, seen.
  creative_transcripts.json  speech-to-text of every downloaded video (faster-whisper small.en).
  ../../lab.json             verdicts, spend, ROAS (build_lab.py).
Output: creative.json (repo root).

The tags are a one-time read of the ads as of 29 Nov 2026. New concepts show up as untagged
until someone downloads and tags them.
"""
import json, os, re, sys, collections
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
WIN = {'breakthrough', 'spend-winner', 'kpi-winner'}

AI = {'ai_skeleton', 'ai_3d_cartoon', 'ai_clay', 'ai_lego', 'ai_2d_cartoon', 'ai_wood_figure', 'ai_3d_render', 'ai_game_render'}
UGC = {'ugc_male_talking', 'ugc_female', 'ugc_mixed', 'ugc_couple', 'ugc_skit'}
DOUBT = {'video_still', 'static_kitten', 'static_pet'}

STYLE_LABEL = {
    'ai_skeleton': 'AI skeleton', 'ai_3d_cartoon': 'AI 3D cartoon', 'ai_clay': 'AI clay', 'ai_lego': 'AI Lego',
    'ai_2d_cartoon': 'AI 2D cartoon', 'ai_wood_figure': 'AI wooden figure', 'ai_3d_render': 'AI 3D render', 'ai_game_render': 'AI game render',
    'ugc_male_talking': 'Man talking to camera', 'ugc_female': 'Woman on camera', 'ugc_mixed': 'Mixed creator cuts',
    'ugc_couple': 'Couple on camera', 'ugc_skit': 'Acted skit', 'podcast_male': 'Podcast, man', 'podcast_female': 'Podcast, women',
    'product_bf_sale': 'Pack shot with sale', 'product_handheld': 'Hand holding the pack', 'product_static_motion': 'Moving product static',
    'whiteboard_demo': 'Whiteboard demo', 'video_still': 'Still frame only', 'static_kitten': 'Kitten photo', 'static_pet': 'Puppy photo',
}


def style_group(s):
    if s in AI: return 'AI animation'
    if s in UGC: return 'Real person on camera'
    if s.startswith('podcast'): return 'Podcast clip'
    if s in ('product_bf_sale', 'product_handheld', 'product_static_motion', 'whiteboard_demo'): return 'Product or offer led'
    if s == 'video_still': return 'Still frame only (no video file)'
    if s in ('static_kitten', 'static_pet'): return 'Pet photo (may be a capture error)'
    if s in ('static_woman_product', 'static_women_offer'): return 'Woman holding the pack'
    if s in ('static_woman', 'static_ugc_photo', 'static_meme', 'static_illustration'): return 'Photo or illustration'
    if s in ('static_comment', 'static_reddit', 'static_text_letter', 'static_advertorial'): return 'Comment, letter or press mock'
    if s.startswith('static_before_after') or s in ('static_whiteboard', 'static_cartoon_panels', 'static_cartoon_split', 'static_stick_figure', 'static_diagram'):
        return 'Before/after drawing'
    return 'Text, offer or product card'


def hook_group(h):
    if h == 'visual_ropes': return 'Shows the 6ft ropes'
    if h.startswith('problem_'): return 'Names the problem (dribbles, snip, TRT, age)'
    if h.startswith('before_after'): return 'Before/after over days or weeks'
    if h in ('testimonial_text', 'comment_testimonial', 'partner_quote'): return 'Customer or partner quote'
    if h.startswith('offer') or h == 'price_cheap': return 'Offer or price first'
    if h.startswith('partner') or h in ('husband_quote', 'husband_secret', 'women_told_us', 'women_begging_weaker', 'women_ideal_size', 'girls_tip', 'nobody_admits'):
        return 'Her point of view'
    if h.startswith('sexual') or h == 'spill_test': return 'Sexual demo or b-roll'
    if h in ('product_demo', 'ingredient_demo', 'ingredient', 'mechanism', 'product_mechanism', 'benefits', 'volume_demo', 'foods_list', 'save_money_stack', 'girth_claim'):
        return 'Product or ingredient explainer'
    if h in ('story_confession', 'curiosity_story', 'curiosity'): return 'Confession story'
    if h == 'pattern_interrupt': return 'Pet photo'
    return 'Other'


def fisher_gt(a, n1, c, n2):
    """One-sided Fisher exact p that group 1's win rate (a of n1) is this high by chance vs group 2 (c of n2)."""
    n, k = n1 + n2, a + c
    p = lambda x: comb(n1, x) * comb(n2, k - x) / comb(n, k)
    return sum(p(x) for x in range(a, min(n1, k) + 1))


def fisher_dir(a, n1, c, n2):
    """Fisher p in the direction of the gap: high group tested as high, low group as low."""
    if a / n1 >= c / n2: return fisher_gt(a, n1, c, n2)
    return fisher_gt(c, n2, a, n1)


def first_words(tr):
    if not tr or not tr.get('segs'): return ''
    out = [s[2] for s in tr['segs'] if s[0] < 3.0] or [tr['segs'][0][2]]
    return ' '.join(out).strip()


def main():
    tags = json.load(open(os.path.join(HERE, 'creative_tags.json')))
    trs = json.load(open(os.path.join(HERE, 'creative_transcripts.json')))
    lab = json.load(open(os.path.join(ROOT, 'lab.json')))
    C = {c['key']: c for c in lab['concepts']}
    rows = []
    for k, t in tags.items():
        c = C.get(k)
        if not c: continue
        tr = trs.get(k)
        rows.append(dict(
            key=k, media=t['media'], verdict=c['verdict'], win=c['verdict'] in WIN, spend=c['spend'], revenue=c['revenue'], roas=c['roas'],
            style=t['style'], style_label=STYLE_LABEL.get(t['style'], ''), style_group=style_group(t['style']), hook=t['hook'], hook_group=hook_group(t['hook']),
            pack=t['pack'], seen=t['seen'], dur=(tr or {}).get('dur'), first=first_words(tr), said=(tr or {}).get('text', '')[:600]))

    def table(name, keyf, flt):
        g = collections.defaultdict(list)
        for r in rows:
            if flt(r): g[keyf(r)].append(r)
        allw = sum(r['win'] for r in rows if flt(r)); alln = sum(1 for r in rows if flt(r))
        out = []
        for k, v in g.items():
            n = len(v); w = sum(r['win'] for r in v); sp = sum(r['spend'] for r in v); rv = sum(r['revenue'] for r in v)
            v = sorted(v, key=lambda r: (-r['win'], -r['spend']))
            out.append(dict(label=str(k), n=n, wins=w, spend=round(sp), roas=round(rv / sp, 3) if sp else 0, keys=[r['key'] for r in v],
                            p=round(fisher_dir(w, n, allw - w, alln - n), 4) if alln > n else None))
        out.sort(key=lambda x: -x['n'])
        return dict(name=name, rows=out, n=alln, wins=allw)

    is_vid = lambda r: r['media'] == 'video'
    is_img = lambda r: r['media'] == 'image' and r['style'] not in DOUBT
    groups = [
        table('Videos by style', lambda r: r['style_group'], is_vid),
        table('Videos by opening idea', lambda r: r['hook_group'], is_vid),
        table('Images by style', lambda r: r['style_group'], is_img),
        table('Images by opening idea', lambda r: r['hook_group'], is_img),
        table('Images: pack in the picture', lambda r: 'Pack shown' if r['pack'] else 'No pack', is_img),
        table('Videos: pack in the first 3 seconds', lambda r: 'Pack shown' if r['pack'] else 'No pack', is_vid),
    ]
    vids = [r for r in rows if is_vid(r) and r['said']]
    res = dict(generated_from='tools/ads/creative_tags.json + creative_transcripts.json, ads downloaded 29 Nov 2026',
               counts=dict(tested=len(rows), videos=sum(is_vid(r) for r in rows), images=sum(r['media'] == 'image' for r in rows),
                           transcribed=sum(1 for r in rows if is_vid(r) and r['dur'] is not None), with_speech=sum(1 for r in rows if is_vid(r) and len(r['said'].split()) > 5), doubt=sum(r['style'] in DOUBT for r in rows), winners=sum(r['win'] for r in rows)),
               groups=groups, rows=sorted(rows, key=lambda r: -r['spend']))
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'creative.json')
    json.dump(res, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('wrote', path, len(rows), 'rows')


if __name__ == '__main__':
    main()
