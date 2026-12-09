/* IPL Auction Room: UI layer. Engine is AuctionCore (core.js); data is DATA (data.json). */
(function () {
  'use strict';
  const D = DATA, AC = AuctionCore;
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const clip = (x, a, b) => Math.max(a, Math.min(b, x));
  const now = () => performance.now();

  // ------------------------------------------------------------------ teams: names + colour codes (c1/c2 = crest colours, hi = accent on the dark hall)
  const TM = {
    CSK: { name: 'Chennai Super Kings', city: 'Chennai', c1: '#F9CD05', c2: '#1F4E9C', hi: '#F9CD05', pat: 'diag' },
    DC: { name: 'Delhi Capitals', city: 'Delhi', c1: '#17479E', c2: '#EF1B23', hi: '#4C8DF0', pat: 'split' },
    GT: { name: 'Gujarat Titans', city: 'Ahmedabad', c1: '#1C2C5B', c2: '#C8A55A', hi: '#C8A55A', pat: 'top' },
    KKR: { name: 'Kolkata Knight Riders', city: 'Kolkata', c1: '#3A225D', c2: '#D4AF37', hi: '#B58CF0', pat: 'band' },
    LSG: { name: 'Lucknow Super Giants', city: 'Lucknow', c1: '#00A6D6', c2: '#F58220', hi: '#16B8E8', pat: 'chev' },
    MI: { name: 'Mumbai Indians', city: 'Mumbai', c1: '#004BA0', c2: '#D1AB3E', hi: '#3F8FE8', pat: 'ring' },
    PBKS: { name: 'Punjab Kings', city: 'Mohali', c1: '#D71920', c2: '#DCDDDF', hi: '#EE3A41', pat: 'diag' },
    RCB: { name: 'Royal Challengers Bengaluru', city: 'Bengaluru', c1: '#D4213D', c2: '#2B2A29', hi: '#F0455F', pat: 'split' },
    RR: { name: 'Rajasthan Royals', city: 'Jaipur', c1: '#EA1A85', c2: '#254AA5', hi: '#F64AA2', pat: 'band' },
    SRH: { name: 'Sunrisers Hyderabad', city: 'Hyderabad', c1: '#FF822A', c2: '#111111', hi: '#FF822A', pat: 'chev' }
  };
  const tm = tid => TM[tid] || { name: tid, city: '', c1: '#556', c2: '#99a', hi: '#99a', pat: 'band' };
  function lum(h) { const n = parseInt(h.slice(1), 16), f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(n >> 16 & 255) + .7152 * f(n >> 8 & 255) + .0722 * f(n & 255); }
  const inkOn = h => lum(h) > 0.32 ? '#10131C' : '#FFFFFF';

  // Default crests are original monograms. Official logos are not bundled; the player can load their own files (see importLogos).
  function crest(tid, size) {
    if (LOGOS[tid]) { const z = size || 34; return `<img class="crest logo" src="${LOGOS[tid]}" alt="${esc(tm(tid).name)} logo" style="height:${z}px;width:auto;max-width:${Math.round(z * 1.5)}px">`; }
    const t = tm(tid), s = size || 34, id = 'cp' + tid, sh = 'M6 4H42V30C42 42 32 50 24 54C16 50 6 42 6 30Z';
    const P = {
      diag: `<polygon points="0,42 48,10 48,24 0,56" fill="${t.c2}"/>`,
      split: `<rect x="24" y="0" width="24" height="60" fill="${t.c2}"/>`,
      top: `<rect x="0" y="0" width="48" height="15" fill="${t.c2}"/>`,
      band: `<rect x="0" y="38" width="48" height="8" fill="${t.c2}"/>`,
      chev: `<polygon points="0,36 24,48 48,36 48,44 24,56 0,44" fill="${t.c2}"/>`,
      ring: `<circle cx="24" cy="29" r="15" fill="none" stroke="${t.c2}" stroke-width="3"/>`
    }[t.pat] || '';
    const fill = inkOn(t.c1), out = fill === '#FFFFFF' ? '#0b0e16' : '#FFFFFF', fs = tid.length > 3 ? 12 : 15;
    return `<svg class="crest" viewBox="0 0 48 58" width="${s}" height="${Math.round(s * 58 / 48)}" role="img" aria-label="${esc(tm(tid).name)} crest"><defs><clipPath id="${id}"><path d="${sh}"/></clipPath></defs><path d="${sh}" fill="${t.c1}"/><g clip-path="url(#${id})">${P}</g><path d="${sh}" fill="none" stroke="${t.c2}" stroke-width="2.5"/><text x="24" y="31" text-anchor="middle" dominant-baseline="middle" font-family="Barlow Condensed,Arial Narrow,sans-serif" font-weight="800" font-size="${fs}" fill="${fill}" stroke="${out}" stroke-width="2.4" paint-order="stroke" stroke-linejoin="round">${esc(tid)}</text></svg>`;
  }
  function themeVars(tid) { const t = tm(tid); return `--c1:${t.hi};--c2:${t.c2}`; }
  function setAccent(tid) { const r = document.documentElement.style, c = tid ? tm(tid).hi : '#F5C453'; r.setProperty('--tc', c); r.setProperty('--tc-ink', inkOn(c)); }

  // ------------------------------------------------------------------ formatting
  const fmtL = l => l < 100 ? '₹' + l + ' L' : '₹' + (+(l / 100).toFixed(2)) + ' cr';
  const fmtCr = l => '₹' + (l / 100).toFixed(2) + ' cr';
  const SETN = { M: 'Marquee', BA: 'Batters', AL: 'All-rounders', WK: 'Wicketkeepers', FA: 'Fast bowlers', SP: 'Spinners', UBA: 'Uncapped batters', UAL: 'Uncapped all-rounders', UWK: 'Uncapped keepers', UFA: 'Uncapped fast bowlers', USP: 'Uncapped spinners', ADD: 'Late additions' };
  function setLabel(code) { const m = /^([A-Z]+)(\d+)?$/.exec(code || ''); if (!m) return code || ''; return (SETN[m[1]] || m[1]) + (m[2] ? ' · set ' + m[2] : ''); }
  function phaseLabel(ph) { if (ph === 'main') return 'Main sets'; const m = /^([a-z]+)-(\d+)$/.exec(ph); return m ? m[1][0].toUpperCase() + m[1].slice(1) + ' round ' + m[2] : ph; }
  const roleName = p => p.spec === 'wicketkeeper' ? 'Wicketkeeper' : p.spec === 'all-rounder' ? 'All-rounder' : p.spec === 'bowler' ? 'Bowler' : p.spec === 'batter' ? 'Batter' : (p.listed || p.role);
  function sigmaAt(a) { const pts = D.sigmaPts, x = Math.log(Math.max(a, 1e-3)), Pp = pts.map(([m, s]) => [Math.log(m), s]); if (x <= Pp[0][0]) return Pp[0][1]; if (x >= Pp[Pp.length - 1][0]) return Pp[Pp.length - 1][1]; for (let i = 0; i < Pp.length - 1; i++) { const [x0, s0] = Pp[i], [x1, s1] = Pp[i + 1]; if (x >= x0 && x <= x1) return s0 + (s1 - s0) * (x - x0) / (x1 - x0); } }
  const ls = { get(k, d) { try { const v = localStorage.getItem('iplroom.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } }, set(k, v) { try { localStorage.setItem('iplroom.' + k, JSON.stringify(v)); } catch (e) { } } };
  const LOGOS = ls.get('logos', {});   // team id -> data URL, supplied by the player; never shipped with the page
  function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.remove('hidden'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add('hidden'), 2600); }

  // ------------------------------------------------------------------ state
  let A = null;
  const S = {
    mode: 'start', team: ls.get('team', null), window: ls.get('window', 10), skip: ls.get('skip', 75), hints: ls.get('hints', true), seed: String(1000 + Math.floor(Math.random() * 9000)),
    stars: new Set(ls.get('stars', [])), tab: 'next', poolQ: '', poolF: 'all', sales: [], feed: [], skipped: 0, passed: false, fast: false, paused: false, autoMax: null, autoOn: false,
    deadline: 0, remAtPause: 0, botT: null, tickT: null, nextT: null, tok: 0, simAll: false, simArm: false, lotCount: 0
  };
  if (!TM[S.team]) S.team = null;
  const show = id => { for (const x of ['start', 'room', 'end']) $('#' + x).classList.toggle('hidden', x !== id); document.body.classList.toggle('onstart', id === 'start'); window.scrollTo(0, 0); };


  // ------------------------------------------------------------------ player-supplied team logos
  const ALIAS = { CSK: ['chennai', 'superkings'], DC: ['delhi', 'capitals'], GT: ['gujarat', 'titans'], KKR: ['kolkata', 'knightriders'], LSG: ['lucknow', 'supergiants'], MI: ['mumbai', 'indians'], PBKS: ['punjab', 'kingsxi'], RCB: ['bangalore', 'bengaluru', 'royalchallengers'], RR: ['rajasthan', 'royals'], SRH: ['sunrisers', 'hyderabad'] };
  function matchTeam(fn) {
    const n = fn.replace(/\.[^.]+$/, '').toLowerCase(), flat = n.replace(/[^a-z0-9]/g, ''), tok = n.split(/[^a-z0-9]+/).filter(Boolean);
    for (const t of D.teams) if (tok.includes(t.id.toLowerCase())) return t.id;
    for (const t of D.teams) if ((ALIAS[t.id] || []).some(a => flat.includes(a))) return t.id;
    return null;
  }
  function shrink(file) {
    return new Promise((res, rej) => {
      const url = URL.createObjectURL(file), im = new Image();
      im.onload = () => { const iw = im.naturalWidth || 192, ih = im.naturalHeight || 192, k = Math.min(1, 192 / Math.max(iw, ih)), w = Math.max(1, Math.round(iw * k)), h = Math.max(1, Math.round(ih * k)), c = document.createElement('canvas'); c.width = w; c.height = h; c.getContext('2d').drawImage(im, 0, 0, w, h); URL.revokeObjectURL(url); res(c.toDataURL('image/png')); };
      im.onerror = () => { URL.revokeObjectURL(url); rej(new Error('unreadable')); };
      im.src = url;
    });
  }
  async function importLogos(files, forced) {
    let ok = 0; const miss = [];
    for (const f of files) {
      const tid = forced || matchTeam(f.name);
      if (!tid) { miss.push(f.name); continue; }
      try { LOGOS[tid] = await shrink(f); ok++; } catch (e) { miss.push(f.name); }
    }
    ls.set('logos', LOGOS); if (S.mode === 'start') renderStart();
    toast(ok ? ok + ' logo' + (ok > 1 ? 's' : '') + ' loaded' + (miss.length ? '; no team matched ' + miss.slice(0, 2).join(', ') + (miss.length > 2 ? '…' : '') : '') : (miss.length ? 'No team matched ' + miss.slice(0, 2).join(', ') + '. Name files like CSK.png.' : 'Nothing loaded'));
  }

  // ------------------------------------------------------------------ start screen
  function renderStart() {
    const f = D.format, rounds = f.rounds.map(r => `<span class="chip gold">${esc(phaseLabel(r.name))} · ${r.per_team} each${r.fill_floor ? ' · fill-up' : ''}</span>`).join('');
    const cards = D.teams.map(t => {
      const m = tm(t.id), sel = S.team === t.id;
      return `<button class="tcard" style="${themeVars(t.id)}" data-team="${t.id}" aria-pressed="${sel}"><div class="top">${crest(t.id, 44)}<div style="min-width:0"><div class="mute" style="font-size:11.5px;letter-spacing:.08em;text-transform:uppercase">${esc(m.city)}</div></div></div><div class="nm">${esc(m.name)}</div><div class="meta"><div><b>${fmtCr(t.purse)}</b>purse</div><div><b>${t.vac}</b>open slots</div><div><b>${t.osl}</b>overseas slots</div><div><b>${t.squad.length}</b>retained</div></div></button>`;
    }).join('');
    const spec = `<button class="tcard spec" style="--c1:#99A3C0;--c2:#32415F" data-team="" aria-pressed="${!S.team}"><div class="nm">Just watch</div><div class="mute" style="margin-top:8px;font-size:12.5px">All ten teams are run by the CPU. Useful for seeing how the room behaves.</div></button>`;
    const lg = D.teams.map(t => `<label class="lgslot ${LOGOS[t.id] ? 'has' : ''}" title="Choose a logo image for ${esc(tm(t.id).name)}">${crest(t.id, 40)}<span>${esc(t.id)}</span><input type="file" class="lg-one" data-t="${t.id}" accept="image/*" hidden></label>`).join('');
    const nlg = Object.keys(LOGOS).length;
    const sk = [[0, 'Watch every lot'], [30, 'Skip below ₹30 L'], [75, 'Skip below ₹75 L'], [150, 'Skip below ₹1.5 cr'], [300, 'Skip below ₹3 cr']].map(([v, l]) => `<option value="${v}"${S.skip === v ? ' selected' : ''}>${l}</option>`).join('');
    const wn = [10, 15, 20, 30].map(v => `<option value="${v}"${S.window === v ? ' selected' : ''}>${v} seconds</option>`).join('');
    $('#start').innerHTML = `
      <div class="brand"><h1>IPL <span>Auction</span> Room</h1><span class="chip gold">${esc(f.kind)} auction ${esc(f.season)}</span></div>
      <p class="sub">You run one franchise against nine CPU teams. Each lot has a live clock that resets on every bid. The CPU teams price players with a statistical model, read each player's last five IPL seasons, sense how hot the room is, and hold money back when a better player is still to come in a later set. Click any player's name for his full record.</p>
      <h2 class="disp" style="font-size:22px;letter-spacing:.06em;text-transform:uppercase;color:var(--mu);margin:0 0 10px">Pick your franchise</h2>
      <div class="teamgrid">${cards}${spec}</div>
      <div class="opt logos"><label>Team logos <span class="mute" style="font-weight:400">${nlg ? nlg + ' of ' + D.teams.length + ' loaded' : 'using built-in crests'}</span></label><div class="lgrow">${lg}</div><div class="row2"><label class="btn ghost">Add logo files<input type="file" id="lg-multi" accept="image/*" multiple hidden></label>${nlg ? '<button class="btn ghost" id="lg-clear" type="button">Reset to built-in crests</button>' : ''}</div><div class="help">Official franchise logos are trademarks, so they are not bundled. If you have the image files, pick them all at once and they are matched by file name (CSK.png, mi.svg, chennai-super-kings.jpg and so on), or click one team to set just that logo. They are resized and kept only in this browser.</div></div>
      <div class="opts">
        <div class="opt"><label for="o-win">Bid clock</label><select id="o-win">${wn}</select><div class="help">Starts at this value and resets to it after every bid. Going once at two thirds, going twice at five sixths.</div></div>
        <div class="opt"><label for="o-skip">Lots you don't care about</label><select id="o-skip">${sk}</select><div class="help">Lots whose model price is below this are sold in the background, unless you starred the player or cannot legally bid.</div></div>
        <div class="opt"><label for="o-seed">World number</label><div class="row2"><input type="text" id="o-seed" value="${esc(S.seed)}" inputmode="numeric" aria-label="World number" style="flex:1;min-width:0"><button class="btn ghost" id="o-new" type="button">New</button></div><div class="help">Same number, same player demand and CPU personalities. Change it for a different room.</div></div>
        <div class="opt"><label><input type="checkbox" id="o-hints" ${S.hints ? 'checked' : ''}> Show model hints</label><div class="help">Fair price range, sale chance and your squad needs on each lot. Turn off to play blind.</div></div>
      </div>
      <div class="startbar"><button class="btn primary" id="go" type="button">Enter the room</button><span class="mute" id="gohint"></span></div>
      <div class="opt" style="margin-top:22px"><label>Format used here</label>
        <div class="steps"><span class="mute" style="font-size:12.5px">Opening sets</span>${f.preset.map(c => `<span class="chip">${esc(c)}</span>`).join('')}</div>
        <div class="steps"><span class="mute" style="font-size:12.5px">Then nomination rounds</span>${rounds}</div>
        <div class="help">Each team nominates players from those still unsold or never called, and the combined list runs in catalogue order. Inside a set the real call order is not public, so it is shuffled. Squad ${D.rules.minSquad} to ${D.rules.maxSquad}, up to ${D.rules.maxOverseas} overseas.</div></div>
      <p class="note">The built-in crests are original monograms drawn for this game, not the official logos; team names and colour codes only identify the franchises, and the ratings on each card (0 to 99) are computed here from the player's IPL record, not taken from any video game. Prices come from a statistical model fitted on 2022 to 2025 auctions, so individual hype buys (an uncapped player going for ₹14 crore, say) are things the CPU teams cannot foresee. The increment ladder is inferred (₹5 L to ₹1 cr, ₹10 L to ₹2 cr, ₹20 L above).</p>`;
    $('#gohint').textContent = S.team ? 'You will bid for ' + tm(S.team).name + '.' : 'You will watch from the gallery.';
  }
  document.addEventListener('click', e => {
    const c = e.target.closest('[data-team]'); if (c && S.mode === 'start') { S.team = c.dataset.team || null; ls.set('team', S.team); renderStart(); return; }
    if (e.target.id === 'go') startGame();
    if (e.target.id === 'lg-clear') { for (const k of Object.keys(LOGOS)) delete LOGOS[k]; ls.set('logos', LOGOS); renderStart(); toast('Back to the built-in crests'); }
    if (e.target.id === 'o-new') { S.seed = String(1000 + Math.floor(Math.random() * 9000)); $('#o-seed').value = S.seed; }
  });
  document.addEventListener('change', e => {
    if (e.target.id === 'o-win') { S.window = +e.target.value; ls.set('window', S.window); }
    if (e.target.id === 'o-skip') { S.skip = +e.target.value; ls.set('skip', S.skip); }
    if (e.target.id === 'o-hints') { S.hints = e.target.checked; ls.set('hints', S.hints); }
    if (e.target.id === 'o-seed') S.seed = e.target.value.trim() || S.seed;
    if (e.target.id === 'lg-multi') { importLogos([...e.target.files]); e.target.value = ''; }
    if (e.target.classList && e.target.classList.contains('lg-one')) { importLogos([...e.target.files], e.target.dataset.t); e.target.value = ''; }
  });


  // ------------------------------------------------------------------ art: portrait, icons, track record, sound, effects
  const initials = n => { const w = String(n).replace(/[^A-Za-z\s-]/g, '').split(/[\s-]+/).filter(Boolean); return (w.length > 1 ? w[0][0] + w[w.length - 1][0] : (w[0] || '?').slice(0, 2)).toUpperCase(); };
  const ICON = {
    bat: '<path d="M15 2.8l6.2 6.2-10 10-4 .8-.8-4z" fill="currentColor"/><path d="M6.5 17.5L3 21" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
    ball: '<circle cx="12" cy="12" r="9" fill="currentColor"/><path d="M6.4 6.6c3.4 2.4 3.4 8.4 0 10.8M17.6 6.6c-3.4 2.4-3.4 8.4 0 10.8" stroke="#000" stroke-opacity=".45" stroke-width="1.5" fill="none"/>',
    glove: '<path d="M7 21v-5L5.2 10l1.6-.9L9 12V4.5h2V11V3.5h2V11V4.5h2V12l1.6-3 1.6.8L17.5 16v5z" fill="currentColor"/>',
    all: '<path d="M10 3l5 5-7 7-3 .6-.6-3z" fill="currentColor"/><circle cx="17" cy="17" r="4.6" fill="currentColor"/><path d="M15 14.4c1.4 1.6 1.4 4.6 0 6.2" stroke="#000" stroke-opacity=".45" stroke-width="1.2" fill="none"/>'
  };
  const iconFor = p => p.spec === 'wicketkeeper' ? 'glove' : p.role === 'allrounder' ? 'all' : p.role === 'bowler' ? 'ball' : 'bat';

  // Ratings 0 to 99, computed from the player's own IPL record (batting: strike rate and runs; bowling: economy and wickets; form: recent impact rank in this pool)
  const IMP = D.pool.map(q => q.form && q.form.rwImpact != null ? q.form.rwImpact : null).filter(x => x != null).sort((a, b) => a - b);
  const impRank = x => { if (!IMP.length) return .5; let i = 0; while (i < IMP.length && IMP[i] < x) i++; return i / IMP.length; };
  function ratings(p) {
    const st = p.st || {}, c = x => clip(x, 0, 1);
    const bat = (st.balls || 0) >= 60 ? Math.round(32 + 34 * c(((st.sr || 105) - 105) / 55) + 28 * c(Math.log10(1 + (st.runs || 0)) / 3.5)) : null;
    const bowl = (st.bb || 0) >= 60 && st.wk >= 3 ? Math.round(32 + 34 * c((10.2 - (st.econ || 10.2)) / 2.6) + 28 * c(Math.log10(1 + st.wk) / 2.1)) : null;
    const form = st.m && p.form && p.form.played ? Math.round(35 + 60 * impRank(p.form.rwImpact)) : null;
    const ovr = p.role === 'bowler' ? (bowl != null ? bowl : bat) : p.role === 'batter' ? (bat != null ? bat : bowl) : (bat != null && bowl != null ? Math.round((bat + bowl) / 2) : (bat != null ? bat : bowl));
    return { bat, bowl, form, ovr };
  }
  const tier = v => v >= 85 ? 't4' : v >= 72 ? 't3' : v >= 58 ? 't2' : 't1';
  function ratingsHTML(p) {
    const r = ratings(p);
    return `<div class="rts" aria-label="Ratings computed from IPL record">${[['BAT', r.bat], ['BOWL', r.bowl], ['FORM', r.form]].map(([k, v]) => `<div class="rt ${v == null ? 'na' : tier(v)}"><b>${k}</b><i style="--w:${v == null ? 0 : v}%"></i><em class="num">${v == null ? '–' : v}</em></div>`).join('')}</div>`;
  }
  function portrait(p) {
    return `<div class="portrait" id="portrait"><div class="stripes"></div><div class="num">${p.listNo}</div><div class="mono">${esc(initials(p.name))}</div><div class="ovr ${ratings(p).ovr == null ? 'na' : tier(ratings(p).ovr)}"><b>${ratings(p).ovr == null ? '–' : ratings(p).ovr}</b><span>OVR</span></div><svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${ICON[iconFor(p)]}</svg><div class="nat">${esc((p.nat || (p.os ? 'OS' : 'IND')).slice(0, 3))}</div><div class="shine"></div></div>`;
  }
  document.addEventListener('pointermove', e => {
    const el = e.target.closest && e.target.closest('.portrait'); const cur = document.querySelector('.portrait');
    if (!cur || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (el) { const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5; el.style.transform = `perspective(700px) rotateY(${(x * 14).toFixed(1)}deg) rotateX(${(-y * 14).toFixed(1)}deg)`; }
    else cur.style.transform = '';
  });
  const sr = (r, b) => b > 0 ? r / b * 100 : null;
  function seasonRows(p) { return (p.seasons || []).slice().reverse(); }        // oldest first: [year, m, runs, balls, sixes, bowl balls, runs conceded, wkts, outs]
  function defaultMode(p) { const s = p.seasons || [], bb = s.reduce((a, x) => a + x[3], 0), wb = s.reduce((a, x) => a + x[5], 0); return p.role === 'bowler' ? 'bowl' : p.role === 'batter' ? 'bat' : (wb > bb ? 'bowl' : 'bat'); }
  function formHTML(p) {
    const rows = seasonRows(p), mode = S.formMode || defaultMode(p), bat = mode === 'bat';
    const tot = rows.reduce((a, x) => a + x[1], 0);
    const mx = bat ? Math.max(120, ...rows.map(x => x[2])) : Math.max(8, ...rows.map(x => x[7]));
    const bars = rows.map(x => {
      const [y, m, r, b, six, bb, rc, w] = x, v = bat ? r : w, played = bat ? (m > 0 && b > 0) : (m > 0 && bb > 0), h = played ? Math.max(4, v / mx * 100) : 6;
      const sub = bat ? (b > 0 ? 'SR ' + Math.round(sr(r, b)) : '') : (bb > 0 ? 'Econ ' + (rc / bb * 6).toFixed(1) : '');
      const tip = m === 0 ? `IPL ${y}: did not play` : bat ? `IPL ${y}: ${m} matches · ${r} runs${b ? ' · SR ' + Math.round(sr(r, b)) : ''} · ${six} sixes` : `IPL ${y}: ${m} matches · ${w} wickets${bb ? ' · economy ' + (rc / bb * 6).toFixed(1) : ''}`;
      return `<div class="bar ${played ? '' : 'zero'}" tabindex="0" aria-label="${esc(tip)}"><div class="tip">${esc(tip)}</div><div class="v num">${played ? v : '–'}</div><div class="col" style="height:${h}%"></div><div class="s num">${sub || '&nbsp;'}</div><div class="y">${y}</div></div>`;
    }).join('');
    const sm = p.smat && p.smat[0] > 0 ? `<span class="dim" style="font-size:11.5px;text-transform:none;letter-spacing:0">Domestic T20 (last 2 yrs): ${p.smat[0]} matches${bat ? ', ' + p.smat[1] + ' runs at SR ' + Math.round(p.smat[2]) : ', ' + p.smat[3] + ' wickets, econ ' + p.smat[4]}</span>` : '';
    const rd = formRead(p);
    return `<div class="rec"><h4>Track record · last 5 IPL seasons <span class="seg" role="group" aria-label="Chart type"><button data-fm="bat" aria-pressed="${bat}">Batting</button><button data-fm="bowl" aria-pressed="${!bat}">Bowling</button></span>${sm}</h4>${tot ? `<div class="bars">${bars}</div>` : '<div class="mute" style="padding:8px 0">No IPL appearances in the last five seasons.</div>'}<div class="readout"><div style="margin-bottom:4px">${rd.tags}</div>${esc(rd.text)}</div></div>`;
  }
  function formRead(p) {
    const rows = seasonRows(p), rec = rows.slice().reverse(), last = rec[0] || [0, 0, 0, 0, 0, 0, 0, 0], tot = rows.reduce((a, x) => a + x[1], 0), played = rows.filter(x => x[1] > 0).length;
    const tags = []; const t = (c, l) => tags.push(`<span class="tag ${c}">${l}</span>`);
    if (!tot) return { tags: '<span class="tag warn">No IPL record</span>', text: p.smat && p.smat[0] ? 'Judged on domestic T20 form only.' : 'Nothing to judge him on beyond his base price and profile.' };
    const bat = (S.formMode || defaultMode(p)) === 'bat', val = x => bat ? x[2] : x[7], sum = rows.reduce((a, x) => a + val(x), 0);
    const best = rec.reduce((a, x) => val(x) > val(a) ? x : a, rec[0]);
    if (last[1] === 0) t('warn', 'Missed last season'); else if (p.form && p.form.trend != null && bat && p.form.trend <= -30) t('down', 'Form dipped'); else if (p.form && p.form.trend != null && bat && p.form.trend >= 30) t('up', 'Form rising');
    if (sum > 0 && val(best) / sum >= 0.75 && played >= 2) t('warn', 'One big season');
    if (played >= 4) t('up', 'Regular');
    const lastTxt = last[1] === 0 ? `Did not play IPL ${last[0]}.` : bat ? `IPL ${last[0]}: ${last[1]} matches, ${last[2]} runs${last[3] ? ' at SR ' + Math.round(sr(last[2], last[3])) : ''}.` : `IPL ${last[0]}: ${last[1]} matches, ${last[7]} wickets${last[5] ? ', economy ' + (last[6] / last[5] * 6).toFixed(1) : ''}.`;
    const bestTxt = val(best) > 0 && best[0] !== last[0] ? ` Best year ${best[0]}: ${val(best)} ${bat ? 'runs' : 'wickets'}.` : '';
    return { tags: tags.join(''), text: `${lastTxt}${bestTxt} Played ${played} of the last 5 seasons.` };
  }
  document.addEventListener('click', e => { const b = e.target.closest('[data-fm]'); if (!b || !A) return; S.formMode = b.dataset.fm; const ov = $('#overlay'); if (ov.firstChild) { const m = ov.querySelector('.rec'); if (m) { const pid = ov.querySelector('[data-star]') && ov.querySelector('[data-star]').dataset.star; if (pid) { const keep = S.pausedByModal; ov.innerHTML = ''; openDossier(pid); S.pausedByModal = keep; } } } else if (A.cur) { renderLotCard(); renderPrice(); tick(); } });

  // sound (off by default) and effects
  const snd = { on: ls.get('sound', false), ctx: null };
  function tone(f, d, type, g) { if (!snd.on) return; try { snd.ctx = snd.ctx || new (window.AudioContext || window.webkitAudioContext)(); const c = snd.ctx, o = c.createOscillator(), v = c.createGain(); o.type = type || 'triangle'; o.frequency.value = f; v.gain.setValueAtTime(g || .05, c.currentTime); v.gain.exponentialRampToValueAtTime(.0001, c.currentTime + d); o.connect(v); v.connect(c.destination); o.start(); o.stop(c.currentTime + d); } catch (e) { } }
  const sfxBid = () => tone(520 + Math.random() * 160, .08, 'triangle', .05);
  const sfxTick = () => tone(880, .05, 'square', .025);
  function sfxGavel() { tone(110, .22, 'sine', .22); setTimeout(() => tone(70, .3, 'sine', .2), 70); if (snd.on) tone(1800, .03, 'square', .05); }
  const fx = { ps: [], run: false };
  function confetti(tid, big) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const cv = $('#fx'), W = cv.width = innerWidth, H = cv.height = innerHeight, t = tm(tid), cols = [t.c1, t.c2, t.hi, '#FFFFFF', '#F5C453'];
    const n = big ? 160 : 70; for (let i = 0; i < n; i++) fx.ps.push({ x: W * (.3 + Math.random() * .4), y: H * .3, vx: (Math.random() - .5) * 13, vy: -Math.random() * 11 - 3, r: 4 + Math.random() * 6, a: Math.random() * 6.28, va: (Math.random() - .5) * .4, c: cols[i % cols.length], life: 1 });
    if (!fx.run) { fx.run = true; requestAnimationFrame(function step() { const g = cv.getContext('2d'); g.clearRect(0, 0, W, H); fx.ps = fx.ps.filter(p => p.life > 0 && p.y < H + 20); for (const p of fx.ps) { p.vy += .35; p.x += p.vx; p.y += p.vy; p.a += p.va; p.life -= .006; g.save(); g.globalAlpha = Math.max(p.life, 0); g.translate(p.x, p.y); g.rotate(p.a); g.fillStyle = p.c; g.fillRect(-p.r, -p.r / 2, p.r * 2, p.r); g.restore(); } if (fx.ps.length) requestAnimationFrame(step); else { fx.run = false; g.clearRect(0, 0, W, H); } }); }
  }
  // commentary line
  const pick = a => a[Math.floor(Math.random() * a.length)];
  function say(html) { const c = $('#comm'); if (c) c.innerHTML = `<span class="mic" aria-hidden="true">●</span><span>${html}</span>`; }

  // ------------------------------------------------------------------ game flow
  function startGame() {
    const sd = ($('#o-seed').value || S.seed).trim(); S.seed = sd;
    A = new AC.Auction(D, { seed: sd, human: S.team || null });
    Object.assign(S, { mode: 'idle', sales: [], feed: [], skipped: 0, simAll: false, simArm: false, lotCount: 0, tab: 'next', paused: false });
    setAccent(S.team); show('room'); renderTeams(); renderSide(); renderStrip(); next();
  }
  const fvL = p => A.k.K * A.m[p.id] * 100;
  function legalNow(tid, p, price) { A.minb = {}; return A.legal(tid, p, price === undefined ? p.base : price); }
  function shouldSkip(p) {
    if (S.stars.has(p.id)) return false;
    if (A.human && !legalNow(A.human, p)[0]) return true;
    return fvL(p) < S.skip;
  }
  function next() {
    clearTimeout(S.nextT); hideSold();
    let skipped = 0;
    for (;;) {
      const ev = A.advance();
      if (ev.type === 'end') { renderTeams(); return finish(); }
      if (ev.type === 'nominate') { if (skipped) noteSkipped(skipped); return openNominate(ev); }
      if (shouldSkip(ev.player)) { noteSale(A.instantLot(ev.player), true); skipped++; continue; }
      if (skipped) noteSkipped(skipped);
      return beginLot(ev.player);
    }
  }
  function noteSkipped(n) { S.skipped += n; toast(n + ' lot' + (n > 1 ? 's' : '') + ' went through in the background'); renderTeams(); }
  function noteSale(lot, fast) { S.sales.unshift({ seq: lot.seq, pid: lot.pid, winner: lot.winner, price: lot.price, phase: lot.phase, fast: !!fast }); if (S.tab !== 'next') renderSide(); }

  function beginLot(p) {
    A.openLot(p); S.mode = 'lot'; S.passed = false; S.fast = false; S.feed = []; S.lotCount++; S.autoOn = false; S.autoMax = null; S.axis = null; S.callSeen = ''; S.formMode = null;
    S.window0 = S.window; S.deadline = now() + S.window * 1000; S.paused = false;
    renderStrip(); renderLotCard(); renderPrice(); renderFeed(); renderTeams(); renderSide();
    say(`Next up: <b>${esc(p.name)}</b>, ${esc(setLabel(p.setCode))}. Base price ${fmtL(p.base)}.${(A.nominatedBy[p.id] || []).length ? ' Nominated in this round.' : ''}`);
    clearInterval(S.tickT); S.tickT = setInterval(tick, 100); tick(); scheduleActors();
  }
  function winMs() { return (S.fast ? 3 : S.window) * 1000; }

  function scheduleActors() {
    clearTimeout(S.botT); if (S.mode !== 'lot' || S.paused) return;
    if (A.human && S.autoOn && S.autoMax != null && !S.passed) {
      const ok = A.humanCanBid();
      if (ok[0] && A.nextAsk() <= S.autoMax) { S.botT = setTimeout(() => humanBid(true), 450 + Math.random() * 350); return; }
    }
    const c = A.botCandidates().sort(); if (!c.length) return;
    const tid = c[Math.floor(A.rng() * c.length)], ask = A.nextAsk(), ceil = Math.max(A.ceiling[tid], 1);
    let f = A.leader === null ? 0.15 + 0.4 * Math.random() : 0.04 + 0.08 * Math.random() + 0.42 * Math.pow(clip(ask / ceil, 0, 1), 3) * Math.random();
    if (S.fast) f *= 0.2;
    const token = S.tok;
    S.botT = setTimeout(() => {
      if (S.mode !== 'lot' || token !== S.tok || S.paused) return;
      if (!A.botCandidates().includes(tid)) return scheduleActors();
      A.placeBid(tid); onBid(tid);
    }, f * S.window * 1000);
  }
  function onBid(tid) {
    const prev = S.feed.length ? S.feed[0].tid : null;
    S.tok++; S.deadline = now() + winMs(); S.feed.unshift({ tid, price: A.price }); sfxBid();
    const n = S.feed.length, t = tm(tid).name, pr = fmtL(A.price), p = A.cur, fv = fvL(p);
    if (n === 1) say(`<b>${esc(t)}</b> open the bidding at ${pr}.`);
    else if (S.hints && A.price > fv * 2.2 && n % 3 === 0) say(`${pr} is more than twice what the model expected for <b>${esc(p.name)}</b>. Somebody really wants him.`);
    else if (n === 6) say('A bidding war is on.');
    else if (tid === A.human) say(`You raise to <b>${pr}</b>.`);
    else if (prev === A.human) say(pick([`<b>${esc(t)}</b> take it off you at ${pr}.`, `<b>${esc(t)}</b> answer at ${pr}.`]));
    else say(pick([`<b>${esc(t)}</b> go to ${pr}.`, `<b>${esc(t)}</b> raise the paddle: ${pr}.`, `${pr} from <b>${esc(t)}</b>.`]));
    renderPrice(); renderFeed(); renderTeams(); updateAutoInfo(); tick(); scheduleActors();
  }
  function humanBid(auto, steps) {
    if (S.mode !== 'lot' || S.paused || S.passed) return;
    const ok = A.humanCanBid(); if (!ok[0]) { if (!auto) toast(ok[1] === 'you lead' ? 'You already lead this lot' : 'You cannot bid: ' + ok[1]); return; }
    if (steps > 1) { const pr = A.jumpPrice(steps), lg = legalNow(A.human, A.cur, pr); if (!lg[0]) { toast('Jump not allowed: ' + lg[1]); return; } A.placeBidAt(A.human, pr); }
    else A.placeBid(A.human);
    onBid(A.human);
  }
  // Skip: the rest of this lot is settled at once. The CPU teams keep bidding against each other (you stand down) and the hammer falls straight away.
  function skipLot() {
    if (S.mode !== 'lot') return;
    S.passed = true; S.autoOn = false; clearTimeout(S.botT); S.tok++;
    let c, guard = 0;
    while ((c = A.botCandidates()).length && guard++ < 400) { c.sort(); const tid = c[Math.floor(A.rng() * c.length)]; A.placeBid(tid); S.feed.unshift({ tid, price: A.price }); }
    renderPrice(); renderFeed(); renderTeams();
    closeCurrent();
  }
  function pause(on) {
    if (S.mode !== 'lot') return;
    if (on && !S.paused) { S.paused = true; S.remAtPause = Math.max(0, S.deadline - now()); clearTimeout(S.botT); }
    else if (!on && S.paused) { S.paused = false; S.deadline = now() + S.remAtPause; scheduleActors(); }
    renderStrip(); tick();
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden && S.mode === 'lot' && !S.paused) pause(true); });

  function tick() {
    if (S.mode !== 'lot') return;
    const rem = S.paused ? S.remAtPause / 1000 : Math.max(0, (S.deadline - now()) / 1000), W = (S.fast ? 3 : S.window), frac = clip(rem / W, 0, 1), el = 1 - frac;
    const arc = $('#ringArc'), sec = $('#ringSec'), call = $('#ringCall'); if (!arc) return;
    arc.style.strokeDashoffset = (502.65 * (1 - frac)).toFixed(1);
    arc.style.stroke = frac > .34 ? 'var(--gold)' : frac > .17 ? 'var(--warn)' : 'var(--bad)';
    sec.textContent = Math.ceil(rem - 1e-6);
    const c = S.paused ? 'Paused' : A.leader !== null ? (el >= .83 ? 'Going twice…' : el >= .66 ? 'Going once…' : '') : (el >= .66 ? 'No bids yet…' : '');
    call.textContent = c;
    if (c !== S.callSeen) { S.callSeen = c; if (c.startsWith('Going')) { sfxTick(); say(`<b>${c}</b>`); } }
    if (!S.paused && rem <= 0) closeCurrent();
  }
  function closeCurrent() {
    clearInterval(S.tickT); clearTimeout(S.botT); S.tok++;
    const fast = S.fast, p = A.cur, fv = fvL(p), lot = A.closeLot(); S.mode = 'sold'; noteSale(lot, false); renderTeams(); renderSide(); showSold(lot);
    if (lot.winner) {
      const r = lot.price / Math.max(fv, 1), mine = lot.winner === A.human, nm = esc(p.name), t = esc(tm(lot.winner).name);
      say(mine ? `<b>Yours.</b> ${nm} for ${fmtL(lot.price)}${S.hints ? (r < .8 ? ', well under the model price.' : r > 1.5 ? ', a heavy price against the model.' : '.') : '.'}` : `<b>SOLD.</b> ${t} take ${nm} for ${fmtL(lot.price)}${S.hints ? (r > 1.8 ? ': far above what the model expected.' : r < .6 ? ': that looks cheap.' : '.') : '.'}`);
      if (!fast) { sfxGavel(); confetti(lot.winner, mine); const w = $('#lotwrap'); w.classList.remove('shake'); void w.offsetWidth; w.classList.add('shake'); }
    } else { say(`No takers for <b>${esc(p.name)}</b>. He goes back to the pool.`); if (!fast) sfxGavel(); }
    S.nextT = setTimeout(next, fast ? 500 : 2200);
  }

  // ------------------------------------------------------------------ sold overlay
  function showSold(lot) {
    const el = $('#sold'), p = A.byId[lot.pid];
    const gavel = '<svg class="gavel" viewBox="0 0 64 64" width="64" height="64" aria-hidden="true"><g class="gv"><rect x="8" y="14" width="30" height="14" rx="4" fill="#E9C46A" transform="rotate(-35 23 21)"/><rect x="30" y="22" width="8" height="36" rx="3" fill="#B8872A" transform="rotate(-35 34 40)"/></g></svg>';
    if (lot.winner) {
      const t = tm(lot.winner);
      el.innerHTML = `${gavel}<div class="big stamp" style="color:${t.hi}">Sold</div><div class="soldto" style="--c1:${t.hi}"><div class="halo"></div>${crest(lot.winner, 104)}</div><div class="who" style="color:${t.hi}">${esc(t.name)}</div><div class="curprice">${fmtL(lot.price)}</div><div class="mute">${esc(p.name)}${lot.winner === A.human ? ' · <b style="color:var(--ok)">yours</b>' : ''}</div>`;
    } else el.innerHTML = `${gavel}<div class="big" style="color:var(--bad)">Unsold</div><div class="who">${esc(p.name)}</div><div class="mute">goes back to the pool</div>`;
    el.classList.add('on'); el.onclick = () => { clearTimeout(S.nextT); next(); };
  }
  function hideSold() { const el = $('#sold'); el.classList.remove('on'); el.onclick = null; }

  // ------------------------------------------------------------------ renderers
  function renderStrip() {
    if (!A) return; const inQ = A.stage === 'queue', total = inQ ? A.queue.length : A.main.length, idx = inQ ? A.qi + 1 : A.idx + 1;
    const p = A.cur; renderTicker();
    $('#strip').innerHTML = `<div class="l"><span class="live"><i></i>Live</span><b class="evt">IPL ${esc(D.format.season)} ${esc(D.format.kind)} auction</b><span class="chip gold">${esc(phaseLabel(A.phase))}</span>${p ? `<span class="chip">${esc(p.setCode)} · ${esc(setLabel(p.setCode))}</span>` : ''}<span class="mute num">Lot ${Math.max(idx, 1)} of ${total}</span>${S.skipped ? `<span class="dim" style="font-size:12px">${S.skipped} in background</span>` : ''}</div>
      <div class="l">${S.mode === 'lot' ? `<button class="btn ghost" id="b-pause">${S.paused ? 'Resume' : 'Pause'}</button>` : ''}<label class="mute" style="font-size:12.5px"><input type="checkbox" id="c-hints" ${S.hints ? 'checked' : ''}> Hints</label><button class="btn ghost snd" id="b-snd" aria-pressed="${snd.on}">Sound ${snd.on ? 'on' : 'off'}</button><button class="btn ghost" id="b-sim">${S.simArm ? 'Click again: sim to end' : 'Sim to end'}</button></div>`;
  }

  function renderTicker() {
    const el = $('#ticker'); if (!el || !A) return;
    const top = S.sales[0], fresh = top && S.tickSeen !== top.seq; if (top) S.tickSeen = top.seq;
    const items = S.sales.slice(0, 14).map((s, i) => { const p = A.byId[s.pid]; return s.winner ? `<span class="sale ${i === 0 && fresh ? 'fresh' : ''}" style="--c1:${tm(s.winner).hi}">${crest(s.winner, 20)}<b>${esc(p.name)}</b><em class="num">${fmtL(s.price)}</em></span>` : `<span class="sale un"><b>${esc(p.name)}</b><em>unsold</em></span>`; }).join('');
    el.innerHTML = `<span class="lab">Sales</span><div class="trk">${items || '<span class="mute">The first lot is about to open.</span>'}</div>`;
  }
  function statsHTML(p) {
    const st = p.st || {};
    if (!st.m) return `<div class="stats"><div class="stat" style="grid-column:1/-1"><b>—</b><span>No IPL record</span></div></div>`;
    const c = [['Matches', st.m]], bat = p.role !== 'bowler', bowl = p.role !== 'batter' || st.wk > 0;
    if (bat) c.push(['Runs', st.runs], ['Strike rate', st.sr], ['Sixes', st.six]);
    if (bowl) c.push(['Wickets', st.wk], ['Economy', st.econ]);
    if (st.m3 && st.m3 !== st.m) c.push(['Last 3 yrs', (bat ? st.runs3 + 'r ' : '') + (bowl ? st.wk3 + 'w' : '')]);
    return `<div class="stats">${c.map(([k, v]) => `<div class="stat"><b class="num">${esc(v)}</b><span>${k}</span></div>`).join('')}</div>`;
  }
  function hintHTML(p) {
    if (!S.hints) return ''; const fv = fvL(p), s = sigmaAt(p.anchor) * A.k.sigmaScale * 0.6745, lo = fv * Math.exp(-s), hi = fv * Math.exp(s);
    let h = `<div class="hint">Model: likely hammer price <b>${fmtL(Math.round(fv))}</b> (middle half of outcomes ${fmtL(Math.round(lo))} to ${fmtL(Math.round(hi))}). Chance of being sold at all <b>${Math.round(p.ps * 100)}%</b>.</div>`;
    if (A.human) {
      const have = A.roleCount(A.human, p.role), tgt = D.roleTarget[p.role];
      h += `<div class="hint">Your squad: <b>${have}</b> ${p.role === 'allrounder' ? 'all-rounders' : p.role + 's'} (rough target ${tgt}), ${A.size(A.human)}/${D.rules.maxSquad} players, ${A.nOs(A.human)}/${D.rules.maxOverseas} overseas, ${fmtCr(A.teams[A.human].purse)} left. Your highest legal bid: <b>${fmtL(A.maxLegalPrice(A.human, p) || 0)}</b>.</div>`;
    }
    return h;
  }
  function renderLotCard() {
    const p = A.cur, noms = (A.nominatedBy[p.id] || []);
    $('#lot').innerHTML = `<div class="lotcard" style="display:block"><div class="lotgrid">
      <div>${portrait(p)}${ratingsHTML(p)}</div>
      <div style="min-width:0;position:relative">
        <div class="mute" style="font-size:12px;letter-spacing:.1em;text-transform:uppercase">Lot · ${esc(setLabel(p.setCode))} · list no. ${p.listNo}</div>
        <div class="pname">${esc(p.name)}</div>
        <div class="ptags"><span class="chip">${esc(roleName(p))}</span><span class="chip ${p.os ? 'os' : ''}">${esc(p.nat || (p.os ? 'Overseas' : 'India'))}${p.os ? ' · overseas' : ''}</span><span class="chip ${p.capped ? 'ok' : ''}">${p.capped ? 'Capped' : 'Uncapped'}</span>${p.bat ? `<span class="chip">${esc(p.bat)}</span>` : ''}${p.bowl ? `<span class="chip">${esc(p.bowl)}</span>` : ''}<span class="chip gold">Base ${fmtL(p.base)}</span></div>
        ${noms.length ? `<div class="recent">Nominated by ${noms.map(t => crest(t, 20)).join('')}</div>` : ''}
        ${formHTML(p)}${hintHTML(p)}
      </div>
      <div class="bidcol"><div class="ring"><svg viewBox="0 0 176 176" aria-hidden="true"><circle class="trk" cx="88" cy="88" r="80" fill="none" stroke-width="10"/><circle class="arc" id="ringArc" cx="88" cy="88" r="80" fill="none" stroke-width="10" stroke-linecap="round" stroke-dasharray="502.65" stroke-dashoffset="0"/></svg><div class="mid"><div class="sec num" id="ringSec">10</div><div class="call" id="ringCall"></div></div></div>
      <div class="mute" style="font-size:11.5px">Clock resets on every bid</div></div></div></div>`;
    $('#thermo').dataset.key = '';
    $('#autobid').innerHTML = A.human ? `<label><input type="checkbox" id="ab-on"> Auto-bid for me up to ₹</label><input type="number" id="ab-max" min="0" step="0.1" placeholder="cr" aria-label="Auto-bid ceiling in crore"> <span>cr</span><span class="dim" id="ab-info"></span><span class="dim" style="margin-left:auto">Space = bid · S = skip to sold</span>` : '';
  }
  function updateAutoInfo() {
    const el = $('#ab-info'); if (!el) return;
    el.textContent = S.passed ? '(you passed)' : S.autoOn && S.autoMax != null ? '(on: will re-bid up to ' + fmtL(S.autoMax) + ')' : '';
  }
  function renderPrice() {
    const p = A.cur; if (!p) return;
    const led = A.leader, ask = A.nextAsk(), can = A.human ? A.humanCanBid() : [false, 'spectating'];
    const lt = led ? tm(led) : null, lc = led ? lt.hi : '#F5C453';
    document.documentElement.style.setProperty('--lc', lc); $('#lotwrap').style.setProperty('--lc', lc);
    let btn = '';
    if (A.human) {
      const iLead = led === A.human, off = !can[0] || S.passed;
      const jb = [3, 6].map(k => { const pr = A.jumpPrice(k), ok = !off && legalNow(A.human, p, pr)[0]; return `<button class="btn jump" data-j="${k}" ${ok ? '' : 'disabled'} title="Jump bid: skip ${k - 1} increments">${fmtL(pr)}<small>JUMP +${k - 1}</small></button>`; }).join('');
      btn = `<button class="btn primary bid" id="b-bid" ${off ? 'disabled' : ''}>${iLead ? 'You lead' : S.passed ? 'Passed' : 'Bid ' + fmtL(ask)}<small>${iLead ? 'waiting for the clock' : can[0] ? (led === null ? 'open the bidding' : 'raise to lead') : esc(can[1])}</small></button>${jb}<button class="btn" id="b-skip" ${S.passed ? 'disabled' : ''}>Skip<br><small class="mute">straight to sold</small></button>`;
    } else btn = `<span class="mute">Spectating</span><button class="btn" id="b-skip">Skip to sold</button>`;
    const ch = led ? ((S.feed.find(b => b.tid !== led) || {}).tid || null) : null, PADDLE = '<svg class="paddle" viewBox="0 0 48 64" width="46" height="62" aria-hidden="true"><circle cx="24" cy="21" r="17" fill="none" stroke="currentColor" stroke-width="4"/><text x="24" y="28" text-anchor="middle" font-family="Barlow Condensed,sans-serif" font-weight="800" font-size="22" fill="currentColor">?</text><rect x="21" y="38" width="6" height="24" rx="3" fill="currentColor"/></svg>';
    $('#pricebar').innerHTML = `<div class="duel">
        <div class="side ch ${ch ? '' : 'empty'}" ${ch ? `style="--c1:${tm(ch).hi}"` : ''}>${ch ? `${crest(ch, 58)}<b>${esc(ch)}</b><small>outbid</small>` : ''}</div>
        <div class="plate"><small>${led ? 'Current bid' : 'Opening price'}</small><div class="curprice num bump" key="${S.feed.length}">${fmtL(led ? A.price : p.base)}</div><div class="who">${led ? esc(lt.name) + (led === A.human ? ' · you' : '') : 'Waiting for the first paddle'}</div></div>
        <div class="side ld ${led ? 'on' : 'empty'}" ${led ? `style="--c1:${lt.hi}"` : ''}>${led ? `<div class="halo"></div>${crest(led, 88)}<b>${esc(led)}</b><small>leading</small>` : PADDLE}</div>
      </div>
      <div class="actions">${btn}</div>`;
    $('#b-bid') && ($('#b-bid').onclick = () => humanBid(false, 1));
    $('#b-skip') && ($('#b-skip').onclick = skipLot);
    document.querySelectorAll('[data-j]').forEach(b => b.onclick = () => humanBid(false, +b.dataset.j));
    renderThermo(); renderHunt();
  }
  function renderThermo() {
    const p = A.cur, th = $('#thermo'); if (!p || !th) return;
    const fv = fvL(p), sg = sigmaAt(p.anchor) * A.k.sigmaScale * 0.6745, lo = fv * Math.exp(-sg), hi = fv * Math.exp(sg), price = A.leader !== null ? A.price : p.base;
    let a = S.axis; if (!a) a = S.axis = { lo: Math.max(5, Math.min(p.base, S.hints ? lo : p.base) * 0.8), hi: Math.max(S.hints ? hi * 1.5 : 0, p.base * 2.2, 150) };
    if (price > a.hi * 0.9) a.hi = price * 1.4;
    const pos = x => clip((Math.log(x) - Math.log(a.lo)) / (Math.log(a.hi) - Math.log(a.lo)), 0, 1) * 100, key = p.id + '|' + Math.round(a.hi);
    if (th.dataset.key !== key) {
      const ticks = [10, 20, 50, 100, 200, 400, 800, 1600].filter(x => x > a.lo * 1.1 && x < a.hi * 0.95).map(x => `<span class="tk" style="left:${pos(x)}%">${fmtL(x)}</span>`).join('');
      th.innerHTML = `<div class="rail"></div>${S.hints ? `<div class="band" id="th-band" title="Middle half of model outcomes" style="left:${pos(lo)}%;width:${pos(hi) - pos(lo)}%"></div>` : ''}<div class="fill" id="th-fill" style="width:${pos(price)}%"></div><div class="tk" style="left:${pos(p.base)}%;top:8px;color:var(--mu)">base</div>${ticks}<div class="pin" id="th-pin" style="left:${pos(price)}%"><b id="th-pb"></b><i></i></div>`; th.dataset.key = key; void th.offsetWidth;
    }
    $('#th-pin').style.left = pos(price) + '%'; $('#th-fill').style.width = pos(price) + '%'; $('#th-pb').textContent = fmtL(price);
  }
  function renderHunt() {
    const p = A.cur, hunt = new Set(A.hunt()); $('#hunt').innerHTML = `<span class="lab">Can afford the next bid</span>` + A.tids.map(t => { const lead = t === A.leader, inn = hunt.has(t); return `<span class="pad ${lead ? 'lead' : inn ? 'in' : ''} ${t === A.human ? 'me' : ''}" data-xi="${t}" title="${esc(tm(t).name)}: ${lead ? 'highest bidder' : inn ? 'can still bid' : 'cannot bid higher'}">${crest(t, 28)}</span>`; }).join('');
  }
  function renderFeed() {
    $('#bidcount').textContent = S.feed.length ? S.feed.length + ' bids' : '';
    $('#feed').innerHTML = S.feed.length ? S.feed.slice(0, 40).map(b => `<div class="bidline" style="--c1:${tm(b.tid).hi}">${crest(b.tid, 20)}<b style="color:${tm(b.tid).hi}">${esc(b.tid)}</b><span class="num">${fmtL(b.price)}</span>${b.tid === A.human ? '<span class="chip ok">you</span>' : ''}</div>`).join('') : '<div class="mute">Waiting for the first bid…</div>';
  }
  function renderTeams() {
    if (!A) return; let tot = 0;
    const rows = A.tids.slice().sort((a, b) => (b === A.human) - (a === A.human) || a.localeCompare(b)).map(tid => {
      const t = A.teams[tid], m = tm(tid); tot += t.purse;
      return `<button class="row ${tid === A.human ? 'me' : ''} ${A.leader === tid && S.mode === 'lot' ? 'lead' : ''}" style="${themeVars(tid)}" data-squad="${tid}" aria-label="${esc(m.name)} squad">${crest(tid, 30)}<div style="min-width:0"><div class="nm">${esc(tid)}${tid === A.human ? ' · you' : ''}</div><div class="sm">${A.size(tid)}/${D.rules.maxSquad} players · OS ${A.nOs(tid)}/${D.rules.maxOverseas}</div><div class="bar"><i style="width:${clip(t.purse / t.startPurse * 100, 0, 100).toFixed(1)}%"></i></div></div><div class="pr num">${fmtCr(t.purse).replace('₹', '').replace(' cr', '')}<small>crore</small></div></button>`;
    }).join('');
    $('#teamrows').innerHTML = rows; $('#purseTotal').textContent = fmtCr(tot) + ' total'; renderSlots(); popRefresh();
  }

  function renderSlots() {
    const box = $('#slots'), hd = $('#slotsH'); if (!box) return;
    if (!A || !A.human) { box.innerHTML = ''; hd.classList.add('hidden'); return; } hd.classList.remove('hidden');
    const t = A.teams[A.human], newNames = new Set(t.bought.map(b => A.byId[b.id].name)), roles = [['batter', 'Batters'], ['allrounder', 'All-rounders'], ['bowler', 'Bowlers']];
    box.style.setProperty('--c1', tm(A.human).hi);
    box.innerHTML = roles.map(([r, l]) => {
      const ms = t.squad.filter(s => s.role === r), tgt = D.roleTarget[r], n = Math.max(tgt, ms.length);
      let dots = ''; for (let i = 0; i < n; i++) { const m = ms[i]; dots += m ? `<span class="dot ${newNames.has(m.name) ? 'n' : 'f'} ${m.overseas ? 'os' : ''}" title="${esc(m.name)}${m.overseas ? ' (overseas)' : ''}"></span>` : `<span class="dot" title="open ${l.toLowerCase()} slot"></span>`; }
      return `<div class="g"><b>${l} · ${ms.length}/${tgt}</b>${dots}</div>`;
    }).join('') + (t.squad.some(s => !['batter', 'allrounder', 'bowler'].includes(s.role)) ? `<div class="mute" style="font-size:11px">${t.squad.filter(s => !['batter', 'allrounder', 'bowler'].includes(s.role)).length} retained with no listed role</div>` : '') + `<div class="mute" style="font-size:11px">Gold = bought here · ring = overseas · target sizes are a rough guide</div>`;
    $('#slotsN').textContent = t.squad.length + '/' + D.rules.maxSquad;
  }
  function playerRow(p, mode) {
    const owner = A.owner[p.id], st = A.status(p.id);
    const right = owner ? `<span style="color:${tm(owner).hi}">${esc(owner)}</span> ${fmtL(A.soldPrice[p.id])}` : st === 'unsold' ? '<span class="dim">unsold</span>' : st === 'current' ? '<span style="color:var(--gold)">on now</span>' : `<span class="dim">${fmtL(p.base)}</span>`;
    return `<div class="li"><div style="min-width:0"><div class="t"><a href="#" data-dossier="${p.id}" style="color:inherit;text-decoration:none;border-bottom:1px dotted var(--dim)">${esc(p.name)}</a>${p.form && p.form.trend != null ? (p.fi <= -0.3 ? ' <span class="neg" title="Form dipped">▼</span>' : p.fi >= 0.2 ? ' <span class="pos" title="Form rising">▲</span>' : '') : ''}</div><div class="s">${esc(roleName(p))} · ${esc(p.setCode)}${p.os ? ' · OS' : ''}${S.hints && !owner ? ' · ~' + fmtL(Math.round(fvL(p))) : ''}</div></div><div class="r num" style="display:flex;align-items:center;gap:2px">${right}<button class="star ${S.stars.has(p.id) ? 'on' : ''}" data-star="${p.id}" aria-label="Star ${esc(p.name)}" aria-pressed="${S.stars.has(p.id)}">★</button></div></div>`;
  }
  function renderSide() {
    if (!A) return;
    document.querySelectorAll('#side .tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === S.tab));
    let h = '';
    if (S.tab === 'next') {
      const list = A.upcomingList.filter(p => !A.owner[p.id]).slice(0, 40);
      h = `<div class="mute" style="font-size:12px;padding:2px 4px 6px">${A.upcomingList.length} still to come in this phase. Star a player to always see his lot, even when he is below your skip level.</div>` + (list.length ? list.map(p => playerRow(p)).join('') : '<div class="mute" style="padding:8px 4px">Nothing queued. Nominations decide what comes next.</div>');
    } else if (S.tab === 'pool') {
      const q = S.poolQ.toLowerCase(), fl = S.poolF;
      const fs = [['all', 'All'], ['sold', 'Sold'], ['unsold', 'Unsold'], ['fresh', 'Not called'], ['star', 'Starred']].map(([k, l]) => `<button class="fbtn" data-pf="${k}" aria-pressed="${fl === k}">${l}</button>`).join('');
      let L = D.pool.filter(p => (!q || p.name.toLowerCase().includes(q)) && (fl === 'all' || (fl === 'star' ? S.stars.has(p.id) : A.status(p.id) === fl)));
      h = `<input class="search" id="poolq" type="search" placeholder="Search ${D.pool.length} players" value="${esc(S.poolQ)}" aria-label="Search players"><div class="filters">${fs}</div>` + L.slice(0, 120).map(p => playerRow(p)).join('') + (L.length > 120 ? `<div class="mute" style="padding:6px 4px">${L.length - 120} more, narrow the search</div>` : '');
    } else {
      h = S.sales.length ? S.sales.slice(0, 80).map(s => { const p = A.byId[s.pid]; return `<div class="li"><div style="min-width:0"><div class="t">${esc(p.name)}</div><div class="s">${esc(phaseLabel(s.phase))}${s.fast ? ' · background' : ''}</div></div><div class="r num">${s.winner ? `<span style="color:${tm(s.winner).hi}">${esc(s.winner)}</span> ${fmtL(s.price)}` : '<span class="dim">unsold</span>'}</div></div>`; }).join('') : '<div class="mute" style="padding:8px 4px">No sales yet.</div>';
    }
    const body = $('#sidebody'), keep = body.scrollTop, hadFocus = document.activeElement && document.activeElement.id === 'poolq'; body.innerHTML = h; body.scrollTop = keep;
    if (hadFocus) { const i = $('#poolq'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
  }

  // ------------------------------------------------------------------ delegated UI events
  document.addEventListener('click', e => {
    const t = e.target;
    const tab = t.closest('#side .tabs button'); if (tab) { S.tab = tab.dataset.tab; renderSide(); return; }
    const pf = t.closest('[data-pf]'); if (pf) { S.poolF = pf.dataset.pf; renderSide(); return; }
    const st = t.closest('[data-star]'); if (st) { const id = st.dataset.star; S.stars.has(id) ? S.stars.delete(id) : S.stars.add(id); ls.set('stars', [...S.stars]); renderSide(); return; }
    const ds = t.closest('[data-dossier]'); if (ds && A) { e.preventDefault(); openDossier(ds.dataset.dossier); return; }
    const sq = t.closest('[data-squad]'); if (sq && A) { openSquad(sq.dataset.squad); return; }
    if (t.id === 'b-pause') pause(!S.paused);
    if (t.id === 'b-snd') { snd.on = !snd.on; ls.set('sound', snd.on); if (snd.on) sfxBid(); renderStrip(); }
    if (t.id === 'b-sim') { if (!S.simArm) { S.simArm = true; renderStrip(); setTimeout(() => { S.simArm = false; if (A && S.mode !== 'end') renderStrip(); }, 3500); } else simToEnd(); }
    if (t.closest('[data-close]')) closeOverlay();
  });
  document.addEventListener('input', e => {
    if (e.target.id === 'poolq') { S.poolQ = e.target.value; renderSide(); }
    if (e.target.id === 'ab-max') { const v = parseFloat(e.target.value); S.autoMax = isFinite(v) && v > 0 ? Math.round(v * 100) : null; S.autoOn = S.autoOn && S.autoMax != null; const c = $('#ab-on'); if (c && S.autoMax == null) c.checked = false; updateAutoInfo(); }
  });
  document.addEventListener('change', e => {
    if (e.target.id === 'c-hints') { S.hints = e.target.checked; ls.set('hints', S.hints); if (S.mode === 'lot') { renderLotCard(); renderPrice(); tick(); } renderSide(); }
    if (e.target.id === 'ab-on') { const mx = parseFloat($('#ab-max').value); if (e.target.checked && !(mx > 0)) { e.target.checked = false; toast('Type a ceiling in crore first'); return; } S.autoOn = e.target.checked; S.autoMax = Math.round(mx * 100); updateAutoInfo(); scheduleActors(); }
  });
  document.addEventListener('keydown', e => {
    if (!A || S.mode !== 'lot' || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) || $('#overlay').firstChild) return;
    if (e.key === ' ' || e.key === 'Enter') { if (e.target.tagName === 'BUTTON') return; e.preventDefault(); humanBid(false, 1); }
    else if (e.key === 's' || e.key === 'S') skipLot();
  });

  // ------------------------------------------------------------------ modals
  function openOverlay(html) { const o = $('#overlay'); o.innerHTML = `<div class="ov" role="dialog" aria-modal="true">${html}</div>`; return o; }
  function closeOverlay() { $('#overlay').innerHTML = ''; if (S.mode === 'lot' && S.pausedByModal) { S.pausedByModal = false; pause(false); } }

  function openDossier(pid) {
    if (!$('#overlay').firstChild) S.formMode = null;
    const p = A.byId[pid], st = A.status(pid), owner = A.owner[pid]; if (S.mode === 'lot' && !S.paused) { pause(true); S.pausedByModal = true; }
    const where = owner ? `Sold to ${esc(tm(owner).name)} for ${fmtL(A.soldPrice[pid])}` : st === 'unsold' ? 'Went unsold earlier' : st === 'current' ? 'On the block now' : st === 'upcoming' ? 'Still to come in this phase' : 'Not called yet';
    openOverlay(`<div class="modal" style="--lc:${p.os ? '#5AA9FF' : '#F5C453'}"><div class="mh row2" style="gap:16px"><div style="width:90px">${portrait(p).replace('id="portrait"', '')}</div><div style="min-width:0"><h2 class="disp" style="font-size:36px;text-transform:uppercase;line-height:1">${esc(p.name)}</h2><div class="ptags"><span class="chip">${esc(roleName(p))}</span><span class="chip ${p.os ? 'os' : ''}">${esc(p.nat || '')}${p.os ? ' · overseas' : ''}</span><span class="chip ${p.capped ? 'ok' : ''}">${p.capped ? 'Capped' : 'Uncapped'}</span><span class="chip gold">Base ${fmtL(p.base)}</span><span class="chip">${esc(p.setCode)} · ${esc(setLabel(p.setCode))}</span></div><div class="mute">${where}</div></div></div><div class="mb">${statsHTML(p)}${formHTML(p)}${hintHTML(p)}</div><div class="mf"><button class="btn ${S.stars.has(pid) ? 'primary' : ''}" data-star="${pid}">${S.stars.has(pid) ? '★ Starred' : '☆ Star this player'}</button><button class="btn" data-close>Close</button></div></div>`);
  }

  // ------------------------------------------------------------------ estimated playing XI (hover card + squad window)
  // Quality proxy is the price in crore (retained price or auction price): retained players have no stat history in this data.
  // Picks the highest-value 11 under: at most 4 overseas, a keeper, 4 batters, 5 bowling options (bowlers + all-rounders), 3 specialist bowlers, as far as the squad allows.
  function squadXI(tid) {
    const sq = A.teams[tid].squad.map((x, i) => ({ ...x, i, r: x.role === 'bowler' ? 'bowler' : x.role === 'batter' ? 'batter' : 'allrounder', q: Math.log((x.pr || 0.3) + 0.25) }));
    const n = Math.min(11, sq.length), cnt = f => sq.filter(f).length;
    const need = { wk: cnt(x => x.wk) ? 1 : 0, bat: Math.min(4, cnt(x => x.r === 'batter')), bowl: Math.min(5, cnt(x => x.r !== 'batter')), pure: Math.min(3, cnt(x => x.r === 'bowler')) };
    const score = xi => {
      let os = 0, wk = 0, bat = 0, bowl = 0, pure = 0, q = 0;
      for (const x of xi) { q += x.q; if (x.overseas) os++; if (x.wk) wk++; if (x.r === 'batter') bat++; if (x.r !== 'batter') bowl++; if (x.r === 'bowler') pure++; }
      return q - 50 * Math.max(0, os - 4) - 6 * Math.max(0, need.wk - wk) - 3 * Math.max(0, need.bat - bat) - 3 * Math.max(0, need.bowl - bowl) - 2 * Math.max(0, need.pure - pure);
    };
    let xi = sq.slice().sort((a, b) => b.q - a.q).slice(0, n), rest = sq.filter(x => !xi.includes(x)), best = score(xi), moved = true, guard = 0;
    while (moved && guard++ < 60) {
      moved = false;
      for (let a = 0; a < xi.length; a++) for (let b = 0; b < rest.length; b++) {
        const t = xi.slice(); t[a] = rest[b]; const sc = score(t);
        if (sc > best + 1e-9) { rest = rest.map((x, k) => k === b ? xi[a] : x); xi = t; best = sc; moved = true; }
      }
    }
    const grp = x => x.r === 'batter' ? 0 : x.r === 'allrounder' ? 1 : 2;
    xi.sort((a, b) => grp(a) - grp(b) || b.q - a.q);
    const gaps = [], bowlN = xi.filter(x => x.r !== 'batter').length;
    if (!sq.some(x => x.wk)) gaps.push('no wicketkeeper in the squad');
    if (sq.length < 11) gaps.push('fewer than 11 players');
    if (bowlN < 5) gaps.push('only ' + bowlN + ' bowling options in the XI');
    if (xi.filter(x => x.r === 'batter').length < 3) gaps.push('thin on specialist batters');
    const osLeft = D.rules.maxOverseas - A.nOs(tid); if (osLeft <= 0) gaps.push('overseas quota full');
    return { xi, bench: rest.sort((a, b) => b.q - a.q), gaps };
  }
  function xiHTML(tid) {
    const { xi, bench, gaps } = squadXI(tid), RN = { batter: 'BAT', allrounder: 'AR', bowler: 'BOWL' };
    const rows = xi.map((x, k) => `<div class="xi ${x.bought ? 'new' : ''}"><span class="no num">${k + 1}</span><span class="nm">${esc(x.name)}</span><span class="tgs">${x.wk ? '<i class="tg wk">WK</i>' : ''}${x.overseas ? '<i class="tg os">OS</i>' : ''}</span><i class="ro">${x.r === 'batter' ? 'BAT' : x.r === 'allrounder' ? 'AR' : 'BOWL'}</i><em class="num">${fmtL(Math.round((x.pr || 0.3) * 100))}</em></div>`).join('');
    return `<div class="xihd">Estimated playing XI</div>${rows}<div class="xibench"><b>Bench (${bench.length})</b> ${bench.length ? bench.map(x => esc(x.name) + (x.bought ? ' ★' : '')).join(', ') : 'none'}</div>${gaps.length ? `<div class="xigap">${gaps.map(esc).join(' · ')}</div>` : ''}<div class="xinote">Picked by price, role and the four-overseas limit. Retained players have no stat history here, so this is a rough guide. ★ bought in this auction.</div>`;
  }
  const pop = { tid: null };
  function popFill() {
    const el = $('#xipop'); if (!el || !pop.tid || !A) return; const t = A.teams[pop.tid], m = tm(pop.tid);
    el.style.setProperty('--c1', m.hi);
    el.innerHTML = `<div class="xitop">${crest(pop.tid, 34)}<div style="min-width:0"><div class="xin">${esc(m.name)}</div><div class="mute num" style="font-size:12px">${t.squad.length}/${D.rules.maxSquad} players · ${A.nOs(pop.tid)}/${D.rules.maxOverseas} overseas · ${fmtCr(t.purse)} left</div></div></div>${xiHTML(pop.tid)}`;
  }
  function popPlace(anchor) {
    const el = $('#xipop'); if (!el || !anchor) return; const r = anchor.getBoundingClientRect(), h = el.offsetHeight, w = el.offsetWidth;
    let left = r.right + 10; if (left + w > innerWidth - 8) left = Math.max(8, r.left - w - 10);
    el.style.left = Math.round(left) + 'px'; el.style.top = Math.round(clip(r.top - 30, 8, Math.max(8, innerHeight - h - 8))) + 'px';
  }
  function popShow(anchor) {
    const tid = anchor.dataset.squad || anchor.dataset.xi; if (!tid || !A || !A.teams[tid]) return popHide();
    pop.tid = tid; pop.anchor = anchor; const el = $('#xipop'); popFill(); el.classList.remove('hidden'); popPlace(anchor);
  }
  function popHide() { pop.tid = null; pop.anchor = null; const el = $('#xipop'); if (el) el.classList.add('hidden'); }
  function popRefresh() { if (!pop.tid) return; const a = document.querySelector(`#teams [data-squad="${pop.tid}"]`) || pop.anchor; if (!a || !a.isConnected) return popHide(); pop.anchor = a; popFill(); popPlace(a); }
  document.addEventListener('mouseover', e => {
    if (!matchMedia('(hover: hover)').matches || !A) return;
    const a = e.target.closest && e.target.closest('[data-squad],[data-xi]');
    if (a) { if (a !== pop.anchor || !pop.tid) popShow(a); } else if (!(e.target.closest && e.target.closest('#xipop'))) popHide();
  });
  document.addEventListener('mouseleave', popHide);
  window.addEventListener('scroll', () => { if (pop.tid) popPlace(pop.anchor); }, { passive: true });
  function openSquad(tid) {
    const t = A.teams[tid], m = tm(tid); if (S.mode === 'lot' && !S.paused) { pause(true); S.pausedByModal = true; }
    const rows = t.squad.map((s, i) => { const b = t.bought.find(x => A.byId[x.id] && A.byId[x.id].name === s.name); return `<div class="sqrow"><div>${esc(s.name)} ${b ? '<span class="chip gold">new</span>' : ''}</div><div class="mute">${esc(s.role)}${s.overseas ? ' · OS' : ''}</div><div class="num ${b ? 'bought' : 'mute'}">${b ? fmtL(b.price) : 'retained'}</div></div>`; }).join('');
    openOverlay(`<div class="modal" style="${themeVars(tid)}"><div class="mh row2">${crest(tid, 44)}<div><h2 class="disp" style="font-size:28px;text-transform:uppercase;color:var(--c1)">${esc(m.name)}</h2><div class="mute num">${t.squad.length}/${D.rules.maxSquad} players · ${A.nOs(tid)}/${D.rules.maxOverseas} overseas · purse ${fmtCr(t.purse)} · spent ${fmtCr(t.spent)}</div></div></div><div class="mb"><div class="xiwrap">${xiHTML(tid)}</div><div class="xihd" style="margin-top:14px">Full squad</div>${rows}</div><div class="mf"><button class="btn" data-close>Close</button></div></div>`);
  }

  // ------------------------------------------------------------------ nomination screen (accelerated and recall rounds)
  function openNominate(ev) {
    S.mode = 'nominate'; clearInterval(S.tickT); renderStrip(); renderTeams(); renderSide(); $('#lot').innerHTML = `<div class="lotcard"><div><div class="pname">${esc(phaseLabel(A.phase))}</div><p class="mute">Teams are lining up their picks.</p></div></div>`; $('#pricebar').innerHTML = ''; $('#autobid').innerHTML = '';
    if (!A.human) { A.submitNominations([]); return next(); }
    A.minb = {};
    const rd = ev.round, el = ev.eligible.slice().sort((a, b) => a.setNo - b.setNo || a.listNo - b.listNo), picks = new Set(), ok = {};
    for (const p of el) ok[p.id] = A.legal(A.human, p, p.base)[0];
    if (!el.some(p => ok[p.id])) { A.submitNominations([]); toast('No legal nominations for you this round'); return next(); }
    const src = rd.source === 'unsold' ? 'only players who went unsold earlier' : 'players who went unsold earlier or have not been called yet';
    let q = '', rf = 'all';
    const draw = () => {
      const rows = el.filter(p => (!q || p.name.toLowerCase().includes(q)) && (rf === 'all' || (rf === 'os' ? p.os : p.role === rf))).slice(0, 200).map(p => {
        const dis = !ok[p.id] || (!picks.has(p.id) && picks.size >= ev.cap);
        return `<label class="nomrow ${ok[p.id] ? '' : 'dis'}"><input type="checkbox" data-nom="${p.id}" ${picks.has(p.id) ? 'checked' : ''} ${dis && !picks.has(p.id) ? 'disabled' : ''}><div style="min-width:0"><b>${esc(p.name)}</b> <span class="mute" style="font-size:12px">${esc(roleName(p))} · ${esc(p.setCode)}${p.os ? ' · overseas' : ''} · ${A.unsoldIds.has(p.id) ? 'unsold earlier' : 'not called yet'}</span></div><div class="num r" style="font-family:var(--f-disp);font-size:17px">${fmtL(p.base)}${S.hints ? `<span class="dim" style="font-family:var(--f-body);font-size:11px"> ~${fmtL(Math.round(fvL(p)))}</span>` : ''}</div></label>`;
      }).join('');
      $('#nom-list').innerHTML = rows || '<div class="mute" style="padding:10px">No players match.</div>';
      $('#nom-count').textContent = picks.size + ' of ' + ev.cap + ' chosen';
    };
    const t = A.teams[A.human];
    openOverlay(`<div class="modal"><div class="mh"><h2 class="disp" style="font-size:30px;text-transform:uppercase">${esc(phaseLabel(A.phase))}: choose your nominations</h2><div class="mute">Pick up to <b>${ev.cap}</b> from ${src}. Every team nominates; all picks are merged and run in catalogue order. A player is only listed if you could legally open the bidding at base price. ${rd.fill_floor ? 'This round the CPU teams below a full squad will take bids at base price, so cheap fill-ups sell.' : ''}</div>
      <div class="num mute" style="margin-top:6px;font-size:12.5px">You: ${A.size(A.human)}/${D.rules.maxSquad} players (${['batter', 'allrounder', 'bowler'].map(r => A.roleCount(A.human, r) + ' ' + (r === 'allrounder' ? 'AR' : r === 'batter' ? 'bat' : 'bowl')).join(', ')}) · overseas ${A.nOs(A.human)}/${D.rules.maxOverseas} · purse ${fmtCr(t.purse)}</div></div>
      <div class="mb"><div class="filters"><input class="search" id="nom-q" type="search" placeholder="Search" aria-label="Search eligible players" style="flex:1;min-width:140px;margin:0">${[['all', 'All'], ['batter', 'Batters'], ['allrounder', 'All-rounders'], ['bowler', 'Bowlers'], ['os', 'Overseas']].map(([k, l]) => `<button class="fbtn" data-rf="${k}" aria-pressed="${k === 'all'}">${l}</button>`).join('')}</div><div id="nom-list"></div></div>
      <div class="mf"><span class="mute num" id="nom-count" style="margin-right:auto"></span><button class="btn ghost" id="nom-auto">Auto-pick for me</button><button class="btn ghost" id="nom-clear">Clear</button><button class="btn primary" id="nom-ok">Confirm nominations</button></div></div>`);
    draw();
    const ov = $('#overlay');
    ov.onchange = e => { const id = e.target.dataset && e.target.dataset.nom; if (!id) return; e.target.checked ? picks.add(id) : picks.delete(id); draw(); };
    ov.oninput = e => { if (e.target.id === 'nom-q') { q = e.target.value.toLowerCase(); draw(); } };
    ov.onclick = e => {
      const b = e.target.closest('[data-rf]'); if (b) { rf = b.dataset.rf; ov.querySelectorAll('[data-rf]').forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); return; }
      if (e.target.id === 'nom-clear') { picks.clear(); draw(); }
      if (e.target.id === 'nom-auto') { picks.clear(); A.nominateFor(A.human, el, ev.cap).forEach(id => picks.add(id)); draw(); }
      if (e.target.id === 'nom-ok') { ov.onchange = ov.oninput = ov.onclick = null; ov.innerHTML = ''; const n = A.submitNominations([...picks]); toast(n + ' players lined up for this round (' + picks.size + ' of them yours)'); next(); }
    };
  }

  // ------------------------------------------------------------------ sim to end + results
  function simToEnd() {
    if (!A || S.mode === 'end') return; clearInterval(S.tickT); clearTimeout(S.botT); clearTimeout(S.nextT); hideSold(); $('#overlay').innerHTML = ''; S.simArm = false;
    if (S.mode === 'lot') { for (;;) { const c = A.botCandidates().sort(); if (!c.length) break; A.placeBid(c[Math.floor(A.rng() * c.length)]); } noteSale(A.closeLot(), true); }
    if (S.mode === 'nominate') { /* the pending round is submitted below with automatic picks */ }
    for (;;) {
      if (A.stage === 'await') { A.submitNominations(A.human ? A.nominateFor(A.human, A.eligible, A.curRound.per_team) : []); }
      const ev = A.advance(); if (ev.type === 'end') break;
      if (ev.type === 'nominate') { A.submitNominations(A.human ? A.nominateFor(A.human, ev.eligible, ev.cap) : []); continue; }
      noteSale(A.instantLot(ev.player), true);
    }
    finish();
  }
  function finish() {
    S.mode = 'end'; clearInterval(S.tickT); clearTimeout(S.botT); clearTimeout(S.nextT); hideSold(); $('#overlay').innerHTML = '';
    const me = A.human, sum = A.summary(), tids = A.tids;
    const real = {}; for (const t of tids) real[t] = { n: 0, spend: 0 };
    for (const p of D.pool) if (p.real && p.real.status === 'sold' && real[p.real.buyer]) { real[p.real.buyer].n++; real[p.real.buyer].spend += p.real.price; }
    const simT = t => ({ n: A.teams[t].bought.length, spend: A.teams[t].spent });
    const tot = k => tids.reduce((s, t) => s + (k === 'sim' ? simT(t).spend : real[t].spend), 0), totn = k => tids.reduce((s, t) => s + (k === 'sim' ? simT(t).n : real[t].n), 0);
    const ph = Object.keys(sum.phaseLots).map(k => `<span class="chip">${esc(phaseLabel(k))}: ${sum.phaseSold[k] || 0} sold of ${sum.phaseLots[k]}</span>`).join(' ');
    let mineHTML = '';
    if (me) {
      const t = A.teams[me], buys = t.bought.map(b => ({ p: A.byId[b.id], price: b.price })).sort((a, b) => b.price - a.price);
      const paid = buys.reduce((s, b) => s + b.price, 0), fair = buys.reduce((s, b) => s + fvL(b.p), 0);
      const kp = (v, l, c) => `<div class="kpi"><b class="num ${c || ''}">${v}</b><span>${l}</span></div>`;
      const rows = buys.map(b => { const f = fvL(b.p), d = f - b.price, r = b.p.real || {}; return `<tr><td>${esc(b.p.name)}</td><td>${esc(roleName(b.p))}${b.p.os ? ' · OS' : ''}</td><td class="n">${fmtL(b.price)}</td><td class="n">${fmtL(Math.round(f))}</td><td class="n ${d >= 0 ? 'pos' : 'neg'}">${d >= 0 ? '+' : '−'}${fmtL(Math.round(Math.abs(d)))}</td><td>${r.status === 'sold' ? esc(r.buyer) + ' ' + fmtL(r.price) : 'unsold in 2026'}</td></tr>`; }).join('');
      const realMine = D.pool.filter(p => p.real && p.real.status === 'sold' && p.real.buyer === me).sort((a, b) => b.real.price - a.real.price).map(p => { const o = A.owner[p.id]; return `<tr><td>${esc(p.name)}</td><td class="n">${fmtL(p.real.price)}</td><td>${o === me ? '<span class="pos">you bought him</span> ' + fmtL(A.soldPrice[p.id]) : o ? esc(o) + ' ' + fmtL(A.soldPrice[p.id]) : 'unsold here'}</td></tr>`; }).join('');
      const cnt = r => A.roleCount(me, r), imb = ['batter', 'allrounder', 'bowler'].reduce((a, r) => a + Math.abs(cnt(r) - D.roleTarget[r]), 0);
      const vS = clip(0.5 + (fair - paid) / Math.max(paid, 500), 0, 1), bS = clip(1 - imb / 12, 0, 1), cS = A.size(me) >= D.rules.minSquad ? clip((A.size(me) - 17) / 8, 0, 1) : A.size(me) / D.rules.minSquad * 0.5;
      const sc = .4 * vS + .35 * bS + .25 * cS, gr = sc >= .82 ? 'A' : sc >= .7 ? 'B' : sc >= .58 ? 'C' : sc >= .45 ? 'D' : 'E';
      const cards = buys.map(b => { const f = fvL(b.p), d = f - b.price; return `<div class="pc" style="--c1:${tm(me).hi}"><div class="mute" style="font-size:11px;letter-spacing:.08em;text-transform:uppercase">${esc(roleName(b.p))}${b.p.os ? ' · OS' : ''}</div><div class="n">${esc(b.p.name)}</div><div class="p num">${fmtL(b.price)}</div><div class="e num ${d >= 0 ? 'pos' : 'neg'}">${d >= 0 ? 'under' : 'over'} the model by ${fmtL(Math.round(Math.abs(d)))}</div></div>`; }).join('');
      const gradeHTML = `<div class="panel" style="padding:14px 18px;margin-top:8px"><div class="gradebox"><div class="grade">${gr}</div><div><div class="disp" style="font-size:22px;letter-spacing:.06em;text-transform:uppercase">Squad grade</div><div class="mute" style="max-width:52ch">Value against the model price (40%), balance of batters, all-rounders and bowlers (35%), a complete squad (25%). A rough score I made up for this game, not an official measure.</div><div class="num" style="margin-top:6px">Value ${Math.round(vS * 100)} · Balance ${Math.round(bS * 100)} · Squad ${Math.round(cS * 100)}</div></div></div>${cards ? `<h3 class="disp" style="font-size:18px;letter-spacing:.08em;text-transform:uppercase;color:var(--mu);margin:14px 0 8px">Your signings</h3><div class="cards">${cards}</div>` : ''}</div>`;
      mineHTML = `${gradeHTML}<div class="kpis">${kp(fmtCr(paid), 'spent on ' + buys.length + ' players')}${kp(fmtCr(t.purse), 'purse left')}${kp((fair >= paid ? '+' : '−') + fmtCr(Math.abs(fair - paid)), 'model fair price minus paid', fair >= paid ? 'pos' : 'neg')}${kp(A.size(me) + '/' + D.rules.maxSquad, 'squad · ' + A.nOs(me) + ' overseas')}</div>
      <div class="grid2">${buys.length ? `<div class="panel" style="padding:12px 14px"><h3 class="disp" style="font-size:20px;letter-spacing:.06em;text-transform:uppercase;color:var(--mu);margin-bottom:6px">Your buys</h3><div class="tablewrap"><table><thead><tr><th>Player</th><th>Role</th><th class="n">Paid</th><th class="n">Model</th><th class="n">Edge</th><th>Real 2026</th></tr></thead><tbody>${rows}</tbody></table></div></div>` : '<div class="panel" style="padding:12px 14px"><div class="mute">You did not buy anyone.</div></div>'}
      <div class="panel" style="padding:12px 14px"><h3 class="disp" style="font-size:20px;letter-spacing:.06em;text-transform:uppercase;color:var(--mu);margin-bottom:6px">What ${esc(tm(me).name)} really bought in 2026</h3><div class="tablewrap"><table><thead><tr><th>Player</th><th class="n">Real price</th><th>In this room</th></tr></thead><tbody>${realMine || '<tr><td colspan="3" class="mute">Nobody.</td></tr>'}</tbody></table></div></div></div>`;
    }
    const league = tids.map(t => `<tr ${t === me ? 'style="background:rgba(255,255,255,.05)"' : ''}><td><span class="row2">${crest(t, 22)}<b>${esc(t)}</b></span></td><td class="n">${simT(t).n}</td><td class="n">${(simT(t).spend / 100).toFixed(1)}</td><td class="n">${real[t].n}</td><td class="n">${(real[t].spend / 100).toFixed(1)}</td><td class="n">${(A.teams[t].purse / 100).toFixed(1)}</td></tr>`).join('');
    const top = Object.keys(A.owner).map(id => ({ p: A.byId[id], o: A.owner[id], pr: A.soldPrice[id] })).sort((a, b) => b.pr - a.pr).slice(0, 8).map(x => `<tr><td>${esc(x.p.name)}</td><td>${esc(x.o)}</td><td class="n">${fmtL(x.pr)}</td><td class="n">${x.p.real && x.p.real.status === 'sold' ? fmtL(x.p.real.price) : '—'}</td></tr>`).join('');
    const hd = me ? `${crest(me, 60)}<h1 class="disp" style="font-size:clamp(34px,6vw,60px);text-transform:uppercase;line-height:.95">${esc(tm(me).name)}<br><span style="color:var(--tc)">auction closed</span></h1>` : `<h1 class="disp" style="font-size:clamp(34px,6vw,60px);text-transform:uppercase">Auction closed</h1>`;
    $('#end').innerHTML = `<div class="row2" style="gap:16px">${hd}</div><div class="recent" style="margin:10px 0">${ph}</div>${mineHTML}
      <div class="grid2" style="margin-top:14px"><div class="panel" style="padding:12px 14px"><h3 class="disp" style="font-size:20px;letter-spacing:.06em;text-transform:uppercase;color:var(--mu);margin-bottom:6px">League: this room vs real 2026</h3><div class="tablewrap"><table><thead><tr><th>Team</th><th class="n">Bought</th><th class="n">Spent cr</th><th class="n">Real bought</th><th class="n">Real cr</th><th class="n">Purse left</th></tr></thead><tbody>${league}<tr><td><b>All</b></td><td class="n">${totn('sim')}</td><td class="n">${(tot('sim') / 100).toFixed(1)}</td><td class="n">${totn('real')}</td><td class="n">${(tot('real') / 100).toFixed(1)}</td><td></td></tr></tbody></table></div></div>
      <div class="panel" style="padding:12px 14px"><h3 class="disp" style="font-size:20px;letter-spacing:.06em;text-transform:uppercase;color:var(--mu);margin-bottom:6px">Biggest buys</h3><div class="tablewrap"><table><thead><tr><th>Player</th><th>Team</th><th class="n">Price</th><th class="n">Real 2026</th></tr></thead><tbody>${top}</tbody></table></div></div></div>
      <div class="row2" style="margin-top:18px"><button class="btn primary" id="again">Run another auction</button>${me ? '<button class="btn" id="copy">Copy my squad</button>' : ''}</div>
      <p class="note">“Model” is the price model's central estimate for this year's purses, before any room heat or bidder noise. A positive edge means you paid less than that. Real 2026 columns show what actually happened, so nobody here could have known them.</p>`;
    show('end');
    $('#again').onclick = () => { S.mode = 'start'; S.seed = String(1000 + Math.floor(Math.random() * 9000)); setAccent(null); show('start'); renderStart(); };
    const cp = $('#copy'); if (cp) cp.onclick = () => {
      const t = A.teams[me], txt = tm(me).name + ' squad\n' + t.squad.map(s => { const b = t.bought.find(x => A.byId[x.id].name === s.name); return '- ' + s.name + ' (' + s.role + (s.overseas ? ', overseas' : '') + ') ' + (b ? fmtL(b.price) : 'retained'); }).join('\n') + '\nPurse left ' + fmtCr(t.purse);
      const fb = () => { openOverlay(`<div class="modal"><div class="mh"><h3>Your squad</h3></div><div class="mb"><pre class="copy">${esc(txt)}</pre></div><div class="mf"><button class="btn" data-close>Close</button></div></div>`); };
      try { navigator.clipboard.writeText(txt).then(() => toast('Squad copied'), fb); } catch (e) { fb(); }
    };
  }

  window.__room = { S, get A() { return A; }, next, humanBid, skipLot, simToEnd, startGame };
  renderStart(); show('start');
})();
