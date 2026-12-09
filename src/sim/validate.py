"""Compare repeated seeded simulations of the 2026 mini-auction with what actually happened.

The real prices are used only here, after the runs. Bots never see them.
"""
from __future__ import annotations
import math, statistics as st, itertools
from dataclasses import replace
from .scenario import Scenario
from .bots import Knobs, calibrate_K, logit
from .run import run_many


def auc(scores, labels):
    pos = [s for s, l in zip(scores, labels) if l]; neg = [s for s, l in zip(scores, labels) if not l]
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def corr(a, b):
    ma, mb = st.fmean(a), st.fmean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b)); den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den else float('nan')


def quant(xs, q):
    xs = sorted(xs); i = (len(xs) - 1) * q; lo, hi = int(math.floor(i)), int(math.ceil(i))
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


class Truth:
    def __init__(self, sc: Scenario):
        self.sc = sc
        self.sold = {p.pid: (p.meta['actual_buyer'], int(p.meta['actual_price'])) for p in sc.players if p.meta['actual_status'] == 'sold'}
        self.spent = {}
        for b, pr in self.sold.values(): self.spent[b] = self.spent.get(b, 0) + pr
        self.total = sum(self.spent.values())
        self.prices = sorted(pr for _, pr in self.sold.values())
        self.main_sold = sum(1 for p in sc.players if p.pid in self.sold and 0 < p.set_no <= 10)
        self.main_lots = sum(1 for p in sc.players if 0 < p.set_no <= 10)
        self.called = sum(1 for p in sc.players if p.meta['called'])


def evaluate(sc: Scenario, truth: Truth, knobs: Knobs, seeds, order_mode: str = 'tier'):
    runs = run_many(sc, seeds, knobs, order_mode)
    pids = [p.pid for p in sc.players]; n = len(runs)
    pmap = {p.pid: p for p in sc.players}
    tot = [sum(r['spent'].values()) for r in runs]
    nsold = [len(r['sold']) for r in runs]
    # price distribution
    qs = {}
    for name, q in [('median', .5), ('p75', .75), ('p90', .9)]:
        qs[name] = st.fmean(quant([v for _, v in r['sold'].values()], q) for r in runs)
    top = lambda r, k: sorted((v for _, v in r['sold'].values()), reverse=True)[k - 1]
    for k in (1, 5, 10): qs[f'top{k}'] = st.fmean(top(r, k) for r in runs)
    real_q = {'median': quant(truth.prices, .5), 'p75': quant(truth.prices, .75), 'p90': quant(truth.prices, .9)}
    rs = sorted(truth.prices, reverse=True)
    for k in (1, 5, 10): real_q[f'top{k}'] = rs[k - 1]
    sdlog = st.fmean(st.pstdev([math.log(v) for _, v in r['sold'].values()]) for r in runs)
    real_sdlog = st.pstdev([math.log(v) for v in truth.prices])
    # teams
    tids = sorted(truth.sc.team_rows and [t['team'] for t in truth.sc.team_rows])
    sim_spend = {t: st.fmean(r['spent'][t] for r in runs) for t in tids}
    real_spend = {t: truth.spent.get(t, 0) for t in tids}
    purse = {t['team']: float(t['purse_cr']) * 100 for t in sc.team_rows}
    prop = {t: purse[t] * truth.total / sum(purse.values()) for t in tids}
    mae = lambda d: st.fmean(abs(d[t] - real_spend[t]) for t in tids) / 100
    # sold set
    freq = {pid: sum(pid in r['sold'] for r in runs) / n for pid in pids}
    lab = [pid in truth.sold for pid in pids]
    auc_sim = auc([freq[p] for p in pids], lab); auc_model = auc([pmap[p].p_sold for p in pids], lab)
    real_set = set(truth.sold)
    jac = st.fmean(len(set(r['sold']) & real_set) / len(set(r['sold']) | real_set) for r in runs)
    top77 = set(sorted(pids, key=lambda p: -pmap[p].p_sold)[:len(real_set)])
    jac_model = len(top77 & real_set) / len(top77 | real_set)
    # price accuracy on players sold in both
    # the same 77 players for both predictors: simulated price = mean over seeds, with base price where the player went unsold in that seed
    both = sorted(real_set)
    mp = {pid: st.fmean(r['sold'][pid][1] if pid in r['sold'] else pmap[pid].base for r in runs) for pid in both}
    cs = corr([math.log(mp[p]) for p in both], [math.log(truth.sold[p][1]) for p in both])
    ca = corr([math.log(max(pmap[p].anchor * 100, 1)) for p in both], [math.log(truth.sold[p][1]) for p in both])
    # buyer agreement
    agree = []
    for pid in real_set:
        agree.append(st.fmean(r['sold'][pid][0] == truth.sold[pid][0] for r in runs if pid in r['sold'])) if any(pid in r['sold'] for r in runs) else None
    agree = [a for a in agree if a is not None]
    fill = st.fmean(sum(r['final_size'].values()) for r in runs) - sum(len(sc.teams()[i].squad) for i in range(len(tids)))
    ovf = st.fmean(sum(r['overseas'].values()) for r in runs)
    return dict(total_cr=st.fmean(tot) / 100, total_sd=st.pstdev(tot) / 100, nsold=st.fmean(nsold), q=qs, real_q=real_q, sdlog=sdlog, real_sdlog=real_sdlog,
                team_mae_cr=mae(sim_spend), team_mae_prop_cr=mae(prop), team_corr=corr([sim_spend[t] for t in tids], [real_spend[t] for t in tids]),
                sim_spend={t: sim_spend[t] / 100 for t in tids}, real_spend={t: real_spend[t] / 100 for t in tids},
                auc_sim=auc_sim, auc_model=auc_model, jaccard=jac, jaccard_model=jac_model, n_both=len(both),
                price_corr_sim=cs, price_corr_anchor=ca, buyer_agree=st.fmean(agree) if agree else float('nan'), buyer_chance=0.1,
                fill=fill, overseas_total=ovf, freq=freq,
                phase_sold={ph: st.fmean(r.get('phase_sold', {}).get(ph, 0) for r in runs) for ph in sorted({k for r in runs for k in r.get('phase_sold', {})})},
                phase_lots={ph: st.fmean(r.get('phase_lots', {}).get(ph, 0) for r in runs) for ph in sorted({k for r in runs for k in r.get('phase_lots', {})})})
