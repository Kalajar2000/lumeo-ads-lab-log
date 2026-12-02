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

async function loadPicks() {
  try { const r = await fetch(PICKS_API, {headers:{Accept:'application/vnd.github.raw+json'}, cache:'no-store'}); if (!r.ok) throw 0; return await r.json(); }
  catch (e) { try { return await (await fetch('/lumeo-scorecards/picks.json?t=' + Date.now())).json(); } catch (e2) { return null; } }
}
PICKS = (await loadPicks()) || {};

/* Credit shown for a row: ClickUp first, then a saved pick (its key, then an old pick by ad name), then what the ad set name says. Same order as the scorecard. */
function credit(row) {
  const cu = row.cu || {}, sn = row.sn || {};
  const out = {};
  for (const f of ['cs', 'ed']) {
    const pk = norm(PS.get(PICKS, row.key, f, row.ad));
    if (norm(cu[f])) out[f] = {v: norm(cu[f]), from: 'clickup'};
    else if (pk) out[f] = {v: pk, from: 'pick'};
    else if (norm(sn[f])) out[f] = {v: norm(sn[f]), from: 'set'};
    else out[f] = {v: '', from: ''};
  }
  return out;
}
/* Verdict shown: one set by hand on this page wins over the computed one. */
const verdictOf = r => PS.verdict(PICKS, r.ad) || r.verdict;

/* ---------- filters, sort, render ---------- */
let sortK = 'spend', asc = false, limit = 150;
const ROWS = C.rows;
function filtered() {
  const q = $('#q').value.trim().toLowerCase(), on = $('#fOn').value, cr = $('#fCred').value, ver = $('#fVer').value, min = +$('#fMin').value;
  return ROWS.filter(r => {
    if (r.spend < min) return false;
    if (on === 'on' && !r.on) return false;
    if (on === 'off' && r.on) return false;
    if (ver && verdictOf(r) !== ver) return false;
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
  if (cur.from === 'clickup') {
    const url = row.cu && row.cu.url;
    return `<span class="cu">${esc(label(cur.v))} <a href="${esc(url)}" target="_blank" rel="noopener" title="Credit comes from the ClickUp task. Change it there.">ClickUp</a></span>`;
  }
  const team = f === 'cs' ? CS : ED;
  const known = team.some(([v]) => v === cur.v) || (f === 'ed' && cur.v === 'none');
  let h = `<select data-key="${esc(row.key)}" data-f="${f}" aria-label="${f === 'cs' ? 'CS' : 'Editor'} for ${esc(row.ad)}" class="${cur.v ? '' : 'empty'}" title="${cur.from === 'set' ? 'From the ad set name. Pick to change it.' : ''}">`;
  h += `<option value="">Pick…</option>`;
  h += team.map(([v, l]) => `<option value="${esc(v)}"${v === cur.v ? ' selected' : ''}>${esc(l)}</option>`).join('');
  if (f === 'ed') h += `<option value="none"${cur.v === 'none' ? ' selected' : ''}>No editor</option>`;
  if (cur.v && !known) h += `<option value="${esc(cur.v)}" selected>${esc(label(cur.v))}</option>`;
  h += `<option value="__other">Other (type a name)…</option></select>`;
  if (cur.from === 'set') h += `<div class="from">from ad set name</div>`;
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
  return `<tr data-key="${esc(r.key)}">
    <td><div class="adcell">${r.thumb ? `<img src="${esc(r.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'ph'}))">` : '<div class="ph"></div>'}
      <div><div class="adname">${esc(r.ad)}</div><div class="setname">${set}${scope}</div></div></div></td>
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

/* ---------- saving (pickstore.js: any name, "no editor" and hand-set verdicts all save) ---------- */
let queue = Promise.resolve(), lastSave = 0;
function save(kind, key, f, value, what) {
  const prev = PICKS;
  PICKS = PS.local(PICKS, kind, key, f, value);
  lastSave = Date.now();
  render();
  toast(`Saving ${what}…`);
  queue = queue.then(async () => {
    const res = kind === 'v' ? await PS.setVerdict(prev, key, value) : await PS.setField(prev, key, f, value);
    lastSave = Date.now();
    if (res.ok) {
      if (res.picks) PICKS = res.picks; else PICKS = PS.local(PICKS, kind, key, f, value);
      render();
      toast(`Saved for everyone: ${what} · ${kind === 'v' ? (value || 'back to auto') : (f === 'cs' ? 'CS ' : 'Editor ') + (value ? label(value) : '–')}`);
      return;
    }
    PICKS = res.picks || prev; render();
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

/* Pick up other people's changes every 2 minutes while the tab is open. */
setInterval(async () => {
  if (document.hidden || document.activeElement && document.activeElement.matches('td select, td input')) return;
  if (Date.now() - lastSave < 90000) return;   // GitHub can lag a few seconds behind my own save
  const p = await loadPicks(); if (!p || Date.now() - lastSave < 90000) return;
  PICKS = p; render();
}, 120000);

render();
})();
