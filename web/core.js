/* Auction core: legality checks, CPU teams, set-by-set phases with nomination rounds, and the lot state machine.
   A port of src/sim/engine.py, src/sim/bots.py and src/sim/scenario.py. Works in the browser (global AuctionCore) and in node. */
(function (root) {
  'use strict';
  // ---------------------------------------------------------------- seeded randomness
  function xmur3(str) { let h = 1779033703 ^ str.length; for (let i = 0; i < str.length; i++) { h = Math.imul(h ^ str.charCodeAt(i), 3432918353); h = h << 13 | h >>> 19; } return function () { h = Math.imul(h ^ h >>> 16, 2246822507); h = Math.imul(h ^ h >>> 13, 3266489909); return (h ^= h >>> 16) >>> 0; }; }
  function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function rngFor(str) { return mulberry32(xmur3(String(str))()); }
  function gauss(r) { let u = 0; while (u === 0) u = r(); const v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }
  function shuffle(arr, r) { for (let i = arr.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); const t = arr[i]; arr[i] = arr[j]; arr[j] = t; } return arr; }
  const logit = p => Math.log(p / (1 - p));
  const clip = (x, a, b) => Math.max(a, Math.min(b, x));

  // ---------------------------------------------------------------- rules
  function mkRules(r) {
    const inc = r.inc;
    const step = p => { let s = inc[0][1]; for (const [lo, st] of inc) if (p >= lo) s = st; return s; };
    const next = p => p + step(p);
    const onLadder = (price, base) => { let p = base; while (p < price) p = next(p); return p === price; };
    return { minSquad: r.minSquad, maxSquad: r.maxSquad, maxOverseas: r.maxOverseas, step, next, onLadder };
  }
  function sigmaAt(pts, a) {
    const x = Math.log(Math.max(a, 1e-3)), P = pts.map(([m, s]) => [Math.log(m), s]);
    if (x <= P[0][0]) return P[0][1]; if (x >= P[P.length - 1][0]) return P[P.length - 1][1];
    for (let i = 0; i < P.length - 1; i++) { const [x0, s0] = P[i], [x1, s1] = P[i + 1]; if (x >= x0 && x <= x1) return s0 + (s1 - s0) * (x - x0) / (x1 - x0); }
  }

  // ---------------------------------------------------------------- main-phase order from the set list
  // Sets run in the preset order (opening sequence of that year's list); sets beyond the preset follow `then`.
  // The live order inside a set is unknown, so it is a seeded shuffle ('catalogue' uses the list number, which is not the live order).
  function mainOrder(data, seed, within) {
    const fmt = data.format, r = rngFor('main-' + fmt.season + '-' + seed);
    const byCode = {}; for (const p of data.pool) if (p.setCode) (byCode[p.setCode] = byCode[p.setCode] || []).push(p);
    let codes = fmt.preset.filter(c => byCode[c]);
    if (fmt.then === 'catalogue_set_number') { const rest = Object.keys(byCode).filter(c => !codes.includes(c)).sort((a, b) => Math.min(...byCode[a].map(p => p.setNo)) - Math.min(...byCode[b].map(p => p.setNo))); codes = codes.concat(rest); }
    const w = within || fmt.within; let out = [];
    for (const c of codes) { const blk = byCode[c].slice().sort((a, b) => a.listNo - b.listNo); if (w === 'shuffle') shuffle(blk, r); out = out.concat(blk); }
    return out;
  }

  // ---------------------------------------------------------------- the auction
  function Auction(data, opts) {
    // opts: {seed, human: teamId|null, knobs}
    const A = this; A.data = data; A.seed = opts.seed; A.human = opts.human || null;
    const g = Object.assign({}, data.game, opts.knobs || {});
    A.k = { K: data.K0 * g.Kmult, delta: data.delta, gamma: g.gamma, eta: g.eta, heatN: g.heatN, sigmaScale: g.sigmaScale, cFrac: g.cFrac, pFrac: g.pFrac, fill: g.fill,
            useInterest: g.useInterest, form: g.form === undefined ? 1 : g.form, hotSlack: g.hotSlack, coldGap: g.coldGap, lookahead: g.lookahead, lookPhi: g.lookPhi, lookPsi: g.lookPsi };
    A.rules = mkRules(data.rules);
    A.rng = rngFor('auction-' + A.seed);
    A.teams = {}; A.tids = data.teams.map(t => t.id).sort();
    for (const t of data.teams) A.teams[t.id] = { id: t.id, purse: t.purse, startPurse: t.purse, squad: t.squad.map(s => ({ name: s.name, role: s.role, overseas: !!s.overseas, pr: s.pr, wk: !!s.wk })), bought: [], spent: 0 };
    A.byId = {}; for (const p of data.pool) A.byId[p.id] = p;
    const pl = data.pool;
    A.qbar = pl.reduce((s, p) => s + logit(clip(p.ps, 0.01, 0.99)), 0) / pl.length;
    A.m = {}; A.sigC = {}; A.sigP = {}; A.shock = {}; A.hot = {};
    for (const p of pl) {
      A.m[p.id] = p.anchor * Math.exp(A.k.delta * (logit(clip(p.ps, 0.01, 0.99)) - A.qbar));
      const s = sigmaAt(data.sigmaPts, p.anchor);
      A.sigC[p.id] = A.k.cFrac * A.k.sigmaScale * s; A.sigP[p.id] = A.k.pFrac * A.k.sigmaScale * s;
      const r = rngFor('common|' + A.seed + '|' + p.id), z = gauss(r); let chi = 0; for (let i = 0; i < 4; i++) { const q = gauss(r); chi += q * q; }
      const t = z / Math.sqrt(chi / 4) / Math.SQRT2; A.shock[p.id] = A.sigC[p.id] * Math.max(-2.5, Math.min(t, 3.0));
      if (A.k.useInterest) {            // hot: some team will pay at least the base price; cold: none will
        const hot = rngFor('interest|' + A.seed + '|' + p.id)() < clip(p.ps, 0.01, 0.99); A.hot[p.id] = hot;
        const lb = Math.log(Math.max(p.base / 100, 1e-3) / Math.max(A.k.K * A.m[p.id], 1e-6));
        A.shock[p.id] = hot ? Math.max(A.shock[p.id], lb - A.k.hotSlack) : Math.min(A.shock[p.id], lb - A.k.coldGap);
      }
    }
    const pr = rngFor('persona-' + A.seed), names = Object.keys(data.personas);
    A.persona = {}; for (const tid of A.tids) A.persona[tid] = names[Math.floor(pr() * names.length)];
    A.heatLog = {}; A.heatW = {}; A.ceiling = {}; for (const tid of A.tids) { A.heatLog[tid] = 0; A.heatW[tid] = 0; A.ceiling[tid] = 0; }
    A.main = mainOrder(data, A.seed); A.pending = pl.slice();
    A.stage = 'main'; A.idx = -1; A.queue = []; A.qi = -1; A.ri = -1; A.roundNo = 1; A.phase = 'main'; A.floorOn = false;
    A.owner = {}; A.soldPrice = {}; A.auctioned = new Set(); A.unsoldIds = new Set(); A.upcomingList = []; A.nominatedBy = {};
    A.lots = []; A.seq = 0; A.log = []; A.finished = false; A.leader = null; A.price = null; A.cur = null; A.minb = {}; A.bids = [];
  }
  const P = Auction.prototype;

  P.size = function (t) { return this.teams[t].squad.length; };
  P.nOs = function (t) { return this.teams[t].squad.filter(s => s.overseas).length; };
  P.roleCount = function (t, r) { return this.teams[t].squad.filter(s => s.role === r).length; };
  P.minBaseOthers = function (player, osOk) {
    const key = player.id + '|' + osOk; if (this.minb[key] === undefined) {
      let best = Infinity; for (const p of this.pending) if (p.id !== player.id && !this.owner[p.id] && (osOk || !p.os) && p.base < best) best = p.base;
      this.minb[key] = best === Infinity ? 0 : best;
    } return this.minb[key];
  };
  P.legal = function (tid, player, price) {
    const t = this.teams[tid], r = this.rules;
    if (this.owner[player.id]) return [false, 'already sold'];
    if (price < player.base) return [false, 'below base price'];
    if (!r.onLadder(price, player.base)) return [false, 'not on the increment ladder'];
    if (this.size(tid) >= r.maxSquad) return [false, 'squad full'];
    if (player.os && this.nOs(tid) >= r.maxOverseas) return [false, 'overseas limit reached'];
    if (price > t.purse) return [false, 'not enough purse'];
    const short = Math.max(0, r.minSquad - (this.size(tid) + 1));
    if (short) { const cheapest = this.minBaseOthers(player, this.nOs(tid) + (player.os ? 1 : 0) < r.maxOverseas); if (t.purse - price < short * cheapest) return [false, 'would leave too little to reach the minimum squad']; }
    return [true, ''];
  };
  P.maxLegalPrice = function (tid, player) {
    if (!this.legal(tid, player, player.base)[0]) return 0; let p = player.base, best = p;
    for (;;) { const q = this.rules.next(p); if (q > this.teams[tid].purse || !this.legal(tid, player, q)[0]) return best; p = best = q; }
  };
  P.status = function (pid) {
    if (this.owner[pid]) return 'sold'; if (this.cur && this.cur.id === pid) return 'current';
    if (this.upcomingList.some(p => p.id === pid)) return 'upcoming'; if (this.unsoldIds.has(pid)) return 'unsold'; return 'fresh';
  };

  // ---------------------------------------------------------------- CPU valuation
  P.heat = function (tid) { return Math.exp(this.k.eta * this.heatLog[tid] / (this.heatW[tid] + this.data.game.heatN)); };
  P.future = function () {
    const ups = new Set(this.upcomingList.map(p => p.id)), out = [];
    for (const q of this.data.pool) { if (this.owner[q.id]) continue; out.push([q, ups.has(q.id) ? 1.0 : this.unsoldIds.has(q.id) ? 0.8 : 0.6]); }
    return out;
  };
  P.lookahead = function (tid, player, ceilCr, future) {
    const k = this.k, D = this.data, t = this.teams[tid], r = this.rules, per = D.personas[this.persona[tid]];
    const tgt = D.roleTarget[player.role] !== undefined ? D.roleTarget[player.role] : 6;
    const gap = tgt - this.roleCount(tid, player.role), nNeed = Math.max(1, gap), mi = this.m[player.id];
    let rivals = 0; for (const x of this.tids) if (x !== tid && tgt - this.roleCount(x, player.role) > 0) rivals++;
    let A = 0;
    for (const [q, wt] of future) { if (q.id === player.id || q.role !== player.role || q.os !== player.os) continue; const mq = this.m[q.id]; if (mq < 0.7 * mi) continue; A += wt * Math.min(1, mq / mi); }
    const Ae = A / (1 + 0.25 * rivals);
    let f = 1 - k.lookPhi * Ae / (Ae + 2 * nNeed); if (gap > 0) f += k.lookPsi * nNeed / (nNeed + Ae + 1);
    ceilCr *= f;
    const theta = per.save !== undefined ? per.save : 0.4;
    if (theta > 0) {
      let best = null;
      for (const [q, wt] of future) {
        if (wt < 0.8) continue; const mq = this.m[q.id];
        if (mq < Math.max(1.5 * mi, 2.5) || q.id === player.id) continue;
        if (q.os && this.nOs(tid) >= r.maxOverseas) continue;
        if (best === null || mq > this.m[best.id]) best = q;
      }
      if (best !== null) { const priceHat = k.K * this.m[best.id] * this.heat(tid) * 1.15; if (priceHat <= t.purse / 100) ceilCr = Math.min(ceilCr, Math.max(player.base / 100, t.purse / 100 - theta * priceHat)); }
    }
    return ceilCr;
  };
  // ceiling price in lakh this team would pay for the player right now
  P.valueFor = function (tid, player, future) {
    const k = this.k, D = this.data, t = this.teams[tid], r = this.rules, per = D.personas[this.persona[tid]];
    const size = this.size(tid), open = Math.max(r.maxSquad - size, 0); if (open === 0) return 0;
    let v = k.K * this.m[player.id];
    const priv = gauss(rngFor('priv|' + this.seed + '|' + tid + '|' + player.id)) * this.sigP[player.id] * per.noise;
    v *= Math.exp(this.shock[player.id] + priv);
    v *= this.heat(tid);
    v *= clip(Math.pow(Math.max(this.m[player.id], 0.1) / 2.0, per.tilt), 0.7, 1.5);
    if (k.form) v *= Math.exp(k.form * (per.formw || 0) * (player.fi || 0));        // five-season track record (src/sim/form.py)
    if (D.roleTarget[player.role] !== undefined) { const gap = D.roleTarget[player.role] - this.roleCount(tid, player.role); v *= 1 + 0.12 * per.need * clip(gap, -2, 3) / 1.5; }
    let totP = 0, totO = 0; for (const x of this.tids) { totP += this.teams[x].purse; totO += Math.max(r.maxSquad - this.size(x), 0); }
    const ref = totP / Math.max(totO, 1), mine = t.purse / open; v *= clip(Math.pow(mine / ref, k.gamma), 0.35, 2.2);
    if (k.lookahead) v = this.lookahead(tid, player, v, future || this.future());
    let c = Math.trunc(v * 100);
    const needMore = Math.max(k.fill - size - 1, 0); c = needMore ? Math.min(c, t.purse - 30 * needMore) : Math.min(c, t.purse);
    if (this.floorOn && size < k.fill) c = Math.max(c, player.base);
    if (size < r.minSquad && this.floorOn) c = Math.max(c, player.base);
    return c;
  };
  P.nominateFor = function (tid, eligible, cap) {
    const t = this.teams[tid], open = Math.max(this.rules.maxSquad - this.size(tid), 0), n = Math.min(cap, open + 2); if (n <= 0) return [];
    const fut = this.k.lookahead ? this.future() : null, sc = [];
    for (const p of eligible) { if (!this.legal(tid, p, p.base)[0]) continue; const c = this.valueFor(tid, p, fut); if (c >= p.base) sc.push([Math.log(c / p.base), p.id, p.base]); }
    sc.sort((a, b) => b[0] - a[0] || (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0));
    const out = []; let spend = 0; for (const [, id, base] of sc) { if (out.length >= n) break; if (spend + base > t.purse) continue; out.push(id); spend += base; } return out;
  };

  // ---------------------------------------------------------------- lots
  P.anyoneCanBuy = function () {
    let mb = Infinity; for (const p of this.pending) if (!this.owner[p.id] && p.base < mb) mb = p.base; if (mb === Infinity) return false;
    return this.tids.some(t => this.size(t) < this.rules.maxSquad && this.teams[t].purse >= mb);
  };
  P.openLot = function (player) {
    this.cur = player; this.leader = null; this.price = null; this.minb = {}; this.bids = [];
    const fut = this.k.lookahead ? this.future() : null;
    for (const tid of this.tids) if (tid !== this.human) this.ceiling[tid] = this.valueFor(tid, player, fut);
  };
  P.nextAsk = function () { return this.leader === null ? this.cur.base : this.rules.next(this.price); };
  P.botCandidates = function () {
    const ask = this.nextAsk(), out = [];
    for (const tid of this.tids) if (tid !== this.human && tid !== this.leader && this.ceiling[tid] >= ask && this.legal(tid, this.cur, ask)[0]) out.push(tid);
    return out;
  };
  // jump bid: raise by `steps` increments in one go (steps = 1 is the normal next ask)
  P.jumpPrice = function (steps) { let p = this.nextAsk(); for (let i = 1; i < steps; i++) p = this.rules.next(p); return p; };
  P.placeBidAt = function (tid, price) {
    if (price < this.nextAsk()) throw new Error('bid below the next ask'); const ok = this.legal(tid, this.cur, price); if (!ok[0]) throw new Error('illegal bid: ' + ok[1]);
    this.leader = tid; this.price = price; this.bids.push([tid, price]); return price;
  };
  // public information: teams that could legally take the next ask (not the leader)
  P.hunt = function () { const ask = this.nextAsk(); return this.tids.filter(t => t !== this.leader && this.legal(t, this.cur, ask)[0]); };
  P.humanCanBid = function () { if (!this.human) return [false, 'spectating']; if (this.leader === this.human) return [false, 'you lead']; return this.legal(this.human, this.cur, this.nextAsk()); };
  P.placeBid = function (tid) { const ask = this.nextAsk(); const ok = this.legal(tid, this.cur, ask); if (!ok[0]) throw new Error('illegal bid: ' + ok[1]); this.leader = tid; this.price = ask; this.bids.push([tid, ask]); return ask; };
  P.closeLot = function () {
    const player = this.cur, winner = this.leader, price = this.price;
    this.log.push({ pid: player.id, bids: this.bids, winner, price });
    if (winner !== null) {
      const ok = this.legal(winner, player, price); if (!ok[0]) throw new Error('final sale illegal: ' + ok[1]);
      const t = this.teams[winner]; t.purse -= price; t.spent += price; t.squad.push({ name: player.name, role: player.role, overseas: !!player.os, pr: price / 100, wk: player.spec === 'wicketkeeper', bought: true }); t.bought.push({ id: player.id, price });
      this.owner[player.id] = winner; this.soldPrice[player.id] = price; this.unsoldIds.delete(player.id);
      const pred = this.k.K * this.m[player.id];
      if (pred > 0) for (const tid of this.tids) { this.heatLog[tid] += Math.log(Math.max(price, 1) / 100 / pred); this.heatW[tid] += 1; }
    } else this.unsoldIds.add(player.id);
    this.auctioned.add(player.id);
    const lot = { seq: ++this.seq, pid: player.id, setNo: player.setNo, setCode: player.setCode, listNo: player.listNo, phase: this.phase, winner, price, nominatedBy: (this.nominatedBy[player.id] || []).slice() };
    this.lots.push(lot); this.cur = null; this.leader = null; this.price = null;
    return lot;
  };
  // bidding loop for lots the human takes no part in (same logic as the Python engine)
  P.instantLot = function (player) {
    this.openLot(player);
    for (;;) { const c = this.botCandidates().sort(); if (!c.length) break; this.placeBid(c[Math.floor(this.rng() * c.length)]); }
    return this.closeLot();
  };

  // ---------------------------------------------------------------- phases
  // advance() -> {type:'lot', player} | {type:'nominate', round, eligible, cap, botPicks} | {type:'end'}
  P.advance = function () {
    const D = this.data;
    if (this.stage === 'main') {
      this.idx++;
      if (this.idx < this.main.length && this.anyoneCanBuy()) { const p = this.main[this.idx]; this.upcomingList = this.main.slice(this.idx + 1); this.phase = 'main'; this.roundNo = 1; this.floorOn = false; return { type: 'lot', player: p }; }
      this.stage = 'rounds'; this.upcomingList = [];
    }
    if (this.stage === 'queue') {
      this.qi++;
      if (this.qi < this.queue.length && this.anyoneCanBuy()) { const p = this.queue[this.qi]; this.upcomingList = this.queue.slice(this.qi + 1); return { type: 'lot', player: p }; }
      this.stage = 'rounds'; this.upcomingList = [];
    }
    if (this.stage === 'rounds') {
      this.ri++; const rounds = D.format.rounds;
      if (this.ri >= rounds.length || !this.anyoneCanBuy()) { this.finished = true; this.stage = 'done'; return { type: 'end' }; }
      const rd = rounds[this.ri]; this.phase = rd.name; this.roundNo = this.ri + 2; this.floorOn = !!rd.fill_floor;
      const src = rd.source, un = id => this.unsoldIds.has(id), fresh = id => !this.auctioned.has(id);
      this.eligible = D.pool.filter(p => !this.owner[p.id] && ((src === 'unsold' && un(p.id)) || (src === 'remaining' && fresh(p.id)) || (src === 'remaining_and_unsold' && (un(p.id) || fresh(p.id)))));
      this.botPicks = {}; for (const tid of this.tids) if (tid !== this.human) this.botPicks[tid] = this.nominateFor(tid, this.eligible, rd.per_team);
      this.stage = 'await'; this.curRound = rd;
      return { type: 'nominate', round: rd, eligible: this.eligible, cap: rd.per_team, botPicks: this.botPicks };
    }
    if (this.stage === 'await') throw new Error('submitNominations() must be called first');
    return { type: 'end' };
  };
  P.submitNominations = function (humanPicks) {
    const rd = this.curRound, okIds = new Set(this.eligible.map(p => p.id)), noms = {};
    const all = Object.assign({}, this.botPicks); if (this.human) all[this.human] = humanPicks || [];
    for (const tid of this.tids) {
      const seen = new Set();
      for (const id of (all[tid] || []).slice(0, rd.per_team)) {
        if (seen.has(id) || !okIds.has(id) || !this.legal(tid, this.byId[id], this.byId[id].base)[0]) continue;
        seen.add(id); (noms[id] = noms[id] || []).push(tid);
      }
    }
    this.nominatedBy = noms;
    this.queue = Object.keys(noms).map(id => this.byId[id]).sort((a, b) => a.setNo - b.setNo || a.listNo - b.listNo);
    this.qi = -1; this.stage = 'queue'; return this.queue.length;
  };
  P.summary = function () {
    const spent = {}, size = {}, os = {}, purse = {}; for (const t of this.tids) { spent[t] = this.teams[t].spent; size[t] = this.size(t); os[t] = this.nOs(t); purse[t] = this.teams[t].purse; }
    const sold = {}; for (const id in this.owner) sold[id] = [this.owner[id], this.soldPrice[id]];
    const phaseSold = {}, phaseLots = {}; for (const l of this.lots) { phaseLots[l.phase] = (phaseLots[l.phase] || 0) + 1; if (l.winner) phaseSold[l.phase] = (phaseSold[l.phase] || 0) + 1; }
    return { sold, spent, size, os, purse, phaseSold, phaseLots };
  };
  // whole auction with no human: used for tests and for "sim to end"
  function runHeadless(data, seed, knobs) {
    const a = new Auction(data, { seed, human: null, knobs });
    for (;;) {
      const ev = a.advance(); if (ev.type === 'end') break;
      if (ev.type === 'nominate') { a.submitNominations([]); continue; }
      a.instantLot(ev.player);
    }
    return a;
  }
  const api = { Auction, runHeadless, rngFor, gauss, shuffle, logit, mainOrder, mkRules };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.AuctionCore = api;
})(typeof self !== 'undefined' ? self : this);
