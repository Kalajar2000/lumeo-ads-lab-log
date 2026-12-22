// VFO ad lab. Reads lab.json (built by tools/ads/build_lab.py from VFO Meta data).
// Thumbnails come from the scorecards' media.json (same host, refreshed daily).
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const money = (v) => v >= 1e6 ? '$' + (v / 1e6).toFixed(2) + 'M' : v >= 1e4 ? '$' + Math.round(v / 1e3) + 'K' : v >= 1e3 ? '$' + (v / 1e3).toFixed(1) + 'K' : '$' + Math.round(v);
  const isCreator = (c) => /^Creator: /.test(c.key);   // creator ads: nobody on the team gets them (Santi, 22 Dec)
  const rx = (v) => v ? v.toFixed(2) : '0.00';
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const dshort = (s) => s ? (+s.slice(8, 10)) + ' ' + MON[+s.slice(5, 7) - 1] : '';

  const LABEL = {
    angle: { volume: 'Volume / load size', her: 'Her (partner reaction)', age: 'Age / decline', hard: 'Harder / stamina', medical: 'Medical (vasectomy, Rx, prostate)', failed: 'Failed solutions', mechanism: 'Mechanism', timeline: 'Timeline / results', offer: 'Offer / urgency', gummy: 'Gummy format', proof: 'Proof / reviews', curiosity: 'Curiosity / pattern interrupt', taste: 'Taste', girth: 'Girth / size', benefits: 'Product benefits', untagged: 'Not tagged yet' },
    format: { 'static-image': 'Static image', 'static-whiteboard': 'Static whiteboard', 'static-native': 'Static native (comment, screenshot)', static: 'Static', native: 'Native', animation: 'Animation (Lego, skeleton, cartoon)', video: 'Video', 'creator-ugc': 'Creator UGC', ugc: 'UGC', 'ai-ugc': 'AI UGC', podcast: 'Podcast clip', 'talking-head': 'Talking head', expert: 'Expert', untagged: 'Not tagged yet' },
    avatar: { 'faded-firehose': 'Faded Firehose', 'partner-pleaser': 'Partner-Pleaser', amplifier: 'Amplifier', 'the-partner': 'The Partner', 'increase-girth': 'Increase girth', untagged: 'Not tagged yet' },
    family: { static: 'Static', video: 'Video', untagged: 'Not tagged yet' },
    verdict: { breakthrough: 'Breakthrough', 'spend-winner': 'Spend winner', 'kpi-winner': 'KPI winner', loser: 'Did not win', untested: 'Under test spend' }
  };
  const SUBLINE = {
    avatar: { 'faded-firehose': 'Get back what I used to have', 'partner-pleaser': 'Impress and satisfy my partner', amplifier: "Nothing's wrong, I want more", 'the-partner': 'A better experience for us', 'increase-girth': 'Believes girth pleases his partner' }
  };
  const lab = (dim, v) => (LABEL[dim] && LABEL[dim][v || 'untagged']) || v || 'Not tagged yet';
  const WIN = new Set(['breakthrough', 'spend-winner', 'kpi-winner']);
  const roasCls = (r) => r >= BAR ? 'roas-good' : r >= 1 ? 'roas-mid' : 'roas-low';
  const pill = (v) => `<span class="pill v-${v}">${esc(lab('verdict', v))}</span>`;

  let D, C, T, BAR, MIN, WORK, WEEKS, MEDIA = {}, HK = { ads: {}, concepts: {} };

  const hooksP = fetch('hooks.json', { cache: 'no-store' }).then((r) => r.ok ? r.json() : null).then((h) => { if (h && h.ads) HK = h; }).catch(() => {});
  Promise.all([fetch('lab.json', { cache: 'no-store' }).then((r) => r.json()), hooksP]).then(([d]) => {
    D = d; BAR = d.rules.bar; MIN = d.rules.min_test; WORK = d.rules.work_min;
    WEEKS = d.weeks.map((w) => w.w);
    C = d.concepts; T = C.filter((c) => c.spend >= MIN);
    document.querySelectorAll('.mintest').forEach((e) => (e.textContent = MIN));
    document.querySelectorAll('.workmin').forEach((e) => (e.textContent = WORK));
    lede(); kpis(); pulse(); girth(); dims('avatar'); matrix('avatar|angle'); strips('all'); hookStats(); scatter('hook_rate'); hookTable(); hookTests(); landerTests(); words(); setupAll(); how();
    linkRefs(document.querySelectorAll('#learned .note-card, #next .nx, #lede'));
    fetch('creative.json', { cache: 'no-store' }).then((r) => r.json()).then((x) => { creative(x); linkRefs(document.querySelectorAll('#crnotes .note-card')); }).catch((e) => { $('#crsub').textContent += ' (Could not load creative.json: ' + e.message + ')'; });
    fetch('/lumeo-scorecards/media.json', { cache: 'no-store' }).then((r) => r.ok ? r.json() : {}).then((m) => { MEDIA = m || {}; paintThumbs(); }).catch(() => {});
  }).catch((e) => { $('#lede').textContent = 'Could not load lab.json (' + e.message + ').'; });

  function lede() {
    const t = D.totals;
    $('#lede').innerHTML = `Every Lumeo ad that spent on the VFO account from ${dshort(D.window.first)} to ${dshort(D.window.last)} 2026, treated as experiments: what we tried, what won, how long it lasted. ${t.ads.toLocaleString()} ads grouped into ${t.concepts.toLocaleString()} concepts. Data refreshed ${esc(D.generated_at.replace('T', ' ').replace('Z', ' UTC'))}.`;
  }

  function kpis() {
    const t = D.totals, wins = T.filter((c) => WIN.has(c.verdict)), now = T.filter((c) => c.run.status === 'working');
    const k = [
      [money(t.spend), 'VFO spend'],
      [rx(t.revenue / t.spend), 'ROAS (KPI ' + BAR + ')'],
      [T.length, 'concepts tested ($' + MIN + '+)'],
      [wins.length, 'winners'],
      [Math.round(100 * wins.length / T.length) + '%', 'hit rate'],
      [now.length, 'still at KPI now'],
    ];
    $('#kpis').innerHTML = k.map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join('');
  }

  function pulse() {
    const w = D.weeks, W = 900, H = 260, pl = 48, pr = 44, pt = 16, pb = 34;
    const maxS = Math.max(...w.map((x) => x.spend)) * 1.1;
    const rs = w.map((x) => x.rev / x.spend), maxR = Math.max(1.4, ...rs), minR = Math.min(0.7, ...rs);
    const bw = (W - pl - pr) / w.length;
    const y1 = (v) => pt + (H - pt - pb) * (1 - v / maxS);
    const y2 = (v) => pt + (H - pt - pb) * (1 - (v - minR) / (maxR - minR));
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="VFO weekly spend and ROAS">`;
    [0.25, 0.5, 0.75, 1].forEach((f) => { const y = y1(maxS * f / 1.1); s += `<line class="grid" x1="${pl}" x2="${W - pr}" y1="${y}" y2="${y}"/><text x="${pl - 6}" y="${y + 4}" text-anchor="end">${money(maxS * f / 1.1)}</text>`; });
    w.forEach((x, i) => {
      const part = (i === 0) || (i === w.length - 1 && D.last_week_partial);
      s += `<rect class="pbar${part ? ' part' : ''}" x="${pl + i * bw + 6}" y="${y1(x.spend)}" width="${bw - 12}" height="${H - pb - y1(x.spend)}"><title>Week of ${dshort(x.w)}: ${money(x.spend)} at ${rx(x.rev / x.spend)} ROAS${part ? ' (partial week)' : ''}</title></rect>`;
      s += `<text x="${pl + i * bw + bw / 2}" y="${H - 12}" text-anchor="middle">${dshort(x.w)}</text>`;
    });
    const ky = y2(BAR);
    s += `<line class="kpi-line" x1="${pl}" x2="${W - pr}" y1="${ky}" y2="${ky}"/><text x="${W - pr + 4}" y="${ky + 4}" style="fill:var(--good)">${BAR}</text>`;
    s += `<polyline class="line" points="${w.map((x, i) => `${pl + i * bw + bw / 2},${y2(rs[i])}`).join(' ')}"/>`;
    w.forEach((x, i) => { s += `<circle class="pdot" cx="${pl + i * bw + bw / 2}" cy="${y2(rs[i])}" r="4"><title>${rx(rs[i])} ROAS</title></circle><text x="${pl + i * bw + bw / 2}" y="${y2(rs[i]) - 9}" text-anchor="middle" style="fill:var(--gold1)">${rx(rs[i])}</text>`; });
    s += '</svg>';
    $('#pulsechart').innerHTML = s;
  }

  // Girth angle (Santi, 15 Dec): the new round (W49 on, launched from 1 Dec) next to the earlier size/girth tests
  function girth() {
    const G = C.filter((c) => c.angle === 'girth'), NEW = '2026-12-01';
    const stat = (cs) => {
      const sp = cs.reduce((a, c) => a + c.spend, 0), rev = cs.reduce((a, c) => a + c.revenue, 0), tested = cs.filter((c) => c.spend >= MIN), wins = tested.filter((c) => WIN.has(c.verdict));
      return { n: cs.length, sp, roas: sp ? rev / sp : 0, tested: tested.length, wins: wins.length, pur: cs.reduce((a, c) => a + c.purchases, 0) };
    };
    const nw = stat(G.filter((c) => c.first >= NEW)), old = stat(G.filter((c) => c.first < NEW));
    const k = [
      [nw.n, 'new girth concepts (since 1 Dec)'],
      [money(nw.sp), 'spend, new round'],
      [rx(nw.roas), 'ROAS, new round (KPI ' + BAR + ')'],
      [nw.wins + ' of ' + nw.tested, 'winners of tested ($' + MIN + '+), new round'],
      [old.wins + ' of ' + old.tested, 'winners, earlier size/girth tests'],
      [rx(old.roas), 'ROAS, earlier tests (' + money(old.sp) + ')'],
    ];
    $('#girthkpis').innerHTML = k.map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join('');
    const rows = G.filter((c) => c.first >= NEW).sort((a, b) => b.spend - a.spend);
    $('#girthtbl').innerHTML = `<thead><tr><th>Concept</th><th>Verdict</th><th>CS</th><th>Editor</th><th>Type</th><th>First spend</th><th class="n">Spend</th><th class="n">ROAS</th><th class="n">Purchases</th></tr></thead><tbody>` +
      (rows.length ? rows.map((c) => `<tr><td class="k">${esc(c.key)}</td><td>${pill(c.verdict)}</td><td>${esc(isCreator(c) ? 'Creator ad' : c.cs)}</td><td>${esc(isCreator(c) ? '' : c.editor)}</td><td>${esc(lab('family', c.family))}</td><td>${dshort(c.first)}</td><td class="n">${money(c.spend)}</td><td class="n ${roasCls(c.roas)}">${rx(c.roas)}</td><td class="n">${c.purchases}</td></tr>`).join('')
        : '<tr><td colspan="9">No girth concept has spent since 1 Dec yet.</td></tr>') + '</tbody>';
    $('#girthsub').innerHTML += ` Data to ${dshort(D.window.last)}. Under $${MIN} counts as still in test.`;
  }

  function group(dim) {
    const g = {};
    T.forEach((c) => { const k = c[dim] || 'untagged'; (g[k] = g[k] || []).push(c); });
    return Object.entries(g).map(([k, cs]) => {
      const sp = cs.reduce((a, c) => a + c.spend, 0), rev = cs.reduce((a, c) => a + c.revenue, 0), wins = cs.filter((c) => WIN.has(c.verdict)).length;
      return { k, cs: cs.slice().sort((a, b) => (WIN.has(b.verdict) - WIN.has(a.verdict)) || b.spend - a.spend), sp, roas: sp ? rev / sp : 0, wins, hit: wins / cs.length };
    }).sort((a, b) => (a.k === 'untagged') - (b.k === 'untagged') || b.sp - a.sp);
  }

  function dims(dim) {
    const rows = group(dim);
    $('#vlegend').innerHTML = ['breakthrough', 'spend-winner', 'kpi-winner', 'loser'].map((v) => `<span><i class="dot d-${v}"></i>${lab('verdict', v)}</span>`).join('');
    let h = `<div class="drow head"><span>${esc({ avatar: 'Avatar', angle: 'Angle', family: 'Type', format: 'Format' }[dim])}</span><span>Concepts tested</span><span class="n">Hit rate</span><span class="n">Spend</span><span class="n roas">ROAS</span></div>`;
    rows.forEach((r) => {
      const sub = (SUBLINE[dim] && SUBLINE[dim][r.k]) || '';
      h += `<div class="drow${r.k === 'untagged' ? ' untagged' : ''}"><div class="nm"><b>${esc(lab(dim, r.k))}</b><small>${r.wins} of ${r.cs.length} won${sub ? ' · ' + esc(sub) : ''}</small></div>
        <div class="dots">${r.cs.map((c) => `<i class="dot d-${c.verdict}" title="${esc(c.key)}: ${money(c.spend)} at ${rx(c.roas)} ROAS, ${esc(lab('verdict', c.verdict))}"></i>`).join('')}</div>
        <div class="n hr">${Math.round(r.hit * 100)}%<i style="width:${Math.max(2, r.hit * 100)}%"></i></div>
        <div class="n">${money(r.sp)}</div><div class="n roas ${roasCls(r.roas)}">${rx(r.roas)}</div></div>`;
    });
    $('#dimrows').innerHTML = h;
  }
  document.querySelectorAll('#dimseg button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('#dimseg button').forEach((x) => x.setAttribute('aria-pressed', x === b)); dims(b.dataset.dim);
  }));

  function matrix(spec) {
    const [rd, cd] = spec.split('|');
    const order = (dim) => group(dim).map((r) => r.k).filter((k) => k !== 'untagged');
    const rows = order(rd), cols = order(cd);
    let h = `<thead><tr><th></th>${cols.map((c) => `<th>${esc(lab(cd, c))}</th>`).join('')}</tr></thead><tbody>`;
    rows.forEach((r) => {
      h += `<tr><th>${esc(lab(rd, r))}</th>`;
      cols.forEach((c) => {
        const cs = T.filter((x) => x[rd] === r && x[cd] === c);
        if (!cs.length) { h += '<td class="none">–</td>'; return; }
        const w = cs.filter((x) => WIN.has(x.verdict)).length, sp = cs.reduce((a, x) => a + x.spend, 0), rev = cs.reduce((a, x) => a + x.revenue, 0);
        h += `<td class="${w ? 'win' : ''}" title="${cs.map((x) => x.key).join(', ')}"><b>${w}/${cs.length}</b><small>${money(sp)} · <span class="${roasCls(rev / sp)}">${rx(rev / sp)}</span></small></td>`;
      });
      h += '</tr>';
    });
    $('#mtx').innerHTML = h + '</tbody>';
  }
  document.querySelectorAll('#mxseg button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('#mxseg button').forEach((x) => x.setAttribute('aria-pressed', x === b)); matrix(b.dataset.mx);
  }));

  function weekCls(x) {
    if (!x) return '';
    if (x.spend < WORK) return 'w-low';
    const r = x.rev / x.spend;
    return r >= BAR ? 'w-work' : r >= 1 ? 'w-meh' : 'w-loss';
  }
  function runText(c) {
    const r = c.run, n = r.work_weeks, wk = n === 1 ? 'week' : 'weeks';
    if (r.status === 'working') return [`Still working`, `${n} ${wk} at KPI since ${dshort(r.first_work)}`];
    const span = r.first_work === r.last_work ? `week of ${dshort(r.first_work)}` : `${dshort(r.first_work)} to ${dshort(r.last_work)}`;
    if (r.status === 'faded') return [`Stopped working ${dshort(r.stop_week)}`, `Worked ${n} ${wk} (${span}), kept spending below KPI after`];
    if (r.status === 'pulled') return [`Spend pulled ${dshort(r.stop_week) || ''}`, `Worked ${n} ${wk} (${span}), then spend dropped`];
    return ['Never had a week at KPI', `${money(c.spend)} spent at ${rx(c.roas)}`];
  }
  let RUNF = 'all', RUNALL = false;
  function stripPool() {
    return C.filter((c) => c.series && (WIN.has(c.verdict) || c.run.work_weeks > 0 || c.spend >= 8000))
      .filter((c) => RUNF === 'all' || c.run.status === RUNF)
      .sort((a, b) => b.spend - a.spend);
  }
  function strips(f) {
    if (f) RUNF = f;
    const pool = stripPool(), show = RUNALL ? pool : pool.slice(0, 25);
    const cols = `grid-template-columns:repeat(${WEEKS.length},1fr)`;
    const counts = {}; C.filter((c) => c.series && (WIN.has(c.verdict) || c.run.work_weeks > 0)).forEach((c) => (counts[c.run.status] = (counts[c.run.status] || 0) + 1));
    $('#lastsub').innerHTML = `One row per concept that won, had at least one working week, or spent $8K+. Each square is a Monday week of VFO, left to right. ${counts.working || 0} are still at KPI, ${counts.faded || 0} stopped working while still spending, ${counts.pulled || 0} had their spend pulled. Click a row for its hooks and weekly numbers.`;
    let h = `<div class="strip head"><span></span><span>Concept</span><div class="weeks-wrap"><div class="wlabels" style="${cols}">${WEEKS.map((w) => `<span>${dshort(w)}</span>`).join('')}</div></div><span>Run</span></div>`;
    show.forEach((c) => {
      const byW = {}; c.series.forEach((x) => (byW[x.w] = x));
      const [rt, rs] = runText(c);
      const tags = [lab('avatar', c.avatar), lab('angle', c.angle), lab('format', c.format)].filter((x) => x !== 'Not tagged yet').join(' · ');
      h += `<div class="strip" data-key="${esc(c.key)}" tabindex="0" role="button" aria-expanded="false">
        <div class="thumb" data-names="${esc(JSON.stringify(c.top_ads || []))}">${esc(c.family === 'video' ? 'video' : 'static')}</div>
        <div class="id">${esc(c.key)} ${pill(c.verdict)}${c.week_verdict ? ` <small class="wk">last week</small> ${pill(c.week_verdict)}` : ''}<small>${esc(tags || 'Not tagged yet')}<br>${money(c.spend)} · <span class="${roasCls(c.roas)}">${rx(c.roas)}</span> ROAS · ${c.purchases} sales</small></div>
        <div class="weeks-wrap"><div class="weeks" style="${cols}">${WEEKS.map((w) => { const x = byW[w]; return `<i class="${weekCls(x)}" title="${dshort(w)}: ${x ? money(x.spend) + ' at ' + rx(x.rev / x.spend) + ', ' + Math.round(x.share * 100) + '% of account' : 'not running'}"></i>`; }).join('')}</div></div>
        <div class="verdict st-${c.run.status}"><b>${esc(rt)}</b>${esc(rs)}</div></div>`;
    });
    if (!show.length) h += '<p class="sub">Nothing in this group.</p>';
    $('#strips').innerHTML = h;
    $('#stripmore').hidden = RUNALL || pool.length <= 25;
    $('#stripmore').textContent = `Show all ${pool.length}`;
    document.querySelectorAll('.strip[data-key]').forEach((el) => {
      const open = () => toggleDetail(el);
      el.addEventListener('click', (e) => { if (!e.target.closest('.detail')) open(); });
      el.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && !e.target.closest('.detail')) { e.preventDefault(); open(); } });
    });
    paintThumbs();
  }
  $('#stripmore').addEventListener('click', () => { RUNALL = true; strips(); });
  document.querySelectorAll('#runseg button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('#runseg button').forEach((x) => x.setAttribute('aria-pressed', x === b)); RUNALL = false; strips(b.dataset.run);
  }));

  function toggleDetail(el) {
    const ex = el.querySelector('.detail');
    if (ex) { ex.remove(); el.setAttribute('aria-expanded', 'false'); return; }
    const c = C.find((x) => x.key === el.dataset.key);
    const hooks = (c.hooks || []).map((hk) => `<tr><td class="hkcell">${hk.spend >= 50 ? hookCell(hk.name) : esc(hk.name)}</td><td class="n">${money(hk.spend)}</td><td class="n ${roasCls(hk.roas)}">${rx(hk.roas)}</td><td class="n">${hk.pur}</td><td class="n">${isVid(hk) ? pc(hk.hook_rate) + ' / ' + pc(hk.hold_rate) : '–'}</td><td>${dshort(hk.first)} to ${dshort(hk.last)}</td></tr>`).join('');
    const weeks = c.series.map((x) => `<tr><td>${dshort(x.w)}</td><td class="n">${money(x.spend)}</td><td class="n ${roasCls(x.rev / x.spend)}">${rx(x.rev / x.spend)}</td><td class="n">${Math.round(x.share * 1000) / 10}%</td><td class="n">${x.pur}</td><td class="n">${isVid(x) ? pc(x.hook_rate) : '–'}</td></tr>`).join('');
    const d = document.createElement('div');
    d.className = 'detail';
    d.innerHTML = `${c.desc ? `<p>${esc(c.desc)}</p>` : ''}${c.concept ? `<p><b>Brief:</b> ${esc(c.concept)}</p>` : ''}
      <p class="sub">Live ${dshort(c.first)} to ${dshort(c.last)} · ${c.ads} ads · peak ${Math.round(c.peak_share * 100)}% of account spend${c.peak_week ? ' (week of ' + dshort(c.peak_week) + ')' : ''}${isCreator(c) ? ' · Creator ad' : ''}${c.cs ? ' · CS ' + esc(c.cs) : ''}${c.editor ? ' · editor ' + esc(c.editor) : ''} · tags from ${esc(c.tag_src || 'rules')}</p>
      <div class="two"><div><b>Hooks and versions</b><table><thead><tr><th>Hook: opening frame and first words</th><th class="n">Spend</th><th class="n">ROAS</th><th class="n">Sales</th><th class="n">Hook / hold</th><th>Live</th></tr></thead><tbody>${hooks}</tbody></table></div>
      ${c.landers ? `<div><b>By page</b><table><thead><tr><th>Page</th><th class="n">Spend</th><th class="n">ROAS</th><th class="n">Sales</th><th class="n">Ads</th></tr></thead><tbody>${landerRows(c)}</tbody></table></div>` : ''}
      <div><b>Week by week</b><table><thead><tr><th>Week</th><th class="n">Spend</th><th class="n">ROAS</th><th class="n">Share</th><th class="n">Sales</th><th class="n">Hook rate</th></tr></thead><tbody>${weeks}</tbody></table></div></div>`;
    el.appendChild(d); el.setAttribute('aria-expanded', 'true');
  }

  // ---- Hooks shown as a picture and in words (hooks.json, rebuilt daily by tools/ads/hook_media.py) ----
  const cut = (t, n) => !t ? '' : t.length > n ? t.slice(0, n - 1).replace(/\s+\S*$/, '') + '…' : t;
  function frame(name, cls) {
    const a = HK.ads[name];
    if (a && a.t) return `<img class="${cls || 'hkimg'}${a.v ? ' vid' : ''}" src="${esc(a.t)}" alt="Opening frame of ${esc(name)}" loading="lazy">`;
    return `<div class="thumb ${cls || 'hkimg'}" data-names="${esc(JSON.stringify([name]))}">no frame yet</div>`;
  }
  function hkWords(a, ck) {
    // Videos: spoken opening + text on the opening frame. Statics (ck set): text on the image, else what the picture shows, plus the headline.
    const out = [], c = ck && HK.concepts[ck];
    if (a && a.s) out.push(`<q>${esc(cut(a.s, 140))}</q>`);
    if (a && a.o) out.push(`<span class="ost"><b>On screen:</b> ${esc(cut(a.o, 120))}</span>`);
    if (c) {
      if (!(a && a.o) && c.seen) out.push(`<span class="ost"><b>Picture:</b> ${esc(c.seen)}</span>`);
      if (c.head) out.push(`<span class="ost"><b>Headline:</b> ${esc(cut(c.head, 90))}</span>`);
      if (!(a && (a.o || a.s)) && !c.seen && c.body) out.push(`<span class="ost"><b>Text:</b> ${esc(cut(c.body, 110))}</span>`);
    }
    return out.join('') || '<span class="muted">Words not read yet. The daily run fills these in.</span>';
  }
  function hookCell(name) {
    const a = HK.ads[name], k = a && a.k;
    return `<div class="hk">${frame(name)}<div class="hkw"><small class="hkname">${esc(name)}</small>${hkWords(a, a && !a.v ? k : null)}</div></div>`;
  }
  const topOf = (key) => (HK.concepts[key] || {}).top;
  function conceptThumb(key) { const n = topOf(key); return n && HK.ads[n] && HK.ads[n].t ? `<img class="cthumb" src="${esc(HK.ads[n].t)}" alt="" loading="lazy">` : ''; }
  const refBtn = (key) => `<button type="button" class="cref" data-k="${esc(key)}">${esc(key)}</button>`;
  function conceptCard(key) {
    const n = topOf(key), a = n && HK.ads[n], c = C && C.find((x) => x.key === key);
    const stat = c ? `${pill(c.verdict)} ${money(c.spend)} · <span class="${roasCls(c.roas)}">${rx(c.roas)}</span>` : '';
    return `<div class="cc">${n ? frame(n) : '<div class="thumb hkimg">no frame</div>'}<div class="hkw"><div class="cc-h"><b>${esc(key)}</b> ${stat}</div>${n ? `<small class="hkname">${esc(n)}</small>` : ''}${hkWords(a, a && a.v ? null : key)}</div></div>`;
  }
  // Every "#123" in the written findings gets a chip, and each card gets a strip with the frame and words of the ads it names.
  function linkRefs(nodes) {
    nodes.forEach((card) => {
      if (card.dataset.refs) return; card.dataset.refs = '1';
      const keys = [];
      const walk = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
      const hits = [];
      while (walk.nextNode()) { const t = walk.currentNode; if (/#\d{3}\b/.test(t.nodeValue) && !t.parentElement.closest('.cref,.conf,.nx-k')) hits.push(t); }
      hits.forEach((t) => {
        const frag = document.createDocumentFragment();
        t.nodeValue.split(/(#\d{3}\b)/).forEach((part) => {
          if (/^#\d{3}$/.test(part) && (HK.concepts[part] || (C && C.some((x) => x.key === part)))) {
            const b = document.createElement('button'); b.type = 'button'; b.className = 'cref'; b.dataset.k = part; b.textContent = part;
            frag.appendChild(b); if (!keys.includes(part)) keys.push(part);
          } else frag.appendChild(document.createTextNode(part));
        });
        t.parentNode.replaceChild(frag, t);
      });
      if (keys.length && card.id !== 'lede') {
        const strip = document.createElement('div'); strip.className = 'ccstrip';
        strip.innerHTML = keys.slice(0, 6).map(conceptCard).join('');
        const conf = card.querySelector('.conf'); card.insertBefore(strip, conf || null);
      }
    });
    paintThumbs();
  }
  // Popover: hover, focus or tap a chip or dot to see that concept's opening frame and words.
  const POP = document.createElement('div'); POP.className = 'hkpop'; POP.hidden = true; POP.setAttribute('role', 'tooltip'); document.body.appendChild(POP);
  let popFor = null;
  function showPop(el) {
    const k = el.dataset.k; if (!k) return;
    popFor = el; POP.innerHTML = conceptCard(k); POP.hidden = false; paintThumbs();
    const r = el.getBoundingClientRect(), w = Math.min(340, window.innerWidth - 24);
    POP.style.width = w + 'px';
    POP.style.left = Math.max(12, Math.min(window.innerWidth - w - 12, r.left + window.scrollX)) + 'px';
    POP.style.top = (r.bottom + window.scrollY + 6) + 'px';
  }
  const hidePop = () => { POP.hidden = true; popFor = null; };
  const refSel = '.cref[data-k], .dot[data-k]';
  document.addEventListener('mouseover', (e) => { const el = e.target.closest(refSel); if (el && el !== popFor) showPop(el); else if (!el && popFor && !e.target.closest('.hkpop')) hidePop(); });
  document.addEventListener('focusin', (e) => { const el = e.target.closest(refSel); if (el) showPop(el); });
  document.addEventListener('click', (e) => { const el = e.target.closest(refSel); if (el) { e.stopPropagation(); popFor === el && !POP.hidden ? hidePop() : showPop(el); } else if (!e.target.closest('.hkpop')) hidePop(); }, true);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hidePop(); });

  function paintThumbs() {
    document.querySelectorAll('.thumb[data-names]').forEach((el) => {
      if (el.dataset.done) return;
      let names = []; try { names = JSON.parse(el.dataset.names); } catch (e) {}
      const m = names.map((n) => MEDIA[n]).find((x) => x && x.thumb_src);
      if (!m) return;
      el.dataset.done = '1';
      el.style.backgroundImage = `url("${m.thumb_src.replace(/"/g, '%22')}")`;
      el.textContent = '';
      if (m.video_id) el.classList.add('vid');
    });
  }

  const pc = (v) => v == null ? '–' : (v * 100).toFixed(v < 0.1 ? 1 : 0) + '%';
  const isVid = (x) => x && x.hook_rate != null && x.hook_rate >= 0.02;
  const med = (a) => { a = a.filter((x) => x != null).sort((x, y) => x - y); return a.length ? a[Math.floor(a.length / 2)] : null; };
  function hookStats() {
    const V = T.filter(isVid), w = V.filter((c) => WIN.has(c.verdict)), l = V.filter((c) => !WIN.has(c.verdict));
    const box = (lab2, a, b, f) => `<div class="kpi"><b>${f(med(a.map(b)))}</b><span>${lab2}</span></div>`;
    $('#hookkpis').innerHTML =
      box('hook rate, winners (median)', w, (c) => c.hook_rate, pc) + box('hook rate, non-winners', l, (c) => c.hook_rate, pc) +
      box('hold rate, winners', w, (c) => c.hold_rate, pc) + box('hold rate, non-winners', l, (c) => c.hold_rate, pc) +
      box('CPM, winners', w, (c) => c.cpm, (v) => v == null ? '–' : '$' + Math.round(v)) + box('CPM, non-winners', l, (c) => c.cpm, (v) => v == null ? '–' : '$' + Math.round(v));
  }
  function scatter(xk) {
    const V = T.filter(isVid).filter((c) => c[xk] != null && c.spend >= 500);
    const W = 900, H = 320, pl = 52, pr = 20, pt = 14, pb = 40;
    const xs = V.map((c) => c[xk]), xmax = Math.max(...xs) * 1.05, xmin = xk === 'cpm' ? Math.min(...xs) * 0.9 : 0;
    const ymax = Math.min(2.5, Math.max(1.6, ...V.map((c) => c.roas))), ymin = 0;
    const X = (v) => pl + (W - pl - pr) * (v - xmin) / (xmax - xmin), Y = (v) => pt + (H - pt - pb) * (1 - (Math.min(v, ymax) - ymin) / (ymax - ymin));
    const rmax = Math.max(...V.map((c) => c.spend));
    const col = { breakthrough: 'var(--gold2)', 'spend-winner': 'var(--silver1)', 'kpi-winner': 'var(--good)', loser: '#5b6478' };
    const fx = (v) => xk === 'cpm' ? '$' + Math.round(v) : pc(v);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${xk} vs ROAS">`;
    for (let i = 0; i <= 4; i++) { const v = xmin + (xmax - xmin) * i / 4, x = X(v); s += `<line class="grid" x1="${x}" x2="${x}" y1="${pt}" y2="${H - pb}"/><text x="${x}" y="${H - pb + 16}" text-anchor="middle">${fx(v)}</text>`; }
    [0.5, 1, 1.5, 2].filter((v) => v <= ymax).forEach((v) => { s += `<line class="grid" x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${pl - 6}" y="${Y(v) + 4}" text-anchor="end">${v.toFixed(1)}</text>`; });
    s += `<line class="kpi-line" x1="${pl}" x2="${W - pr}" y1="${Y(BAR)}" y2="${Y(BAR)}"/>`;
    s += `<text x="${(W + pl) / 2}" y="${H - 6}" text-anchor="middle">${{ hook_rate: 'Hook rate', hold_rate: 'Hold rate', cpm: 'CPM' }[xk]} →</text><text x="14" y="${pt + 10}">ROAS</text>`;
    V.slice().sort((a, b) => b.spend - a.spend).forEach((c) => {
      s += `<circle class="sc" cx="${X(c[xk])}" cy="${Y(c.roas)}" r="${4 + 16 * Math.sqrt(c.spend / rmax)}" fill="${col[c.verdict] || '#5b6478'}"><title>${esc(c.key)}: ${fx(c[xk])}, ${rx(c.roas)} ROAS, ${money(c.spend)} (${esc(lab('verdict', c.verdict))})</title></circle>`;
    });
    $('#scatter').innerHTML = s + '</svg>';
    // simple correlation, spend weighted
    const sw = V.reduce((a, c) => a + c.spend, 0), mx = V.reduce((a, c) => a + c.spend * c[xk], 0) / sw, my = V.reduce((a, c) => a + c.spend * c.roas, 0) / sw;
    let sxy = 0, sxx = 0, syy = 0; V.forEach((c) => { const dx = c[xk] - mx, dy = c.roas - my; sxy += c.spend * dx * dy; sxx += c.spend * dx * dx; syy += c.spend * dy * dy; });
    const r = sxy / Math.sqrt(sxx * syy);
    const word = Math.abs(r) < 0.15 ? 'no real link' : Math.abs(r) < 0.35 ? (r > 0 ? 'a weak positive link' : 'a weak negative link') : (r > 0 ? 'a clear positive link' : 'a clear negative link');
    $('#scnote').textContent = `${V.length} video concepts with $500+. Bubble size = spend, color = verdict, dashed line = ${BAR} ROAS. Spend-weighted correlation with ROAS: ${r.toFixed(2)}, ${word}.`;
  }
  document.querySelectorAll('#scseg button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('#scseg button').forEach((x) => x.setAttribute('aria-pressed', x === b)); scatter(b.dataset.x);
  }));
  let HSORT = 'spend', HALL = false;
  function hookTable() {
    const rows = [];
    C.forEach((c) => (c.hooks || []).forEach((h) => { if (h.spend >= 300 && isVid(h)) rows.push(Object.assign({ key: c.key, verdict: c.verdict, format: c.format }, h)); }));
    rows.sort((a, b) => (b[HSORT] == null) - (a[HSORT] == null) || (b[HSORT] || 0) - (a[HSORT] || 0));
    const show = HALL ? rows : rows.slice(0, 25);
    const meter = (v, m) => `<span class="meter"><i style="width:${Math.min(100, 100 * (v || 0) / m)}%"></i></span>`;
    const cols = [['key', 'Concept'], ['name', 'Hook: opening frame and first words'], ['spend', 'Spend'], ['hook_rate', 'Hook rate'], ['hold_rate', 'Hold rate'], ['tp_rate', 'ThruPlay rate'], ['cpm', 'CPM'], ['roas', 'ROAS'], ['pur', 'Sales']];
    $('#hooktbl').innerHTML = `<thead><tr>${cols.map(([k, l]) => `<th data-k="${k}" class="${['key', 'name'].includes(k) ? '' : 'n'}"${k === HSORT ? ' aria-sort="descending"' : ''}>${l}</th>`).join('')}</tr></thead><tbody>` +
      show.map((h) => `<tr><td class="k">${refBtn(h.key)}</td><td class="hkcell">${hookCell(h.name)}</td><td class="n">${money(h.spend)}</td><td class="n">${pc(h.hook_rate)}${meter(h.hook_rate, 0.7)}</td><td class="n">${pc(h.hold_rate)}${meter(h.hold_rate, 0.7)}</td><td class="n">${pc(h.tp_rate)}</td><td class="n">${h.cpm ? '$' + Math.round(h.cpm) : '–'}</td><td class="n ${roasCls(h.roas)}">${rx(h.roas)}</td><td class="n">${h.pur}</td></tr>`).join('') + '</tbody>';
    $('#hookmore').hidden = HALL || rows.length <= 25; $('#hookmore').textContent = `Show all ${rows.length}`;
    document.querySelectorAll('#hooktbl th').forEach((th) => th.addEventListener('click', () => { if (['key', 'name'].includes(th.dataset.k)) return; HSORT = th.dataset.k; hookTable(); }));
  }
  $('#hookmore').addEventListener('click', () => { HALL = true; hookTable(); });

  function hookTests() {
    const tests = C.filter((c) => c.hooks && c.hooks.filter((h) => h.spend >= 300).length >= 2 && c.spend >= 3000).slice(0, 14);
    const col = (r) => r >= BAR ? 'var(--work)' : r >= 1 ? 'var(--meh)' : 'var(--loss)';
    $('#hooktests').innerHTML = tests.map((c) => {
      const hs = c.hooks.filter((h) => h.spend >= 50), tot = hs.reduce((a, h) => a + h.spend, 0);
      const best = hs.filter((h) => h.spend >= 300).sort((a, b) => b.roas - a.roas)[0];
      return `<div class="ht"><div class="id">${esc(c.key)}<small>${money(c.spend)} · best: ${esc(best.name.length > 26 ? best.name.slice(0, 24) + "…" : best.name)} at ${rx(best.roas)}</small></div>
        <div class="htbar">${hs.map((h) => `<span style="flex:${h.spend / tot};background:${col(h.roas)}" title="${esc(h.name)}: ${money(h.spend)} at ${rx(h.roas)} ROAS, ${h.pur} sales${isVid(h) ? ', hook ' + pc(h.hook_rate) + ', hold ' + pc(h.hold_rate) : ''}">${h.spend / tot > 0.12 ? esc(h.name) + ' ' + rx(h.roas) : ''}</span>`).join('')}</div>
        <div class="htcards">${hs.filter((h) => h.spend >= 300).map((h) => `<div class="htc"><div class="htc-h"><b>${esc(h.name)}</b> <span class="${roasCls(h.roas)}">${rx(h.roas)}</span> · ${money(h.spend)}</div>${hookCell(h.name)}</div>`).join('')}</div></div>`;
    }).join('') || '<p class="sub">No concept has two hooks with $300+ yet.</p>';
  }

  function words() {
    const W = D.words; if (!W) { $('#words').hidden = true; return; }
    const b = W.base, pct = (v) => Math.round(v * 100) + '%';
    const NICE = { off: '"% OFF" (56% off, Black Friday)', "i'm": '"I\'m" (first-person story)', 'aint he cute': 'aint he cute (kitten opener)', 'screaming your name': 'Get Her Screaming Your Name (headline)', 'ignite her desire': 'Ignite Her Desire (headline)', 'semen improvement protocol': 'The 5-in-1 Semen Improvement Protocol (headline)', 'accidentally': '"I accidentally…" (taboo story)', 'every year': '"Volume got worse every year…"', 'l citrulline': 'L-citrulline', 'lumeo eros gummies': 'Lumeo Eros Gummies', 'lumeo eros': 'Lumeo Eros', 'lumeo': 'Lumeo (brand named in the copy)' };
    $('#wordsub').innerHTML = `We read the primary text and headlines of one live ad per tested concept in Ads Manager (${b.n} of ${b.n + 1}; one page would not load). Across all of them ${b.wins} of ${b.n} won (${pct(b.hit)}) at ${rx(b.roas)} ROAS. A phrase is listed when it sits on 6+ tested concepts and 2+ different texts (3+ for single words). Bar = share of those concepts that won; the line is the ${pct(b.hit)} average. Only ${W.variant_count} different texts cover ${b.n} concepts, so the copy is a weak signal next to the creative. Confidence: Supported for the pattern, My read on cause.`;
    const row = (r) => `<div class="wr"><div class="wg">${esc(NICE[r.g] || r.g)}</div>
      <div class="wbar"><i style="width:${Math.max(2, r.hit * 100)}%" class="${r.hit > b.hit ? 'up' : 'dn'}"></i><s style="left:${b.hit * 100}%"></s></div>
      <div class="wn">${r.wins} of ${r.n} won · ${money(r.spend)} · <span class="${roasCls(r.roas)}">${rx(r.roas)}</span> · ${r.variants} texts</div></div>`;
    $('#wgood').innerHTML = W.good.map(row).join('');
    $('#wbad').innerHTML = W.bad.map(row).join('');
    $('#wvar').innerHTML = `<thead><tr><th>Opening line</th><th class="n">Concepts</th><th class="n">Won</th><th class="n">Spend</th><th class="n">ROAS</th><th>Biggest concepts on it</th></tr></thead><tbody>` +
      W.variants.map((v) => `<tr><td class="wo">${esc(v.open)}${v.more.length ? `<small>+ ${v.more.length} more text option${v.more.length > 1 ? 's' : ''}: ${esc(v.more[0])}…</small>` : ''}</td><td class="n">${v.n}</td><td class="n">${v.wins}</td><td class="n">${money(v.spend)}</td><td class="n ${roasCls(v.roas)}">${rx(v.roas)}</td><td class="k">${v.keys.map(esc).join(', ')}</td></tr>`).join('') + '</tbody>';
  }

  let LIMIT = 40;
  // Lander split (Santi, 6 Dec): same number run to 2+ pages, page code at the end of the ad name. Built by build.py lander_split().
  const lname = (code) => code === 'none' ? 'No code' : code;
  function landerRows(c) {
    return (c.landers || []).map((l) => `<tr><td>${esc(lname(l.code))}</td><td class="n">${money(l.spend)}</td><td class="n ${roasCls(l.roas)}">${rx(l.roas)}</td><td class="n">${l.pur}</td><td class="n">${l.ads}</td></tr>`).join('');
  }
  function landerTests() {
    const tests = C.filter((c) => c.landers && c.landers.length >= 2).sort((a, b) => b.last.localeCompare(a.last) || b.spend - a.spend).slice(0, 20);
    const col = (r) => r >= BAR ? 'var(--work)' : r >= 1 ? 'var(--meh)' : 'var(--loss)';
    $('#landertests').innerHTML = tests.map((c) => {
      const tot = c.landers.reduce((a, l) => a + l.spend, 0);
      return `<div class="ht"><div class="id">${esc(c.key)}<small>${money(c.spend)} · ${esc(lab('verdict', c.verdict))} · live ${dshort(c.first)} to ${dshort(c.last)}</small></div>
        <div class="htbar">${c.landers.map((l) => `<span style="flex:${l.spend / tot};background:${col(l.roas)}" title="${esc(lname(l.code))}: ${money(l.spend)} at ${rx(l.roas)} ROAS, ${l.pur} sales, ${l.ads} ads">${l.spend / tot > 0.12 ? esc(lname(l.code)) + ' ' + rx(l.roas) : ''}</span>`).join('')}</div>
        <table><thead><tr><th>Page</th><th class="n">Spend</th><th class="n">ROAS</th><th class="n">Sales</th><th class="n">Ads</th></tr></thead><tbody>${landerRows(c)}</tbody></table></div>`;
    }).join('') || '<p class="sub">No creative has run to two pages yet.</p>';
  }

  function setupAll() {
    const opt = (id, dim, vals) => { $(id).innerHTML = `<option value="">${{ avatar: 'All avatars', angle: 'All angles', family: 'Static and video', verdict: 'All verdicts' }[dim]}</option>` + vals.map((v) => `<option value="${esc(v)}">${esc(lab(dim, v))}</option>`).join(''); };
    opt('#fAvatar', 'avatar', group('avatar').map((r) => r.k));
    opt('#fAngle', 'angle', group('angle').map((r) => r.k));
    opt('#fFamily', 'family', group('family').map((r) => r.k));
    opt('#fVerdict', 'verdict', ['breakthrough', 'spend-winner', 'kpi-winner', 'loser', 'untested']);
    opt('#fWeek', 'verdict', ['breakthrough', 'spend-winner', 'kpi-winner', 'loser', 'untested']);
    $('#fWeek').options[0].textContent = 'Any last week';
    ['#q', '#fAvatar', '#fAngle', '#fFamily', '#fVerdict', '#fWeek'].forEach((s) => $(s).addEventListener('input', () => { LIMIT = 40; allTable(); }));
    $('#more').addEventListener('click', () => { LIMIT += 60; allTable(); });
    allTable();
  }
  function allTable() {
    const q = $('#q').value.trim().toLowerCase(), fa = $('#fAvatar').value, fg = $('#fAngle').value, ff = $('#fFamily').value, fv = $('#fVerdict').value, fw = $('#fWeek').value;
    const rows = C.filter((c) => (!fa || c.avatar === fa) && (!fg || c.angle === fg) && (!ff || c.family === ff) && (!fv || c.verdict === fv) && (!fw || c.week_verdict === fw) &&
      (!q || [c.key, c.desc, c.concept, c.cs, c.editor, ...(c.top_ads || [])].join(' ').toLowerCase().includes(q)));
    const sp = rows.reduce((a, c) => a + c.spend, 0);
    $('#allsub').textContent = `${rows.length} concepts · ${money(sp)} spend.`;
    const tag = (dim, v, cf) => `<span class="tag${v === 'untagged' ? ' untagged' : ''}"${cf ? ` title="Tagged from the ad copy, confidence ${cf}"` : ''}>${esc(lab(dim, v))}${cf ? `<sup class="cf cf-${cf}">${cf[0]}</sup>` : ''}</span>`;
    $('#alltbl').innerHTML = `<thead><tr><th>Concept</th><th>Verdict (all time)</th><th>Last week</th><th>Tags</th><th class="n">Spend</th><th class="n">ROAS</th><th class="n">Sales</th><th>Run</th><th>Live</th></tr></thead><tbody>` +
      rows.slice(0, LIMIT).map((c) => `<tr><td class="k">${esc(c.key)}${c.landers ? `<small class="lsplit">${c.landers.map((l) => esc(lname(l.code)) + ' ' + rx(l.roas)).join(' · ')}</small>` : ''}</td><td>${pill(c.verdict)}</td><td>${c.week_verdict ? pill(c.week_verdict) : ''}</td><td>${tag('avatar', c.avatar, (c.tag_conf_on || []).includes('avatar') && c.tag_conf)}${tag('angle', c.angle, (c.tag_conf_on || []).includes('angle') && c.tag_conf)}${tag('format', c.format)}</td>
        <td class="n">${money(c.spend)}</td><td class="n ${roasCls(c.roas)}">${rx(c.roas)}</td><td class="n">${c.purchases}</td><td>${c.spend >= MIN ? esc(runText(c)[0]) : ''}</td><td>${dshort(c.first)} to ${dshort(c.last)}</td></tr>`).join('') + '</tbody>';
    $('#more').hidden = rows.length <= LIMIT;
  }

  // Section 7: what the downloaded ads show and say (creative.json, built by tools/ads/build_creative.py).
  let CR, CRI = {}, CRLIM = 30;
  function creative(d) {
    CR = d; d.rows.forEach((r) => (CRI[r.key] = r));
    const n = d.counts;
    $('#crkpis').innerHTML = [[n.tested, 'tested ads reviewed'], [n.videos, 'videos'], [n.images, 'images'], [n.transcribed, 'videos transcribed'], [n.with_speech, 'with speech'], [n.winners, 'winners among them']]
      .map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join('');
    $('#crseg').innerHTML = d.groups.map((g, i) => `<button class="btn sm" aria-pressed="${i === 0}" data-g="${i}">${esc(g.name)}</button>`).join('');
    document.querySelectorAll('#crseg button').forEach((b) => b.addEventListener('click', () => {
      document.querySelectorAll('#crseg button').forEach((x) => x.setAttribute('aria-pressed', x === b)); crGroup(+b.dataset.g);
    }));
    crGroup(0);
    ['#crq', '#crmedia', '#crwin'].forEach((s) => $(s).addEventListener('input', () => { CRLIM = 30; crTable(); }));
    $('#crmore').addEventListener('click', () => { CRLIM = 1e9; crTable(); });
    crTable();
  }
  function crGroup(i) {
    const g = CR.groups[i];
    let h = `<div class="drow head"><span>${esc(g.name)}</span><span>Ads (${g.wins} of ${g.n} won)</span><span class="n">Hit rate</span><span class="n">Spend</span><span class="n roas">ROAS</span></div>`;
    g.rows.forEach((r) => {
      const odds = r.p == null ? '' : ` · odds of chance ${r.p < 0.001 ? '<0.001' : r.p.toFixed(3)}`;
      h += `<div class="drow"><div class="nm"><b>${esc(r.label)}</b><small>${r.wins} of ${r.n} won${odds}</small></div>
        <div class="dots">${r.keys.map((k) => { const c = CRI[k]; return `<i class="dot d-${c.verdict}" data-k="${esc(k)}" tabindex="0" role="button" aria-label="${esc(k)}: ${esc(c.seen)}" title="${esc(k)}: ${esc(c.seen)} · ${money(c.spend)} at ${rx(c.roas)} ROAS"></i>`; }).join('')}</div>
        <div class="n hr">${Math.round(100 * r.wins / r.n)}%<i style="width:${Math.max(2, 100 * r.wins / r.n)}%"></i></div>
        <div class="n">${money(r.spend)}</div><div class="n roas ${roasCls(r.roas)}">${rx(r.roas)}</div></div>`;
    });
    $('#crrows').innerHTML = h;
  }
  function crTable() {
    const q = $('#crq').value.trim().toLowerCase(), fm = $('#crmedia').value, fw = $('#crwin').value;
    const rows = CR.rows.filter((r) => (!fm || r.media === fm) && (!fw || (fw === 'win') === r.win) &&
      (!q || [r.key, r.seen, r.said, r.style_group, r.hook_group, r.style_label].join(' ').toLowerCase().includes(q)));
    $('#crtbl').innerHTML = `<thead><tr><th>Concept</th><th>Verdict</th><th>What's on screen</th><th>First words spoken</th><th class="n">Spend</th><th class="n">ROAS</th></tr></thead><tbody>` +
      rows.slice(0, CRLIM).map((r) => `<tr><td class="k">${conceptThumb(r.key)}${refBtn(r.key)}<br><small class="muted">${r.media === 'video' ? 'Video' + (r.dur ? ', ' + Math.round(r.dur) + 's' : '') : 'Image'}</small></td><td>${pill(r.verdict)}</td>
        <td><span class="tag">${esc(r.style_label || r.style_group)}</span><span class="tag">${esc(r.hook_group)}</span>${r.pack ? '<span class="tag">Pack shown</span>' : ''}<br><small>${esc(r.seen)}</small></td>
        <td><small${r.said ? ` title="${esc(r.said)}"` : ''}>${r.first ? '“' + esc(r.first) + '”' : ''}</small></td>
        <td class="n">${money(r.spend)}</td><td class="n ${roasCls(r.roas)}">${rx(r.roas)}</td></tr>`).join('') + '</tbody>';
    $('#crmore').hidden = rows.length <= CRLIM;
  }

  function how() {
    const r = D.rules, sh = Math.round(r.share * 100), g = Math.round(r.growth * 100);
    $('#howbox').innerHTML = `
      <p><b>Data.</b> VFO account only (Lumeo moved in on 22 Sep 2026). Daily spend, revenue and purchases per ad come from the scorecards' daily Meta pull and are rebuilt into <code>lab.json</code> (see the date at the top). Revenue is what Meta reports. The two dead accounts (old Lumeo and Lumeo 2.0) are left out; their frozen numbers live in the <a href="all.html">all-accounts archive</a>.</p>
      <p><b>Concept.</b> One creative idea, usually one DCT number, with all its hooks, versions and copies together. Tested = $${r.min_test}+ lifetime.</p>
      <p><b>Verdicts</b> (team rules, measured against the whole VFO account). <b>Breakthrough</b>: some Monday week at ${sh}%+ of account spend and ${r.bar}+ ROAS while the account spent ${g}%+ more than the week before the concept launched. <b>Spend winner</b>: reached ${sh}% of account spend without that. <b>KPI winner</b>: never reached ${sh}%, lifetime ROAS ${r.bar}+ with ${r.kpi_min_purchases}+ sales. <b>Did not win</b>: the rest. A week only counts toward share at $${r.min_week}+.</p>
      <p><b>How long it worked.</b> A working week = $${r.work_min}+ spend at ${r.bar}+ ROAS. Still working = the latest week${D.last_week_partial ? ' (or the one before, since this week is partial)' : ''} is a working week. Stopped working = it kept spending $${r.work_min}+ a week after its last working week, below KPI. Spend pulled = it went quiet without a losing stretch. A concept can be "Did not win" on lifetime ROAS and still have had working weeks.</p>
      <p><b>Tags.</b> Avatar, angle and format come from hand tags, ClickUp, the Brief Queue and ad set name codes, in that order; keyword matches fill some gaps (marked as my read in each concept's details). On 29 Nov the remaining gaps were filled from each ad's primary text and headline, read in Ads Manager; those tags carry a letter in the table: H high (copy is unique and says one thing), M medium (points one way but shared or mixed), L low (the ad runs the shared default text, so the creative may say something else). Hook rate and hold rate come from the same daily pull (3-second views, ThruPlays, impressions). Static vs video uses Meta's own video flag when the format tag was only a guess. Taxonomy follows the avatar and angle docs in the project (1_Lumeo_Avatars_v4, 20_Lumeo_Angles_v3).</p>
      <p><b>What the ads show and say</b> (section 7). Every tested ad was downloaded from Ads Manager on 29 Nov 2026 (view only), frames from each video and every image were looked at by eye, and the videos were transcribed with faster-whisper (small.en). Tags live in <code>tools/ads/creative_tags.json</code>, transcripts in <code>tools/ads/creative_transcripts.json</code>, and <code>tools/ads/build_creative.py</code> joins them to the verdicts above into <code>creative.json</code>. It runs in the daily rebuild, so section 7's verdicts, spend and ROAS stay current. The tags themselves are a one-time read, so concepts launched after 29 Nov show up there only once someone downloads and tags them.</p>
      <p><b>Same creative, different page.</b> One ClickUp task and one number per creative. When it runs to more than one page, the 2nd ad set keeps the ClickUp name with the last part changed to the page (SL). The page comes from the ad set name (that part, the <code>URL-</code> slot, or the code after the number on older sets like <code>DCT#332 (PDP)</code>), else the ad name. Ad set names come from the Meta pull on the 1st and 15th. Spend still adds up by number for the verdict and hit rate, the code only splits it.</p>
      <p><b>Hooks as a picture and in words.</b> Every hook (one ad name: H1, H2, V1…) with $50+ in a tested concept gets its opening frame (1 second in) and its opening words: what is said in the first 3 seconds (faster-whisper on the first 8 seconds) and what is written on the frame (rapidocr, with the text printed on the pack left out). Statics also show what the picture shows and the headline they ran. <code>tools/ads/hook_media.py</code> keeps these in <code>hooks.json</code> and <code>thumbs/</code>. It runs in the daily rebuild and only works on hooks it has not seen, using the ad media links from the scorecards. The first 225 came from the ads downloaded on 29 Nov. Hover, focus or tap any #number in the text to see that concept's top hook.</p>
      <p><b>Thumbnails</b> in the run strips come from the scorecards' ad previews where no frame is saved yet.</p>`;
  }
})();
