// node web/parity.js [nSeeds] : run the JS engine headless for many seeds and print the same statistics as the Python validation
const fs = require('fs'), path = require('path');
const data = JSON.parse(fs.readFileSync(path.join(__dirname, 'data.json'))), core = require('./core.js');
const N = +process.argv[2] || 100, mean = a => a.reduce((s, x) => s + x, 0) / a.length;
const q = (a, p) => { const s = a.slice().sort((x, y) => x - y), i = (s.length - 1) * p, lo = Math.floor(i), hi = Math.ceil(i); return s[lo] + (s[hi] - s[lo]) * (i - lo); };
const real = {}; let realTotal = 0; for (const p of data.pool) if (p.real.status === 'sold') { real[p.id] = p.real; realTotal += p.real.price; }
const tot = [], nsold = [], top1 = [], top10 = [], med = [], sdlog = [], phase = {}, lots = [], freq = {}, spend = {}, invariants = [];
for (let s = 0; s < N; s++) {
  const a = core.runHeadless(data, s), sm = a.summary(), prices = Object.values(sm.sold).map(x => x[1]);
  tot.push(prices.reduce((x, y) => x + y, 0) / 100); nsold.push(prices.length); const srt = prices.slice().sort((x, y) => y - x); top1.push(srt[0] / 100); top10.push(srt[9] / 100); med.push(q(prices, .5));
  const lg = prices.map(Math.log), m = mean(lg); sdlog.push(Math.sqrt(mean(lg.map(x => (x - m) ** 2))));
  for (const k in sm.phaseSold) phase[k] = (phase[k] || 0) + sm.phaseSold[k] / N; lots.push(a.lots.length);
  for (const id in sm.sold) freq[id] = (freq[id] || 0) + 1 / N; for (const t in sm.spent) spend[t] = (spend[t] || 0) + sm.spent[t] / N;
  for (const t of a.tids) { const T = a.teams[t]; if (T.purse < 0 || T.squad.length > 25 || a.nOs(t) > 8 || T.purse + T.spent !== T.startPurse) invariants.push([s, t]); }
}
const pos = data.pool.filter(p => real[p.id]), neg = data.pool.filter(p => !real[p.id]); let w = 0; for (const p of pos) for (const n of neg) w += (freq[p.id] || 0) > (freq[n.id] || 0) ? 1 : (freq[p.id] || 0) === (freq[n.id] || 0) ? .5 : 0;
const rs = Object.values(real).map(r => r.price).sort((x, y) => y - x);
const teamReal = {}; for (const id in real) teamReal[real[id].buyer] = (teamReal[real[id].buyer] || 0) + real[id].price;
const mae = mean(Object.keys(spend).map(t => Math.abs(spend[t] - (teamReal[t] || 0)))) / 100;
console.log(JSON.stringify({ seeds: N, total_cr: +mean(tot).toFixed(1), real_total: realTotal / 100, sold: +mean(nsold).toFixed(1), top1: +mean(top1).toFixed(1), real_top1: rs[0] / 100, top10: +mean(top10).toFixed(2), real_top10: rs[9] / 100,
  median_lakh: +mean(med).toFixed(0), sdlog: +mean(sdlog).toFixed(2), lots: +mean(lots).toFixed(0), AUC: +(w / (pos.length * neg.length)).toFixed(3), team_mae_cr: +mae.toFixed(2), phase_sold: Object.fromEntries(Object.entries(phase).map(([k, v]) => [k, +v.toFixed(1)])), invariant_violations: invariants.length }, null, 1));
