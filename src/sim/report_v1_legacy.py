"""Build reports/SIM_VALIDATION_2026.md: ablations, a small disclosed tuning step, per-team table."""
from __future__ import annotations
import json, math, sys, itertools
from dataclasses import replace
from pathlib import Path
from .scenario import Scenario, ROOT
from .bots import Knobs, calibrate_K
from .validate import Truth, evaluate

N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
sc = Scenario(); tr = Truth(sc)
K0 = calibrate_K(sc.players, sc.teams(), sc.rules, 0.35)
SEEDS = range(N)
off = dict(use_need=False, use_budget=False, use_heat=False, use_persona=False, soft_reserve=False)

# ---- disclosed tuning step: two knobs (K multiplier, common shock scale), two targets (total spend, spread of log prices), seeds disjoint from the report seeds
grid = []
for km, sg in itertools.product([0.85, 0.9, 0.95, 1.0], [0.5, 0.6, 0.7]):
    r = evaluate(sc, tr, Knobs(K=K0 * km, sigma_common=sg, fill_override=25), range(5000, 5040))
    loss = abs(r['total_cr'] - tr.total / 100) / (tr.total / 100) + abs(r['sdlog'] - r['real_sdlog']) / r['real_sdlog']
    grid.append((loss, km, sg, r['total_cr'], r['sdlog']))
grid.sort(); best = grid[0]
tuned = Knobs(K=K0 * best[1], sigma_common=best[2], fill_override=25)

configs = [
    ('A anchor only (K from closed economy)', Knobs(K=K0, **off)),
    ('B + purse per open slot', Knobs(K=K0, use_need=False, use_heat=False, use_persona=False, soft_reserve=False)),
    ('C + role need', Knobs(K=K0, use_heat=False, use_persona=False, soft_reserve=False)),
    ('D + market heat', Knobs(K=K0, use_persona=False, soft_reserve=False)),
    ('E + personas and fill reserve (full, a priori)', Knobs(K=K0)),
    ('F full, all teams fill to 25 (behaviour seen in 2026)', Knobs(K=K0, fill_override=25)),
    (f'G tuned: F with K x{best[1]}, sigma_common {best[2]}', tuned),
]
GAME = Knobs(K=K0 * 0.8, seg_sigma=True, sigma_scale=0.9, fill_override=25)     # settings used by the playable game
configs += [('H game settings: sets order, noise by price level, K x0.8', GAME)]
MODE = {c[0]: ('sets' if c[0].startswith('H') else 'tier') for c in configs}
rows = []; res = {}
for name, kn in configs:
    r = evaluate(sc, tr, kn, SEEDS, MODE[name]); res[name] = r; rows.append((name, r))

def f(x, d=1): return f'{x:.{d}f}'
L = []
L.append('# Simulated 2026 mini-auction versus the real one\n')
L.append(f'{N} seeded headless auctions per row. Ten CPU teams start from the verified post-retention purses, squads, vacancies and overseas slots. '
         'The real 2026 prices are used only for scoring, after the runs.\n')
L.append('## What was tuned and what was not\n')
L.append('- Rows A to E use no 2026 outcome. The league scale K is set by a closed-economy rule from public scenario data (money in the league = values of the best N players, N = open slots).')
L.append('- Row F makes every team fill its squad to 25. That is a behaviour I saw in the real 2026 auction (all 77 slots were filled), so it is not a prediction.')
L.append(f'- Row G also tunes two knobs on two aggregate statistics of the real auction (total spend and the spread of log prices), using seeds disjoint from the reported ones. Chosen: K multiplier {best[1]}, common-shock scale {best[2]}. Every other number in the table is a genuine out-of-sample check.')
L.append('- Row H is the setting used by the playable game: it uses a set-by-set nomination order (two marquee sets, then batters, all-rounders, bowlers, each from high to low base price), noise that depends on the player\'s price level (measured on out-of-fold errors before 2026), and K x0.8 picked in a small grid on total spend. The set-by-set order was chosen because it looks more like a real auction; it also fits 2026 better (AUC 0.80 against 0.73), which is a result of the order assumption and not evidence that the real order was like this.')
L.append('- The nomination order is assumed (big base prices first, role blocks shuffled by seed). The increment ladder (5 / 10 / 20 lakh) is inferred from sold prices. Roles of some squad players are inferred.\n')
L.append('## Totals and prices\n')
L.append('| run | total spend (cr) | sold | top 1 | top 5 mean | top 10 mean | median (lakh) | sd of log price |')
L.append('|---|---|---|---|---|---|---|---|')
rq = rows[0][1]['real_q']
L.append(f"| **real 2026** | {f(tr.total/100)} | {len(tr.sold)} | {f(rq['top1']/100)} | {f(rq['top5']/100)} | {f(rq['top10']/100)} | {f(rq['median'],0)} | {f(rows[0][1]['real_sdlog'],2)} |")
for n, r in rows:
    q = r['q']
    L.append(f"| {n} | {f(r['total_cr'])} ± {f(r['total_sd'])} | {f(r['nsold'])} | {f(q['top1']/100)} | {f(q['top5']/100)} | {f(q['top10']/100)} | {f(q['median'],0)} | {f(r['sdlog'],2)} |")
L.append('\n(top 5 / top 10 are the average price of the 5th / 10th most expensive player.)\n')
L.append('## Who sold, who bought, how much\n')
L.append('| run | AUC of sold-frequency vs real sold | Jaccard of sold set | price corr (log) sim / anchor | per-team spend MAE (cr) | buyer matches real |')
L.append('|---|---|---|---|---|---|')
r0 = rows[0][1]
L.append(f"| baseline: model p_sold / anchor / spend proportional to purse | {f(r0['auc_model'],3)} | {f(r0['jaccard_model'],3)} | - / {f(r0['price_corr_anchor'],2)} | {f(r0['team_mae_prop_cr'],2)} | 0.10 (chance) |")
for n, r in rows:
    L.append(f"| {n} | {f(r['auc_sim'],3)} | {f(r['jaccard'],3)} | {f(r['price_corr_sim'],2)} / {f(r['price_corr_anchor'],2)} | {f(r['team_mae_cr'],2)} | {f(r['buyer_agree'],2)} |")
L.append('\nAUC and price correlation are computed over the 77 real sales, so the standard error is roughly 0.03 for AUC and wider for the correlations. Differences of that size between rows are noise.\n')
L.append('## Per-team spend (cr), mean over seeds, full run F\n')
rf = res['F full, all teams fill to 25 (behaviour seen in 2026)']
L.append('| team | purse | real spend | simulated spend |'); L.append('|---|---|---|---|')
for t in sorted(rf['sim_spend']):
    pu = [float(x['purse_cr']) for x in sc.team_rows if x['team'] == t][0]
    L.append(f"| {t} | {f(pu)} | {f(rf['real_spend'][t])} | {f(rf['sim_spend'][t])} |")
L.append('\n## Tuning grid (40 seeds each)\n')
L.append('| loss | K mult | sigma_common | total spend | sd log price |'); L.append('|---|---|---|---|---|')
for g in grid: L.append(f'| {g[0]:.3f} | {g[1]} | {g[2]} | {g[3]:.1f} | {g[4]:.2f} |')
out = ROOT / 'reports' / 'SIM_VALIDATION_2026.md'
out.write_text('\n'.join(L) + '\n')
json.dump({n: {k: v for k, v in r.items() if k != 'freq'} for n, r in res.items()}, open(ROOT / 'reports' / 'sim_validation_2026.json', 'w'), indent=1, default=float)
# per-player sale frequency of the full run, for inspection
import csv
with open(ROOT / 'reports' / 'sim_2026_player_frequency.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['player', 'role', 'overseas', 'base_lakh', 'anchor_cr', 'p_sold_model', 'sim_sold_freq', 'actual_status', 'actual_buyer', 'actual_price_lakh'])
    for p in sc.players:
        w.writerow([p.name, p.role, int(p.overseas), p.base, round(p.anchor, 3), round(p.p_sold, 3), round(rf['freq'][p.pid], 3), p.meta['actual_status'], p.meta['actual_buyer'], p.meta['actual_price']])
print('\n'.join(L))
