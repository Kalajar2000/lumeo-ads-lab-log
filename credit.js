/* VFO credit list. Rows come from credit.json (rebuilt daily by tools/ads/build_credit.py).
   Credit is stored in the scorecards' picks.json, the same store the scorecard cards use, through the Make webhook
   "Lumeo: Scorecard save CS/Editor pick", which commits picks.json to Kalajar2000/lumeo-scorecards main.
   Key = "set:<ad set name>" for ads credited by ad set, else the exact ad name. Old picks saved by ad name still count. */
(async () => {
const PICK_HOOK = 'https://hook.us2.make.com/0gz3b5w3gedfdh2ubx3ijd1v16r70j2m';
const PICKS_API = 'https://api.github.com/repos/Kalajar2000/lumeo-scorecards/contents/picks.json?ref=main';
/* Team names in the dropdowns. Any other name can be typed with "Other (type a name)"; pickstore.js saves it too. */
const CS = [['Joel','Joel'],['Victor','Victor'],['Alex','Alex'],['Richard','Richard']];
const ED = [['Hamid','Hamid'],['Daly','Daly'],['techkidd','TechKidd'],['Eren','Eren'],['Joe','Joe']];
const KNOWN = Object.fromEntries([...CS, ...ED].map(([v]) => [v.toLowerCase(), v]));
KNOWN['dalydee'] = 'Daly'; KNOWN['none'] = 'none'; KNOWN['techkid'] = 'techkidd'; KNOWN['rich'] = 'Richard';
const label = v => v === 'none' ? 'No editor' : v === 'techkidd' ? 'TechKidd' : v;
const PS = window.PickStore;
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
// Angle per concept from the lab (lab.json, rebuilt by the same daily workflow). Girth added 15 Dec.
const ANGLE = {}, ALABEL = {volume: 'Volume', her: 'Her reaction', age: 'Age / decline', hard: 'Harder / stamina', medical: 'Medical', failed: 'Failed solutions', mechanism: 'Mechanism', timeline: 'Timeline', offer: 'Offer', gummy: 'Gummy', proof: 'Proof', curiosity: 'Curiosity', taste: 'Taste', girth: 'Girth', benefits: 'Benefits'};
try { const L = await (await fetch('lab.json?t=' + Date.now())).json(); for (const c of L.concepts || []) if (c.angle && c.angle !== 'untagged') ANGLE[c.key] = c.angle; } catch (e) {}
const angleOf = r => (r.concept && ANGLE[r.concept]) || '';

async function loadPicks() {
  try { const r = await fetch(PICKS_API, {headers:{Accept:'application/vnd.github.raw+json'}, cache:'no-store'}); if (!r.ok) throw 0; return await r.json(); }
  catch (e) { try { return await (await fetch('/lumeo-scorecards/picks.json?t=' + Date.now())).json(); } catch (e2) { return null; } }
}
PICKS = (await loadPicks()) || {};
let SERVER = PICKS;   // picks.json as the server last returned it; saves are worked out from this, not from the optimistic copy

/* Credit shown for a row: ClickUp first, then a saved pick (its key, then an old pick by ad name), then what the ad set name says,
   then the growth guide sheet (Ad Roadmap column F, "Joel + Daly"). Same order as the scorecard. */
function credit(row) {
  if (row.creator) return {cs: {v: 'Creator ad', from: 'creator'}, ed: {v: 'Creator ad', from: 'creator'}};   // nobody gets these (Santi, 22 Dec)
  const cu = row.cu || {}, sn = row.sn || {}, gg = row.gg || {};
  const out = {};
  for (const f of ['cs', 'ed']) {
    const pk = norm(PS.get(PICKS, row.key, f, row.ad));
    if (norm(cu[f])) out[f] = {v: norm(cu[f]), from: 'clickup'};
    else if (pk) out[f] = {v: pk, from: 'pick'};
    else if (norm(sn[f])) out[f] = {v: norm(sn[f]), from: 'set'};
    else if (norm(gg[f])) out[f] = {v: norm(gg[f]), from: 'guide'};
    else if (f === 'ed' && norm(row.cp)) out[f] = {v: norm(row.cp), from: 'copy'};   // picked by hand on another ad of the same brief
    else out[f] = {v: '', from: ''};
  }
  // Statics (Santi, 15 Dec): the CS who briefed it also made it, so an empty or "no editor" credit takes the CS.
  if (row.static && out.cs.v) out.ed = {v: out.cs.v, from: 'static'};   // always, even over an editor pick
  return out;
}
/* Verdict shown: one set by hand on this page wins over the computed one. */
const verdictOf = r => PS.verdict(PICKS, r.ad) || r.verdict;

/* ---------- filters, sort, render ---------- */
let sortK = 'spend', asc = false, limit = 150;
const SEL = new Set();   // selected ad names, for bulk credit
let CUR = [];            // the current filtered + sorted list
const ROWS = C.rows;
/* "Ads making 90% of spend": the biggest ads by lifetime VFO spend until they add up to 90% (or 80%) of all VFO spend.
   Link with ?top=90&cred=missing (or ?min=1000&cred=missing) to send the team only the ads that still need a name. */
const TOP = {};
{ const byS = ROWS.slice().sort((a, b) => b.spend - a.spend), tot = byS.reduce((t, r) => t + r.spend, 0);
  for (const pct of [80, 90]) { let s = 0; TOP[pct] = new Set(); for (const r of byS) { if (s >= tot * pct / 100) break; s += r.spend; TOP[pct].add(r.ad); } } }
{ const u = new URLSearchParams(location.search);
  if (TOP[u.get('top')]) $('#fTop').value = u.get('top');
  if (['missing', 'done'].includes(u.get('cred'))) $('#fCred').value = u.get('cred');
  if (['100', '1000', '5000', '10000'].includes(u.get('min'))) $('#fMin').value = u.get('min'); }
/* Landing page per ad (6 Dec): the ad set name ends in the page code (PDP, SL, LP...), see tools/ads/build.py page_of.
   PAGES[concept][page] = spend + revenue, so one creative run to 2 pages shows how each page did. */
const pageOf = r => r.lander || '';
const pageName = p => p ? p : 'No code';
const PAGES = {};
for (const r of ROWS) {
  if (!r.concept) continue;
  const c = PAGES[r.concept] || (PAGES[r.concept] = {}), k = pageOf(r);
  const x = c[k] || (c[k] = {s: 0, r: 0});
  x.s += r.spend || 0; x.r += r.rev || 0;
}
const splitOf = r => { const c = r.concept && PAGES[r.concept]; if (!c) return null; const e = Object.entries(c).filter(([, v]) => v.s > 0); return e.length > 1 ? e.sort((a, b) => b[1].s - a[1].s) : null; };
(() => {
  const seen = {}; ROWS.forEach(r => { const p = pageOf(r); if (p) seen[p] = (seen[p] || 0) + 1; });
  const opts = Object.keys(seen).sort((a, b) => seen[b] - seen[a]);
  $('#fPage').innerHTML = '<option value="">All</option><option value="__split">Same creative on 2+ pages</option>' +
    opts.map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join('') + '<option value="__none">No page code</option>';
  const an = {}; ROWS.forEach(r => { const a = angleOf(r); if (a) an[a] = (an[a] || 0) + (r.spend || 0); });
  $('#fAng').innerHTML = '<option value="">All</option>' + Object.keys(an).sort((a, b) => (b === 'girth') - (a === 'girth') || an[b] - an[a]).map(a => `<option value="${esc(a)}">${esc(ALABEL[a] || a)}</option>`).join('') + '<option value="__none">No angle tag</option>';
})();
function filtered() {
  const q = $('#q').value.trim().toLowerCase(), ang = $('#fAng').value, pg = $('#fPage').value, on = $('#fOn').value, cr = $('#fCred').value, ver = $('#fVer').value, min = +$('#fMin').value, top = $('#fTop').value;
  return ROWS.filter(r => {
    if (r.spend < min) return false;
    if (top && !TOP[top].has(r.ad)) return false;
    if (on === 'on' && !r.on) return false;
    if (on === 'off' && r.on) return false;
    if (ver && verdictOf(r) !== ver) return false;
    if (ang === '__none' && angleOf(r)) return false;
    if (ang && ang !== '__none' && angleOf(r) !== ang) return false;
    if (pg === '__split' && !splitOf(r)) return false;
    if (pg === '__none' && pageOf(r)) return false;
    if (pg && pg[0] !== '_' && pageOf(r) !== pg) return false;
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
  if (sortK === 'verdict') return VORDER[verdictOf(r)] ?? 9;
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
  if (cur.from === 'creator') return `<span class="cu" title="Creator ads are not credited to anyone on the team.">Creator ad</span>`;
  if (cur.from === 'clickup') {
    const url = row.cu && row.cu.url;
    return `<span class="cu">${esc(label(cur.v))} <a href="${esc(url)}" target="_blank" rel="noopener" title="Credit comes from the ClickUp task. Change it there.">ClickUp</a></span>`;
  }
  const team = f === 'cs' ? CS : ED;
  const known = team.some(([v]) => v === cur.v) || (f === 'ed' && cur.v === 'none');
  let h = `<select data-key="${esc(row.key)}" data-f="${f}" aria-label="${f === 'cs' ? 'CS' : 'Editor'} for ${esc(row.ad)}" class="${cur.v ? '' : 'empty'}" title="${cur.from === 'set' ? 'From the ad set name. Pick to change it.' : cur.from === 'guide' ? 'From the growth guide sheet (DCT ' + (row.gg && row.gg.dct) + '). Pick to change it.' : cur.from === 'static' ? 'Static: the CS who briefed it also made it. Pick to change it.' : ''}">`;
  h += `<option value="">Pick…</option>`;
  h += team.map(([v, l]) => `<option value="${esc(v)}"${v === cur.v ? ' selected' : ''}>${esc(l)}</option>`).join('');
  if (f === 'ed') h += `<option value="none"${cur.v === 'none' ? ' selected' : ''}>No editor</option>`;
  if (cur.v && !known) h += `<option value="${esc(cur.v)}" selected>${esc(label(cur.v))}</option>`;
  h += `<option value="__other">Other (type a name)…</option></select>`;
  if (cur.from === 'set') h += `<div class="from">from ad set name</div>`;
  if (cur.from === 'guide') h += `<div class="from">from growth guide</div>`;
  if (cur.from === 'copy') h += `<div class="from">same brief, picked on another ad set</div>`;
  if (cur.from === 'static') h += `<div class="from">static: CS made it</div>`;
  if (!cur.v && f === 'cs' && row.ggx) h += `<div class="from" title="The growth guide lists this DCT number more than once with different people, so it gives no credit.">growth guide disagrees: ${esc(row.ggx.join(' / '))}</div>`;
  return h;
}
function verdictCell(r) {
  const man = PS.verdict(PICKS, r.ad), v = man || r.verdict;
  let h = `<select class="vsel v v-${v.replace(/\s/g, '')}" data-ad="${esc(r.ad)}" aria-label="Verdict for ${esc(r.ad)}" title="${r.peak ? 'Peak share of VFO weekly spend ' + Math.round(r.peak * 100) + '%. ' : ''}Pick a verdict to set it by hand for everyone.">`;
  h += `<option value="">${man ? 'Back to auto (' + esc(r.verdict) + ')' : esc(r.verdict)}</option>`;
  h += PS.VERDICTS.map(x => `<option value="${esc(x)}"${x === man ? ' selected' : ''}>${esc(x)}</option>`).join('');
  h += `</select>`;
  if (man) h += `<div class="from">set by hand (auto: ${esc(r.verdict)})</div>`;
  return h;
}
function rowHtml(r) {
  const c = credit(r);
  const roasCls = r.roas >= 1.1 ? 'roas-good' : r.roas >= 0.9 ? 'roas-mid' : 'roas-low';
  const scope = r.key.startsWith('set:') ? (r.n > 1 ? ` <em>· credit for all ${r.n} ads in this set</em>` : '') : (r.mixed ? ' <em>· mixed set, credited per ad</em>' : '');
  const set = r.set ? esc(r.set) : 'ad set not pulled yet';
  const pg = (pageOf(r) ? ` <span class="pg" title="Landing page, from the end of the ad set name">${esc(pageOf(r))}</span>` : '') +
    (angleOf(r) ? ` <span class="pg" title="Angle, from the lab">${esc(ALABEL[angleOf(r)] || angleOf(r))}</span>` : '');
  const sp = splitOf(r);
  const split = sp ? `<div class="lsplit" title="Same creative (${esc(r.concept)}) run to more than one page. Spend and ROAS per page, all its ads.">Same creative on ${sp.length} pages: ` +
    sp.map(([p, v]) => `<b>${esc(pageName(p))}</b> ${money(v.s)} · ${v.s ? (v.r / v.s).toFixed(2) : '–'}`).join(' &nbsp;|&nbsp; ') + `</div>` : '';
  return `<tr data-key="${esc(r.key)}"${SEL.has(r.ad) ? ' class="sel"' : ''}>
    <td class="ck"><input type="checkbox" data-sel="${esc(r.ad)}"${SEL.has(r.ad) ? ' checked' : ''} aria-label="Select ${esc(r.ad)}"></td>
    <td><div class="adcell">${r.thumb ? `<img src="${esc(r.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'ph'}))">` : '<div class="ph"></div>'}
      <div><div class="adname">${esc(r.ad)}</div><div class="setname">${set}${pg}${scope}</div>${split}</div></div></td>
    <td class="r">${money(r.spend)}</td>
    <td class="r ${r.spend ? roasCls : ''}">${r.spend ? r.roas.toFixed(2) : '–'}</td>
    <td>${r.since && r.since < C.since ? 'before ' + fmtD(C.since) : fmtD(r.since)}</td>
    <td>${r.on == null ? '<span class="off">?</span>' : r.on ? '<span class="on">On</span>' : '<span class="off">Off</span>'}</td>
    <td>${picker(r, 'cs', c)}</td>
    <td>${picker(r, 'ed', c)}</td>
    <td>${verdictCell(r)}</td>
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
  $('#t tbody').innerHTML = list.slice(0, limit).map(rowHtml).join('') || `<tr><td colspan="9" class="off">No ads match.</td></tr>`;
  CUR = list;
  renderBulk();
  const tot = ROWS.reduce((t, r) => t + r.spend, 0), full = ROWS.filter(r => { const c = credit(r); return c.cs.v && c.ed.v; }).reduce((t, r) => t + r.spend, 0);
  $('#count').textContent = `${list.length.toLocaleString()} ads match · showing ${Math.min(limit, list.length).toLocaleString()} · ${Math.round(100 * full / tot)}% of all VFO spend has CS and editor, or is a creator ad`;
  $('#more').hidden = list.length <= limit;
  document.querySelectorAll('th').forEach(th => { th.classList.toggle('sorted', th.dataset.k === sortK); th.classList.toggle('asc', th.dataset.k === sortK && asc); });
  renderKpis();
}
['#q', '#fAng', '#fPage', '#fOn', '#fCred', '#fVer', '#fMin', '#fTop'].forEach(s => $(s).addEventListener('input', () => { limit = 150; render(); }));
document.querySelectorAll('th[data-k]').forEach(th => th.addEventListener('click', () => {
  const k = th.dataset.k; if (sortK === k) asc = !asc; else { sortK = k; asc = ['ad', 'cs', 'ed', 'verdict', 'on'].includes(k); } render();
}));
$('#more').addEventListener('click', () => { limit += 300; render(); });

/* ---------- saving (pickstore.js: any name, "no editor" and hand-set verdicts all save) ---------- */
let queue = Promise.resolve(), lastSave = 0;
function save(kind, key, f, value, what) {
  const prev = PICKS;
  PICKS = PS.local(PICKS, kind, key, f, value);
  lastSave = Date.now();
  render();
  toast(`Saving ${what}…`);
  queue = queue.then(async () => {
    const res = kind === 'v' ? await PS.setVerdict(SERVER, key, value) : await PS.setField(SERVER, key, f, value);
    if (res.picks) SERVER = res.picks;
    lastSave = Date.now();
    if (res.ok) {
      if (res.picks) PICKS = res.picks; else PICKS = PS.local(PICKS, kind, key, f, value);
      render();
      toast(`Saved for everyone: ${what} · ${kind === 'v' ? (value || 'back to auto') : (f === 'cs' ? 'CS ' : 'Editor ') + (value ? label(value) : '–')}`);
      return;
    }
    PICKS = SERVER; render();
    toast(`NOT saved: ${what}. ${res.error} Try again in a minute.`, 9000);
  });
}
const short = key => key.replace(/^set:/, '');
$('#t tbody').addEventListener('change', e => {
  const el = e.target;
  if (el.matches('select[data-key]')) {
    if (el.value === '__other') {
      const inp = Object.assign(document.createElement('input'), {type: 'text', placeholder: 'Type a name, Enter to save', className: 'other'});
      inp.dataset.key = el.dataset.key; inp.dataset.f = el.dataset.f;
      el.replaceWith(inp); inp.focus();
      return;
    }
    save('f', el.dataset.key, el.dataset.f, el.value, short(el.dataset.key));
  } else if (el.matches('select[data-ad]')) {
    save('v', el.dataset.ad, null, el.value, el.dataset.ad);
  }
});
$('#t tbody').addEventListener('keydown', e => {
  const el = e.target; if (!el.matches('input.other')) return;
  if (e.key === 'Escape') { render(); return; }
  if (e.key !== 'Enter') return;
  const v = el.value.trim(); if (!v) { render(); return; }
  el.disabled = true;
  save('f', el.dataset.key, el.dataset.f, norm(v) || v, short(el.dataset.key));
});
$('#t tbody').addEventListener('focusout', e => {
  const el = e.target; if (el.matches('input.other') && !el.disabled) setTimeout(() => { if (document.activeElement !== el && !el.disabled) { const v = el.value.trim(); if (v) { el.disabled = true; save('f', el.dataset.key, el.dataset.f, norm(v) || v, short(el.dataset.key)); } else render(); } }, 150);
});

/* ---------- bulk: tick ads, then set CS / editor / verdict for all of them ---------- */
const KEEP = '__keep';
const optHtml = (team, f) => `<option value="${KEEP}">Leave as is</option>` + team.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join('') +
  (f === 'ed' ? `<option value="none">No editor</option>` : '') + `<option value="">Clear</option><option value="__other">Other (type a name)…</option>`;
$('#bCs').innerHTML = optHtml(CS, 'cs');
$('#bEd').innerHTML = optHtml(ED, 'ed');
$('#bV').innerHTML = `<option value="${KEEP}">Leave as is</option><option value="">Back to auto</option>` + PS.VERDICTS.map(v => `<option>${esc(v)}</option>`).join('');
[['#bCs', '#bCsTxt'], ['#bEd', '#bEdTxt']].forEach(([s1, t]) => $(s1).addEventListener('change', () => { $(t).hidden = $(s1).value !== '__other'; if (!$(t).hidden) $(t).focus(); }));
let busy = false;
function renderBulk() {
  const n = SEL.size;
  $('#bulk').hidden = n === 0 && !busy;
  $('#bulkN').textContent = `${n.toLocaleString()} ad${n === 1 ? '' : 's'} selected`;
  const all = $('#ckAll'), inF = CUR.filter(r => SEL.has(r.ad)).length;
  all.checked = CUR.length > 0 && inF === CUR.length; all.indeterminate = inF > 0 && inF < CUR.length;
  $('#bApply').disabled = busy; $('#bClear').disabled = busy;
}
$('#ckAll').addEventListener('change', e => { CUR.forEach(r => e.target.checked ? SEL.add(r.ad) : SEL.delete(r.ad)); render(); });
let lastIdx = -1;
$('#t tbody').addEventListener('click', e => {
  const el = e.target; if (!el.matches('input[data-sel]')) return;
  const idx = CUR.findIndex(r => r.ad === el.dataset.sel);
  if (e.shiftKey && lastIdx >= 0 && idx >= 0) { const [a, b] = [Math.min(lastIdx, idx), Math.max(lastIdx, idx)]; for (let i = a; i <= b; i++) el.checked ? SEL.add(CUR[i].ad) : SEL.delete(CUR[i].ad); }
  else el.checked ? SEL.add(el.dataset.sel) : SEL.delete(el.dataset.sel);
  lastIdx = idx; render();
});
$('#bClear').addEventListener('click', () => { SEL.clear(); $('#bProg').textContent = ''; render(); });
const pickVal = (s1, t) => { const v = $(s1).value; if (v === KEEP) return null; if (v === '__other') { const x = $(t).value.trim(); return x ? (norm(x) || x) : null; } return v; };
$('#bApply').addEventListener('click', async () => {
  const cs = pickVal('#bCs', '#bCsTxt'), ed = pickVal('#bEd', '#bEdTxt'), v = $('#bV').value === KEEP ? null : $('#bV').value;
  if (cs === null && ed === null && v === null) { toast('Pick a CS, editor or verdict first.'); return; }
  const rows = ROWS.filter(r => SEL.has(r.ad));
  // one save per credit key (ads in the same ad set share it); ClickUp credit and creator ads are locked, so those fields are skipped
  const jobs = [], byKey = {}; let locked = 0;
  for (const r of rows) {
    if (cs !== null || ed !== null) {
      const c = credit(r), vals = byKey[r.key] || (byKey[r.key] = {});
      if (cs !== null) { if (['clickup', 'creator'].includes(c.cs.from)) locked++; else vals.cs = cs; }
      if (ed !== null) { if (['clickup', 'creator'].includes(c.ed.from)) locked++; else vals.ed = ed; }
    }
    if (v !== null && (PS.verdict(PICKS, r.ad) || '') !== v) jobs.push({kind: 'v', key: r.ad, value: v});
  }
  for (const [key, vals] of Object.entries(byKey)) {
    // skip keys already at the wanted values
    const same = Object.entries(vals).every(([f, x]) => norm(PS.get(PICKS, key, f)) === norm(x) && (x !== 'none' || PS.get(PICKS, key, f) === 'none'));
    if (Object.keys(vals).length && !same) jobs.unshift({kind: 'c', key, vals});
  }
  if (!jobs.length) { toast(locked ? 'Nothing to change (ClickUp and creator ads are locked).' : 'Nothing to change: those ads already have that.'); return; }
  busy = true; renderBulk();
  // every change is worked out from the server copy and sent together: one Make run per ~3,000 characters, not one per ad
  const steps = [];
  for (const j of jobs) {
    steps.push(...(j.kind === 'v' ? PS.planVerdict(SERVER, j.key, j.value) : PS.planCredit(SERVER, j.key, j.vals)));
    PICKS = j.kind === 'v' ? PS.local(PICKS, 'v', j.key, null, j.value) : PS.local(PICKS, 'c', j.key, j.vals);
  }
  render();
  $('#bProg').textContent = `Saving ${jobs.length} change${jobs.length === 1 ? '' : 's'}…`;
  lastSave = Date.now();
  const res = await PS.saveSteps(steps);
  if (res.picks) SERVER = res.picks;
  lastSave = Date.now();
  const failed = res.ok ? [] : jobs.map(j => j.key.replace(/^set:/, ''));
  PICKS = res.ok ? (res.picks || PICKS) : SERVER;
  busy = false;
  const ok = jobs.length - failed.length;
  $('#bProg').textContent = res.ok
    ? `${ok} of ${jobs.length} saved for everyone` + (locked ? ` · ${locked} locked fields left alone` : '')
    : `NOT saved (${res.error}) Press Apply again to retry.` + (locked ? ` · ${locked} locked fields left alone` : '');
  if (!failed.length) SEL.clear();
  render();
  toast(failed.length ? `NOT saved: ${failed.length} of ${jobs.length}. Press Apply again to retry.` : `Saved for everyone: ${ok} change${ok === 1 ? '' : 's'}.`, failed.length ? 9000 : 3500);
});

/* Pick up other people's changes every 2 minutes while the tab is open. */
setInterval(async () => {
  if (document.hidden || document.activeElement && document.activeElement.matches('td select, td input')) return;
  if (Date.now() - lastSave < 90000) return;   // GitHub can lag a few seconds behind my own save
  const p = await loadPicks(); if (!p || Date.now() - lastSave < 90000) return;
  PICKS = SERVER = p; render();
}, 120000);

render();
})();
