"""Fill missing angle/avatar tags from the ad copy in ad_copy_src.json (read in Ads Manager 29 Nov).
Only fills fields that are still 'untagged' in lab.json; never overwrites a tag that came from a brief, ClickUp or a person.
Each tag gets a confidence: high = copy is unique to the ad and says one thing; medium = copy points one way but is shared or mixed;
low = the ad runs the account's shared default copy, so the creative itself may say something else."""
import json, sys
from pathlib import Path
HERE = Path(__file__).parent
# body index -> (angle, avatar, confidence, short read)
BODY = {
 0: ('volume', 'partner-pleaser', 'low', "shared default copy: '3-4 drop loads that annoy her'"),
 5: ('volume', 'partner-pleaser', 'low', "shared default copy: '3-4 drop loads that annoy her'"),
 14: ('volume', 'partner-pleaser', 'low', "shared default copy: '3-4 drop loads'"),
 53: ('volume', 'partner-pleaser', 'low', "shared default copy: '3-4 drop loads'"),
 54: ('volume', 'partner-pleaser', 'low', "shared default copy: '3-4 drop loads'"),
 26: ('benefits', 'partner-pleaser', 'low', 'shared default copy plus product benefits list'),
 1: ('age', 'faded-firehose', 'medium', "shared listicle copy: 'dribbles to 6ft ropes at 61'"),
 2: ('age', 'faded-firehose', 'medium', "shared listicle copy: 'dribbles to 6ft ropes at 61'"),
 4: ('age', 'faded-firehose', 'medium', "shared listicle copy: 'dribbles to 6ft ropes at 61'"),
 13: ('age', 'faded-firehose', 'medium', "shared listicle copy: 'dribbles to 6ft ropes at 61'"),
 42: ('age', 'faded-firehose', 'medium', "shared listicle copy: 'dribbles to 6ft ropes at 61'"),
 46: ('age', 'faded-firehose', 'medium', "shared listicle copy: 'dribbles to 6ft ropes at 61'"),
 6: ('volume', 'faded-firehose', 'low', 'mixed copy: default line plus dribbling-at-42 story'),
 8: ('volume', 'faded-firehose', 'low', 'mixed copy: default line plus dribbling-at-48 story'),
 11: ('volume', 'faded-firehose', 'low', 'mixed copy: default line plus dribbling-at-42 story'),
 29: ('volume', 'faded-firehose', 'low', 'mixed copy: default line plus dribbling-at-50 story'),
 3: ('offer', 'partner-pleaser', 'medium', "'Early Black Friday sale is live' on the default copy"),
 17: ('offer', 'faded-firehose', 'medium', "'deal of the year, 56% off'"),
 7: ('failed', 'faded-firehose', 'high', "'Fuck this product' story: bought a fake, wrote it off"),
 20: ('failed', 'faded-firehose', 'high', 'one-star review story: bought a fake on Amazon'),
 16: ('failed', 'faded-firehose', 'medium', '800 refund requests came from fakes'),
 21: ('failed', 'faded-firehose', 'medium', 'refund warning: fakes, not real customers'),
 43: ('failed', 'amplifier', 'medium', "'stop buying five products', the stack in 2 gummies"),
 10: ('girth', 'amplifier', 'high', "'28 years telling men size gains were impossible'"),
 18: ('girth', 'amplifier', 'high', "'28 years telling men size gains were impossible'"),
 51: ('girth', 'amplifier', 'medium', 'clinical doses day-by-day, blood flow and fullness'),
 23: ('medical', 'faded-firehose', 'high', 'husband on TRT tells his doctor about dribbles'),
 41: ('medical', 'faded-firehose', 'high', "'got the snip and now there's barely anything there'"),
 24: ('age', 'faded-firehose', 'high', "'after 35, seminal volume drops every single year'"),
 30: ('age', 'faded-firehose', 'high', 'pastor sex challenge, married men over 45'),
 52: ('age', 'faded-firehose', 'high', "'I came and my wife said bless you', 54"),
 32: ('age', 'faded-firehose', 'medium', 'adult film medic: the 8% still shooting in their 50s'),
 34: ('curiosity', 'faded-firehose', 'medium', 'lifestyle club story, his load leaked'),
 49: ('curiosity', 'faded-firehose', 'medium', 'electrician on a film set, dribbling for two years'),
 55: ('curiosity', 'faded-firehose', 'medium', 'house arrest pregnancy story after 3 years of small loads'),
 19: ('curiosity', 'faded-firehose', 'medium', 'Horst Schultz world record legend, then aging'),
 9: ('curiosity', 'partner-pleaser', 'medium', 'taboo story, woman narrator (nursing assistant)'),
 12: ('curiosity', 'partner-pleaser', 'medium', "taboo story, woman narrator (boyfriend's dad)"),
 31: ('curiosity', 'partner-pleaser', 'medium', 'taboo story, woman narrator (babysitter)'),
 35: ('curiosity', 'partner-pleaser', 'medium', 'taboo story, woman narrator (41 year old lover)'),
 44: ('curiosity', 'partner-pleaser', 'medium', "taboo story, woman narrator (best friend's tape)"),
 45: ('curiosity', 'partner-pleaser', 'medium', 'taboo story, woman narrator (fertility clinic)'),
 47: ('curiosity', 'partner-pleaser', 'medium', 'taboo story, woman narrator (physical therapist)'),
 15: ('curiosity', 'partner-pleaser', 'low', "'aint he cute?' kitten opener, no product claim"),
 25: ('curiosity', 'partner-pleaser', 'low', "'aint he cute' kitten opener, no product claim"),
 38: ('curiosity', 'partner-pleaser', 'low', "'Aint he cute?' kitten opener, no product claim"),
 22: ('her', 'partner-pleaser', 'medium', "'5 side effects wives of men over 40 report'"),
 33: ('her', 'partner-pleaser', 'high', "'trust me she'll notice'"),
 36: ('her', 'partner-pleaser', 'medium', "'changes their partners will actually notice'"),
 48: ('her', 'partner-pleaser', 'medium', "her reaction: 'Oh. Okay.'"),
 39: ('hard', 'partner-pleaser', 'medium', "swinger story: couldn't perform in front of another couple"),
 40: ('proof', 'partner-pleaser', 'high', "'every guy thinks his finish is fine until she reacts' plus reviews"),
 27: ('mechanism', 'amplifier', 'medium', "sexologist: 'volume is one of four markers on a semen analysis'"),
 37: ('volume', 'amplifier', 'medium', "'what the pros do to ejaculate really far'"),
 50: ('benefits', 'amplifier', 'low', '14 ingredients list, left side or right side'),
 28: ('gummy', 'the-partner', 'high', "woman voice: 'I tasted the difference, get these for your man'"),
}
# headline index -> angle that wins over the body when the headline is specific
HEAD = {7: ('girth', 'amplifier', "headline 'Every Inch Counts. Stretch Her Out Today.'"),
        23: ('medical', 'faded-firehose', "headline '6ft Ropes, Even After A Vasectomy'"),
        14: ('mechanism', 'amplifier', "headline 'Four Markers. Most Men Know None Of Them'")}
AV_FOR_ANGLE = {'girth': 'amplifier', 'offer': None, 'failed': 'faded-firehose', 'medical': 'faded-firehose', 'age': 'faded-firehose',
                'her': 'partner-pleaser', 'hard': 'partner-pleaser', 'gummy': None, 'taste': None, 'timeline': None, 'proof': None, 'curiosity': None}

def main(lab_path, out_path):
    lab = json.load(open(lab_path)); copy = json.load(open(HERE / 'ad_copy_src.json'))
    manual = json.load(open(HERE / 'tags_manual.json'))
    n = 0
    for c in lab['concepts']:
        if c['verdict'] == 'untested': continue
        need_angle, need_av = c['angle'] == 'untagged', c['avatar'] == 'untagged'
        if not (need_angle or need_av): continue
        b, h = copy['map'].get(c['key'], [-1, -1])
        if b < 0 or b not in BODY: continue
        angle, av, conf, why = BODY[b]
        if h in HEAD:
            angle, av, why = HEAD[h][0], HEAD[h][1], HEAD[h][2] + '; body: ' + why
            conf = 'high' if conf != 'low' else 'medium'
        e = dict(manual.get(c['key'], {}))
        if need_angle: e['angle'] = angle
        if need_av:
            a2 = AV_FOR_ANGLE.get(c['angle']) if not need_angle else None
            e['avatar'] = a2 or av
            if a2 and a2 != av: why += f"; avatar follows the existing '{c['angle']}' angle"
        e['conf'] = conf
        e['conf_on'] = [f for f, need in (('angle', need_angle), ('avatar', need_av)) if need]
        what = ' and '.join(x for x, f in (('angle', need_angle), ('avatar', need_av)) if f)
        e['src'] = (e.get('src', '') + '; ' if e.get('src') else '') + f'{what} from ad copy in Ads Manager, tagged by Claude 29 Nov, confidence {conf} ({why})'
        manual[c['key']] = e; n += 1
    json.dump(manual, open(out_path, 'w'), indent=1, ensure_ascii=False)
    print('tagged', n)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
