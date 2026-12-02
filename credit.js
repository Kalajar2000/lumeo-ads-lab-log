/* VFO credit list. Rows come from credit.json (rebuilt daily by tools/ads/build_credit.py).
   Credit is stored in the scorecards' picks.json, the same store the scorecard cards use, through the Make webhook
   "Lumeo: Scorecard save CS/Editor pick", which commits picks.json to Kalajar2000/lumeo-scorecards main.
   Key = "set:<ad set name>" for ads credited by ad set, else the exact ad name. Old picks saved by ad name still count. */
(async () => {
const PICK_HOOK = 'https://hook.us2.make.com/0gz3b5w3gedfdh2ubx3ijd1v16r70j2m';
const PICKS_API = 'https://api.github.com/repos/Kalajar2000/lumeo-scorecards/contents/picks.json?ref=main';
/* The save webhook only accepts these names (CS for CS, editors for editor), so the dropdowns offer only them.
   Other names (Santi, Joel as editor, ED-NA) can still show up from ClickUp or the ad set name, read only. */
const CS = [['Joel','Joel'],['Victor','Victor'],['Alex','Alex'],['Richard','Richard']];
const ED = [['Hamid','Hamid'],['Daly','Daly'],['techkidd','TechKidd'],['Eren','Eren'],['Joe','Joe']];
const KNOWN = Object.fromEntries([...CS, ...ED].map(([v]) => [v.toLowerCase(), v]));
KNOWN['dalydee'] = 'Daly'; KNOWN['none'] = 'none'; KNOWN['techkid'] = 'techkidd'; KNOWN['rich'] = 'Richard';
const label = v => v === 'none' ? 'No editor' : v === 'techkidd' ? 'TechKidd' : v;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const money = v => v >= 1000 ? '$' + (v/1000).toFixed(v >= 10000 ? 0 : 1) + 'K' : '$' + Math.round(v);
const real = v => v && !/^(other|creator|-|–)$/i.test(String(v).trim()) ? String(v).trim() : '';
const norm = v => { v = real(v); return v ? (KNOWN[v.toLowerCase()] || v) : ''; };
const fmtD = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString(undefined, {month:'short', day:'numeric', timeZone:'UTC'}) : '';
const toast = (m, ms) => { const t = $('#toast'); t.textContent = m; t.classList.toggle('bad', /^NOT saved/.test(m)); t.classList.add('on'); clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove('on'), ms || 2600); };

let C, PICKS = {};
try { C = await (await fetch('credit.json?t=' + Date.now())).json(); }
catch (e) { $('#count').textContent = 'Could not load the ad list. Refresh in a minute.'; return; }

async function loadPicks() {
  try { const r = await fetch(PICKS_API, {headers:{Accept:'application/vnd.github.raw+json'}, cache:'no-store'}); if (!r.ok) throw 0; return await r.json(); }
  catch (e) { try { return await (await fetch('/lumeo-scorecards/picks.json?t=' + Date.now())).json(); } catch (e2) { return null; } }
}
PICKS = (await loadPicks()) || {};

/* Credit shown for a row: ClickUp first, then a saved pick (its key, then an old pick by ad name), then what the ad set name says. Same order as the scorecard. */
function credit(row) {
  const k = PICKS[row.key] || {}, a = PICKS[row.ad] || {}, cu = row.cu || {}, sn = row.sn || {};
  const out = {};
  for (const [f, cf] of [['cs','cs'], ['ed','ed']]) {
    if (norm(cu[cf])) out[f] = {v: norm(cu[cf]), from: 'clickup'};
    else if (norm(k[f])) out[f] = {v: norm(k[f]), from: 'pick'};
    else if (norm(a[f])) out[f] = {v: norm(a[f]), from: 'pick'};
    else if (norm(sn[f])) out[f] = {v: norm(sn[f]), from: 'set'};
    else out[f] = {v: '', from: ''};
  }
  return out;
}

/* ---------- filters, sort, render ---------- */
let sortK = 'spend', asc = false, limit = 150;
const ROWS = C.rows;
function filtered() {
  const q = $('#q').value.trim().toLowerCase(), on = $('#fOn').value, cr = $('#fCred').value, ver = $('#fVer').value, min = +$('#fMin').value;
  return ROWS.filter(r => {
    if (r.spend < min) return false;
    if (on === 'on' && !r.on) return false;
    if (on === 'off' && r.on) return false;
    if (ver && r.verdict !== ver) return false;
    const c = credit(r);
    if (cr === 'missing' && c.cs.v && c.ed.v) return false;
    if (cr === 'done' && !(c.cs.v && c.ed.v)) return false;
    if (q && !(r.ad + ' ' + r.set + ' ' + c.cs.v + ' ' + c.ed.v).toLowerCase().includes(q)) return false;
    return true;
  });
}
const VORDER = {'Breakthrough':0, 'Spend Winner':1, 'KPI Winner':2, 'Loser':3, 'Too early':4};
function sortVal(r) {
  if (sortK === 'cs' || sortK === 'ed') return (credit(r)[sortK].v || '￿').toLowerCase();
  if (sortK === 'verdict') return VORDER[r.verdict] ?? 9;
  if (sortK === 'on') return r.on ? 0 : 1;
  if (sortK === 'ad') return r.ad.toLowerCase();
  if (sortK === 'since') return r.since || '';
  return r[sortK] ?? 0;
}
function sorted(list) {
  return list.slice().sort((a, b) => { const x = sortVal(a), y = sortVal(b); const c = x < y ? -1 : x > y ? 1 : b.spend - a.spend; return asc ? c : -c; });
}
function picker(row, f, c) {
  const cur = c[f];
  if (cur.from === 'clickup') {
    const url = row.cu && row.cu.url;
    return `<span class="cu">${esc(label(cur.v))} <a href="${esc(url)}" target="_blank" rel="noopener" title="Credit comes from the ClickUp task. Change it there.">ClickUp</a></span>`;
  }
  const list = f === 'cs' ? [CS] : [ED], labels = f === 'cs' ? ['Creative strategists'] : ['Editors'];
  const known = [...CS, ...ED].some(([v]) => v === cur.v) || cur.v === 'none';
  let h = `<select data-key="${esc(row.key)}" data-f="${f}" aria-label="${f === 'cs' ? 'CS' : 'Editor'} for ${esc(row.ad)}" class="${cur.v ? '' : 'empty'}" title="${cur.from === 'set' ? 'From the ad set name. Pick to change it.' : ''}">`;
  h += `<option value="">Pick…</option>`;
  list.forEach((grp, i) => { h += `<optgroup label="${labels[i]}">` + grp.map(([v, l]) => `<option value="${esc(v)}"${v === cur.v ? ' selected' : ''}>${esc(l)}</option>`).join('') + `</optgroup>`; });
  if (cur.v && !known) h += `<option value="${esc(cur.v)}" selected disabled>${esc(label(cur.v))}</option>`;
  if (cur.v === 'none') h += `<option value="none" selected disabled>No editor</option>`;
  h += `</select>`;
  if (cur.from === 'set') h += `<div class="from">from ad set name</div>`;
  return h;
}
function rowHtml(r) {
  const c = credit(r);
  const roasCls = r.roas >= 1.1 ? 'roas-good' : r.roas >= 0.9 ? 'roas-mid' : 'roas-low';
  const scope = r.key.startsWith('set:') ? (r.n > 1 ? ` <em>· credit for all ${r.n} ads in this set</em>` : '') : (r.mixed ? ' <em>· mixed set, credited per ad</em>' : '');
  const set = r.set ? esc(r.set) : 'ad set not pulled yet';
  return `<tr data-key="${esc(r.key)}">
    <td><div class="adcell">${r.thumb ? `<img src="${esc(r.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'ph'}))">` : '<div class="ph"></div>'}
      <div><div class="adname">${esc(r.ad)}</div><div class="setname">${set}${scope}</div></div></div></td>
    <td class="r">${money(r.spend)}</td>
    <td class="r ${r.spend ? roasCls : ''}">${r.spend ? r.roas.toFixed(2) : '–'}</td>
    <td>${r.since && r.since < C.since ? 'before ' + fmtD(C.since) : fmtD(r.since)}</td>
    <td>${r.on == null ? '<span class="off">?</span>' : r.on ? '<span class="on">On</span>' : '<span class="off">Off</span>'}</td>
    <td>${picker(r, 'cs', c)}</td>
    <td>${picker(r, 'ed', c)}</td>
    <td><span class="v v-${r.verdict.replace(/\s/g, '')}" title="${r.peak ? 'Peak share of VFO weekly spend ' + Math.round(r.peak * 100) + '%' : ''}">${esc(r.verdict)}</span></td>
  </tr>`;
}
function renderKpis() {
  const tested = ROWS.filter(r => r.spend >= 100), done = tested.filter(r => { const c = credit(r); return c.cs.v && c.ed.v; });
  const live = ROWS.filter(r => r.on), liveDone = live.filter(r => { const c = credit(r); return c.cs.v && c.ed.v; });
  const pct = tested.length ? Math.round(100 * done.length / tested.length) : 0;
  $('#kpis').innerHTML = `
    <div class="kpi"><b>${ROWS.length.toLocaleString()}</b><span>VFO ads with spend since ${fmtD(C.since)}</span></div>
    <div class="kpi"><b>${live.length.toLocaleString()}</b><span>on right now · ${liveDone.length} fully credited</span></div>
    <div class="kpi"><b>${done.length} / ${tested.length}</b><span>ads with $100+ fully credited</span><div class="bar"><i style="width:${pct}%"></i></div></div>
    <div class="kpi"><b>${money(C.account_spend)}</b><span>VFO spend, data through ${fmtD(C.through)}</span></div>`;
}
function render() {
  const list = sorted(filtered());
  $('#t tbody').innerHTML = list.slice(0, limit).map(rowHtml).join('') || `<tr><td colspan="8" class="off">No ads match.</td></tr>`;
  $('#count').textContent = `${list.length.toLocaleString()} ads match · showing ${Math.min(limit, list.length).toLocaleString()}`;
  $('#more').hidden = list.length <= limit;
  document.querySelectorAll('th').forEach(th => { th.classList.toggle('sorted', th.dataset.k === sortK); th.classList.toggle('asc', th.dataset.k === sortK && asc); });
  renderKpis();
}
['#q', '#fOn', '#fCred', '#fVer', '#fMin'].forEach(s => $(s).addEventListener('input', () => { limit = 150; render(); }));
document.querySelectorAll('th').forEach(th => th.addEventListener('click', () => {
  const k = th.dataset.k; if (sortK === k) asc = !asc; else { sortK = k; asc = ['ad', 'cs', 'ed', 'verdict', 'on'].includes(k); } render();
}));
$('#more').addEventListener('click', () => { limit += 300; render(); });

/* ---------- saving ---------- */
let queue = Promise.resolve();
const RECENT = {};   // key -> {time, pick}: my own saves, kept over the 2-minute refresh until GitHub catches up
function save(key, f, value) {
  const prev = Object.assign({}, PICKS[key] || {});
  const row = ROWS.find(r => r.key === key);
  const c = row ? credit(row) : {cs:{v:''}, ed:{v:''}};
  // keep the other field: from this key's pick, or an old pick by ad name
  const cur = {cs: ['pick', 'set'].includes(c.cs.from) ? c.cs.v : '', ed: ['pick', 'set'].includes(c.ed.from) ? c.ed.v : ''};
  cur[f] = value;
  PICKS[key] = {}; if (cur.cs) PICKS[key].cs = cur.cs; if (cur.ed) PICKS[key].ed = cur.ed;
  RECENT[key] = {time: Date.now(), pick: PICKS[key]};
  render();
  const label = key.replace(/^set:/, '');
  toast(`Saving ${label}…`);
  // only names the webhook accepts go out; a name it would refuse (from the ad set name) is left off, and still shows from the ad set
  const ok = (f2, v) => (f2 === 'cs' ? CS : ED).some(([x]) => x === v);
  const send = {cs: ok('cs', cur.cs) ? cur.cs : '', ed: ok('ed', cur.ed) ? cur.ed : ''};
  queue = queue.then(async () => {
    const res = await sendPick(key, send);
    if (res === true) { toast(`Saved for everyone: ${label} · CS ${send.cs || '–'} · Editor ${label2(send.ed)}`); return; }
    PICKS[key] = prev; delete RECENT[key]; render();
    toast(`NOT saved: ${label}. ${res}`, 9000);
  });
}
const label2 = v => v ? label(v) : '–';
const sleep = ms => new Promise(r => setTimeout(r, ms));
/* Send one pick. The webhook answers {ok, error, picks}. Retries (up to 5 tries, backing off) when the call fails, times out
   or two saves hit GitHub at the same moment; checks the returned picks.json really holds the new value. A refused name is not retried. */
async function sendPick(key, send) {
  let last = 'Check your connection and try again.';
  for (let i = 0; i < 5; i++) {
    if (i) await sleep(1200 * 2 ** (i - 1) + Math.random() * 800);
    try {
      const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), 25000);
      const r = await fetch(PICK_HOOK + '?' + new URLSearchParams({ad: key, cs: send.cs, ed: send.ed}), {signal: ctl.signal, cache: 'no-store'});
      clearTimeout(tm);
      const j = await r.json().catch(() => null);
      if (j && j.ok === false && /^bad /.test(j.error || '')) return 'That name is not on the team list.';
      if (r.ok && j && j.ok) {
        const got = (j.picks || {})[key] || {};
        if ((got.cs || '') === send.cs && (got.ed || '') === send.ed) { if (j.picks) mergeFromServer(j.picks); return true; }
        if (!j.picks) return true;
        last = 'The save did not stick.';
      } else last = (j && j.error) ? 'Error: ' + j.error : 'The save service did not answer (' + r.status + ').';
    } catch (e) { last = 'The save service did not answer.'; }
  }
  return last + ' Try again in a minute.';
}
/* The webhook returns the whole picks.json after a save: use it to pick up everyone else's latest changes too. */
function mergeFromServer(p) {
  for (const [k, x] of Object.entries(RECENT)) { if (Date.now() - x.time < 300000 && !(k in p)) p[k] = x.pick; }
  PICKS = p; render();
}
$('#t tbody').addEventListener('change', e => {
  const el = e.target;
  if (el.matches('select[data-key]')) {
    save(el.dataset.key, el.dataset.f, el.value);
  }
});

/* Pick up other people's changes every 2 minutes while the tab is open. */
setInterval(async () => {
  if (document.hidden || document.activeElement && document.activeElement.matches('td select, td input')) return;
  const p = await loadPicks(); if (!p) return;
  for (const [k, x] of Object.entries(RECENT)) { if (Date.now() - x.time < 300000) p[k] = x.pick; else delete RECENT[k]; }
  PICKS = p; render();
}, 120000);

render();
})();
