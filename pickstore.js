/* Shared credit store for the VFO credit list (lumeo-ads-lab-log credit.html) and the scorecards (lumeo-scorecards app.js).
   Same file in both repos: keep them identical.

   Store = lumeo-scorecards picks.json, written by the Make webhook "Lumeo: Scorecard save CS/Editor pick", which commits it.
   That webhook only accepts team names in its cs / ed fields (CS: Joel Victor Alex Richard; editor: Hamid Daly techkidd
   Eren Joe), but it takes any text in the key. So anything else is written into the key and saves just the same:

     "<key>": {cs, ed}                     a normal pick (key = "set:<ad set name>" or the ad name)
     "~cs~<key>~<any name>": {cs:"Joel"}   CS for that key, any text (beats the normal pick)
     "~ed~<key>~<any name>": {cs:"Joel"}   editor for that key, any text; "none" = no editor
     "~v~<ad name>~<verdict>": {cs:"Joel"} verdict set by hand for that ad (beats the computed one everywhere)

   The {cs:"Joel"} on those keys is only a placeholder (the webhook needs one accepted name to write a key). Nothing reads it.

   A save of both fields empty deletes a key, which is how an old value is cleared. */
(function (g) {
  const HOOK = 'https://hook.us2.make.com/0gz3b5w3gedfdh2ubx3ijd1v16r70j2m';
  const NATIVE = {cs: ['Joel', 'Victor', 'Alex', 'Richard'], ed: ['Hamid', 'Daly', 'techkidd', 'Eren', 'Joe']};
  const MARK = 'Joel';   // placeholder value for the ~ keys, see above
  const VERDICTS = ['Breakthrough', 'Spend Winner', 'KPI Winner', 'Loser', 'Too early'];
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const clean = v => String(v ?? '').replace(/~/g, '-').replace(/\s+/g, ' ').trim();

  function parse(picks) {
    const o = {cs: {}, ed: {}, v: {}, keys: {cs: {}, ed: {}, v: {}}};
    for (const k of Object.keys(picks || {})) {
      const m = /^~(cs|ed|v)~(.*)~([^~]*)$/.exec(k);
      if (!m) continue;
      const [, f, key, val] = m;
      o[f][key] = val;   // later keys win if two ever exist
      (o.keys[f][key] = o.keys[f][key] || []).push(k);
    }
    return o;
  }
  let _p = null, _o = null;
  const ov = picks => (picks === _p && _o) ? _o : (_o = parse(_p = picks));

  /* Value for one field of a credit key. adName = the ad's own name, for old picks saved by ad name. '' when nobody said. */
  function get(picks, key, f, adName) {
    const o = ov(picks), n = (picks || {})[key] || {}, a = adName && adName !== key ? (picks || {})[adName] || {} : {};
    if (o[f][key]) return o[f][key];
    if (n[f]) return n[f];
    if (adName && o[f][adName]) return o[f][adName];
    return a[f] || '';
  }
  const verdict = (picks, ad) => ov(picks).v[ad] || '';

  /* One webhook call with retries (two saves at once can collide on GitHub). Checks the returned picks.json. */
  async function call(ad, cs, ed) {
    let last = 'The save service did not answer.';
    for (let i = 0; i < 5; i++) {
      if (i) await sleep(1200 * 2 ** (i - 1) + Math.random() * 800);
      try {
        const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), 25000);
        const r = await fetch(HOOK + '?' + new URLSearchParams({ad, cs, ed}), {signal: ctl.signal, cache: 'no-store'});
        clearTimeout(tm);
        const j = await r.json().catch(() => null);
        if (j && j.ok === false && /^bad /.test(j.error || '')) return {ok: false, error: 'The save service refused it (' + j.error + ').'};
        if (r.ok && j && j.ok) {
          if (!j.picks) return {ok: true, picks: null};
          const got = j.picks[ad];
          const fine = (!cs && !ed) ? !got : got && (got.cs || '') === cs && (got.ed || '') === ed;
          if (fine) return {ok: true, picks: j.picks};
          last = 'The save did not stick.';
        } else last = j && j.error ? 'Error: ' + j.error : 'The save service did not answer (' + r.status + ').';
      } catch (e) { /* timeout or network: retry */ }
    }
    return {ok: false, error: last};
  }
  async function run(steps) {
    let picks = null;
    for (let i = 0; i < steps.length; i++) {
      // GitHub needs a moment after a commit before the next one reads the new file version; back-to-back saves
      // otherwise collide in Make (409 "does not match"). Make retries are not possible from here, so space them out.
      if (i) await sleep(2500);
      const [ad, cs, ed] = steps[i];
      const r = await call(ad, cs, ed);
      if (!r.ok) return {ok: false, error: r.error, picks};
      if (r.picks) picks = r.picks;
    }
    return {ok: true, picks};
  }

  /* Save one field (cs or ed) for a credit key. value: a team name, any typed name, "none" (no editor) or '' (clear). */
  function setField(picks, key, f, value) {
    value = clean(value);
    const other = f === 'cs' ? 'ed' : 'cs', n = (picks || {})[key] || {}, o = ov(picks);
    const keep = v => NATIVE[other].includes(v) ? v : '';
    const pair = (fv) => f === 'cs' ? [key, fv, keep(n.ed || '')] : [key, keep(n.cs || ''), fv];
    const steps = [];
    if (value && NATIVE[f].includes(value)) steps.push(pair(value));
    else {
      if (value) steps.push([`~${f}~${key}~${value}`, MARK, '']);
      if (n[f]) steps.push(pair(''));
    }
    for (const k of o.keys[f][key] || []) if (k !== `~${f}~${key}~${value}`) steps.push([k, '', '']);
    if (!steps.length) return Promise.resolve({ok: true, picks: null});
    return run(steps);
  }
  /* Save the verdict for an ad by hand. '' = back to the computed verdict. */
  function setVerdict(picks, ad, value) {
    value = VERDICTS.includes(value) ? value : '';
    const steps = [];
    if (value) steps.push([`~v~${ad}~${value}`, MARK, '']);
    for (const k of ov(picks).keys.v[ad] || []) if (k !== `~v~${ad}~${value}`) steps.push([k, '', '']);
    if (!steps.length) return Promise.resolve({ok: true, picks: null});
    return run(steps);
  }
  /* Apply a save to a local copy right away, so the page shows it before the server answers. */
  function local(picks, kind, key, f, value) {
    const p = Object.assign({}, picks);
    if (kind === 'v') {
      for (const k of ov(picks).keys.v[key] || []) delete p[k];
      if (value) p[`~v~${key}~${value}`] = {cs: MARK};
      return p;
    }
    value = clean(value);
    for (const k of ov(picks).keys[f][key] || []) delete p[k];
    const n = Object.assign({}, p[key] || {});
    if (value && NATIVE[f].includes(value)) n[f] = value;
    else { delete n[f]; if (value) p[`~${f}~${key}~${value}`] = {cs: MARK}; }
    if (n.cs || n.ed) p[key] = n; else delete p[key];
    return p;
  }

  g.PickStore = {NATIVE, VERDICTS, parse, get, verdict, setField, setVerdict, local};
})(window);
